"""Servidor HTTP del panel de control (solo biblioteca estándar)."""

from __future__ import annotations

import atexit
import base64
import hmac
import json
import mimetypes
import os
import re
import secrets
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__, backend as adb, terminal

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_BODY = 64 * 1024
MAX_COORD = 20000
_PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")


class HttpError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class Handler(BaseHTTPRequestHandler):
    server_version = f"phonecontrol/{__version__}"
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------------ auth
    @property
    def token(self) -> str | None:
        return getattr(self.server, "token", None)

    def _authorized(self) -> bool:
        expected = self.token
        if not expected:
            return True
        provided = self.headers.get("X-Auth-Token", "")
        header = self.headers.get("Authorization", "")
        if not provided and header.lower().startswith("bearer "):
            provided = header[7:].strip()
        if not provided:
            query = parse_qs(urlparse(self.path).query)
            provided = (query.get("token") or [""])[0]
        return hmac.compare_digest(provided, expected)

    # -------------------------------------------------------------- requests
    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def _dispatch(self, method: str) -> None:
        path = urlparse(self.path).path
        try:
            if path.startswith("/api/"):
                if not self._authorized():
                    raise HttpError(401, "token inválido o ausente")
                self._api(method, path)
            elif method == "GET":
                self._static(path)
            else:
                raise HttpError(405, "método no permitido")
        except HttpError as exc:
            if exc.code == 401:
                self.close_connection = True
            self._json({"ok": False, "error": exc.message}, status=exc.code)
        except adb.AdbError as exc:
            self._json({"ok": False, "error": str(exc)}, status=exc.code)
        except Exception as exc:  # noqa: BLE001
            self._json(
                {"ok": False, "error": f"error interno: {exc}"}, status=500
            )

    def _api(self, method: str, path: str) -> None:
        routes = {
            ("GET", "/api/health"): self._health,
            ("GET", "/api/status"): self._status,
            ("GET", "/api/apps"): self._apps,
            ("GET", "/api/screenshot"): self._screenshot,
            ("POST", "/api/tap"): self._tap,
            ("POST", "/api/swipe"): self._swipe,
            ("POST", "/api/text"): self._text_input,
            ("POST", "/api/key"): self._key,
            ("POST", "/api/launch"): self._launch,
            ("POST", "/api/terminal/open"): self._terminal_open,
            ("POST", "/api/terminal/input"): self._terminal_input,
            ("POST", "/api/terminal/resize"): self._terminal_resize,
            ("POST", "/api/terminal/close"): self._terminal_close,
            ("GET", "/api/terminal/read"): self._terminal_read,
        }
        handler = routes.get((method, path))
        if handler is None:
            if any(route_path == path for _, route_path in routes):
                raise HttpError(405, "método no permitido")
            raise HttpError(404, "ruta desconocida")
        handler()

    # --------------------------------------------------------------- routes
    def _health(self) -> None:
        self._json(
            {"ok": True, "version": __version__, "auth": bool(self.token)}
        )

    def _status(self) -> None:
        self._json({"ok": True, "device": adb.status()})

    def _apps(self) -> None:
        self._json({"ok": True, "packages": adb.apps()})

    def _screenshot(self) -> None:
        self._bytes(adb.screenshot(), "image/png", cache=False)

    def _tap(self) -> None:
        body = self._body()
        x = self._int(body, "x", -MAX_COORD, MAX_COORD)
        y = self._int(body, "y", -MAX_COORD, MAX_COORD)
        self._json({"ok": True, "result": adb.tap(x, y)})

    def _swipe(self) -> None:
        body = self._body()
        args = []
        for key_name in ("x1", "y1", "x2", "y2"):
            args.append(self._int(body, key_name, -MAX_COORD, MAX_COORD))
        duration = self._int(body, "duration", 50, 5000) if "duration" in body else 300
        self._json(
            {"ok": True, "result": adb.swipe(*args, duration=duration)}
        )

    def _text_input(self) -> None:
        body = self._body()
        text = body.get("text")
        if not isinstance(text, str) or not text:
            raise HttpError(400, "'text' debe ser un string no vacío")
        if len(text) > 2000:
            raise HttpError(400, "'text' supera los 2000 caracteres")
        self._json({"ok": True, "result": adb.input_text(text)})

    def _key(self) -> None:
        body = self._body()
        name = body.get("key")
        if not isinstance(name, str) or not name:
            raise HttpError(400, "'key' es obligatorio")
        self._json({"ok": True, "result": adb.key(name)})

    def _launch(self) -> None:
        body = self._body()
        package = body.get("package")
        if not isinstance(package, str) or not _PACKAGE_RE.match(package):
            raise HttpError(400, "'package' no es un nombre de paquete válido")
        self._json({"ok": True, "result": adb.launch(package)})

    # ------------------------------------------------------------- terminal
    def _require_terminal(self) -> None:
        if not getattr(self.server, "allow_terminal", False):
            raise HttpError(
                403,
                "terminal web deshabilitada. Agregá web_terminal=1 a la "
                "config o arrancá con --terminal.",
            )

    def _terminal_session(self, session_id: str) -> terminal.Session:
        try:
            return self.server.terminals.get(session_id)  # type: ignore[attr-defined]
        except terminal.TerminalError as exc:
            raise HttpError(410, str(exc)) from exc

    def _terminal_open(self) -> None:
        self._require_terminal()
        body = self._body()
        cols = body.get("cols", 80)
        rows = body.get("rows", 24)
        if not isinstance(cols, int) or not isinstance(rows, int):
            raise HttpError(400, "'cols' y 'rows' deben ser enteros")
        try:
            session = self.server.terminals.create(cols, rows)  # type: ignore[attr-defined]
        except terminal.TerminalError as exc:
            raise HttpError(503, str(exc)) from exc
        self._json({"ok": True, "id": session.id, "cols": session.cols, "rows": session.rows})

    def _terminal_input(self) -> None:
        self._require_terminal()
        body = self._body()
        session = self._terminal_session(str(body.get("id") or ""))
        data = body.get("data")
        if not isinstance(data, str):
            raise HttpError(400, "'data' debe ser un string")
        raw = data.encode("utf-8")
        if len(raw) > 8192:
            raise HttpError(413, "entrada demasiado grande")
        try:
            session.write(raw)
        except terminal.TerminalError as exc:
            raise HttpError(410, str(exc)) from exc
        self._json({"ok": True})

    def _terminal_read(self) -> None:
        self._require_terminal()
        query = parse_qs(urlparse(self.path).query)
        session = self._terminal_session((query.get("id") or [""])[0])
        try:
            since = int((query.get("since") or ["0"])[0])
        except ValueError as exc:
            raise HttpError(400, "'since' debe ser un entero") from exc
        data, cursor, alive, lost = session.read(max(0, since))
        self._json(
            {
                "ok": True,
                "data": base64.b64encode(data).decode("ascii"),
                "cursor": cursor,
                "alive": alive,
                "lost": lost,
            }
        )

    def _terminal_resize(self) -> None:
        self._require_terminal()
        body = self._body()
        session = self._terminal_session(str(body.get("id") or ""))
        cols = body.get("cols")
        rows = body.get("rows")
        if not isinstance(cols, int) or not isinstance(rows, int):
            raise HttpError(400, "'cols' y 'rows' deben ser enteros")
        session.resize(cols, rows)
        self._json({"ok": True})

    def _terminal_close(self) -> None:
        self._require_terminal()
        body = self._body()
        session_id = str(body.get("id") or "")
        if not session_id:
            raise HttpError(400, "'id' es obligatorio")
        self.server.terminals.close(session_id)  # type: ignore[attr-defined]
        self._json({"ok": True})

    # -------------------------------------------------------------- helpers
    def _body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError as exc:
            raise HttpError(400, "Content-Length inválido") from exc
        if length > MAX_BODY:
            raise HttpError(413, "cuerpo demasiado grande")
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise HttpError(400, f"JSON inválido: {exc.msg}") from exc
        if not isinstance(data, dict):
            raise HttpError(400, "se esperaba un objeto JSON")
        return data

    def _int(self, body: dict, key: str, low: int, high: int) -> int:
        try:
            value = int(body.get(key))
        except (TypeError, ValueError) as exc:
            raise HttpError(400, f"'{key}' debe ser un entero") from exc
        if not low <= value <= high:
            raise HttpError(400, f"'{key}' fuera de rango ({low}..{high})")
        return value

    def _static(self, path: str) -> None:
        name = "index.html" if path in ("/", "/index.html") else path.lstrip("/")
        if not name or any(part.startswith(".") or part in ("", "..") for part in name.split("/")):
            raise HttpError(404, "no encontrado")
        root = WEB_DIR.resolve()
        file = (root / name).resolve()
        if file.parent != root and root not in file.parents:
            raise HttpError(404, "no encontrado")
        if not file.is_file():
            raise HttpError(404, "no encontrado")
        ctype = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype == "application/javascript":
            ctype += "; charset=utf-8"
        self._bytes(file.read_bytes(), ctype)

    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._bytes(body, "application/json; charset=utf-8", status=status)

    def _bytes(
        self, body: bytes, ctype: str, status: int = 200, cache: bool = True
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if not cache:
            self.send_header("Cache-Control", "no-store")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, fmt: str, *args) -> None:
        if os.environ.get("PHONECTL_QUIET"):
            return
        super().log_message(fmt, *args)


def make_server(
    host: str,
    port: int,
    token: str | None = None,
    allow_terminal: bool = False,
) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    httpd.token = token  # type: ignore[attr-defined]
    httpd.allow_terminal = allow_terminal  # type: ignore[attr-defined]
    httpd.terminals = terminal.TerminalManager()  # type: ignore[attr-defined]
    atexit.register(httpd.terminals.close_all)  # type: ignore[attr-defined]
    return httpd


def lan_ip() -> str:
    """IP local aproximada sin enviar tráfico real."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def ensure_token(host: str, token: str | None) -> str | None:
    """Exige token si el panel se expone fuera de loopback."""
    local = host in ("127.0.0.1", "localhost", "::1")
    if token or local:
        return token
    generated = secrets.token_urlsafe(12)
    print(f"[seguridad] Token generado para acceso por red: {generated}")
    return generated
