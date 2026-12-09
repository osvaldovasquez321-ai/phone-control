"""Cliente de la app Android de accesibilidad (sin ADB).

La app escucha solo en 127.0.0.1:8766 y exige el token que muestra en su
pantalla. Este módulo expone la misma interfaz que `phonecontrol.adb`.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import adb
from .settings import load_config

DEFAULT_PORT = 8766
DOWNLOADS = Path.home() / "storage" / "downloads"


def _settings() -> tuple[int, str]:
    config = load_config()
    raw_port = (
        os.environ.get("PHONECTL_ACCESS_PORT")
        or config.get("access_port")
        or DEFAULT_PORT
    )
    try:
        port = int(raw_port)
    except ValueError:
        raise adb.AdbError(f"access_port inválido: {raw_port}", 500) from None
    token = (
        os.environ.get("PHONECTL_ACCESS_TOKEN")
        or config.get("access_token")
        or ""
    )
    if not token:
        raise adb.AdbError(
            "falta access_token. Abrí la app Phone Control, tocá «Copiar token» "
            "y agregá access_token=… a ~/.config/phone-control/config.env",
            503,
        )
    return port, token


def _opener() -> urllib.request.OpenerDirector:
    # Sin proxies: la app vive en loopback.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _request(
    path: str,
    params: dict | None = None,
    raw: bool = False,
    timeout: float = 30.0,
):
    port, token = _settings()
    query = urllib.parse.urlencode(params or {})
    url = f"http://127.0.0.1:{port}{path}"
    if query:
        url += "?" + query
    request = urllib.request.Request(url, headers={"X-Auth-Token": token})
    try:
        with _opener().open(request, timeout=timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("error", "")
        except Exception:
            pass
        if exc.code == 401:
            detail = "token inválido. Revisá access_token en la config."
        raise adb.AdbError(detail or f"la app respondió HTTP {exc.code}", exc.code)
    except (urllib.error.URLError, OSError) as exc:
        raise adb.AdbError(
            f"la app de accesibilidad no responde en 127.0.0.1:{port}. "
            "Abrila, activá el servicio y volvé a intentar.",
            503,
        ) from exc
    if raw:
        return body
    try:
        return json.loads(body.decode("utf-8"))
    except ValueError as exc:
        raise adb.AdbError("la app devolvió una respuesta inválida") from exc


def connected() -> list[dict[str, str]]:
    try:
        _request("/health", timeout=3)
    except adb.AdbError:
        return []
    return [{"serial": "accessibility", "state": "device"}]


def resolve_serial(serial: str | None = None) -> str:
    return serial or "accessibility"


def status(serial: str | None = None) -> dict:
    return _request("/status")


def battery_info(serial: str | None = None) -> dict:
    return status(serial).get("battery") or {}


def apps(serial: str | None = None) -> list[str]:
    data = _request("/apps")
    return list(data) if isinstance(data, list) else []


def screenshot(serial: str | None = None) -> bytes:
    png = _request("/screenshot", raw=True, timeout=30)
    if not png.startswith(b"\x89PNG"):
        raise adb.AdbError("la app no devolvió una captura PNG válida")
    return png


def tap(x: int, y: int, serial: str | None = None) -> str:
    _request("/tap", {"x": int(x), "y": int(y)})
    return ""


def swipe(
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    duration: int = 300,
    serial: str | None = None,
) -> str:
    _request(
        "/swipe",
        {
            "x1": int(x1),
            "y1": int(y1),
            "x2": int(x2),
            "y2": int(y2),
            "ms": int(duration),
        },
    )
    return ""


def input_text(text: str, serial: str | None = None) -> str:
    _request("/text", {"value": str(text)})
    return ""


def key(name: str, serial: str | None = None) -> str:
    _request("/key", {"name": str(name).lower()})
    return ""


def launch(package: str, serial: str | None = None) -> str:
    _request("/launch", {"package": package})
    return "ok"


def push(local_path: str, remote_path: str, serial: str | None = None) -> str:
    """Sin ADB no hay push: copiamos a ~/storage/downloads (es /sdcard/Download)."""
    source = Path(local_path)
    target_dir = DOWNLOADS
    if not target_dir.is_dir():
        target_dir = Path("/sdcard/Download")
    if not target_dir.is_dir():
        raise adb.AdbError(
            "no encontré la carpeta Download. Ejecutá termux-setup-storage.",
            500,
        )
    target = target_dir / Path(remote_path).name
    shutil.copyfile(source, target)
    return f"copiado a {target}"


def scan_file(remote_path: str, serial: str | None = None) -> str:
    """Indexa el archivo en la galería usando Termux:API."""
    path = Path(remote_path)
    if not path.is_file():
        candidate = DOWNLOADS / path.name
        if candidate.is_file():
            path = candidate
    scanner = shutil.which("termux-media-scan")
    if not scanner:
        return "sin termux-media-scan (no indexado)"
    try:
        proc = subprocess.run(
            [scanner, "-v", str(path)],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"no pude indexar: {exc}"
    return (proc.stdout or proc.stderr).strip()


def run_command(*args: str, timeout: float = 60.0) -> str:
    raise adb.AdbError(
        "el modo accesibilidad no usa ADB. Este comando solo aplica al backend adb.",
        400,
    )
