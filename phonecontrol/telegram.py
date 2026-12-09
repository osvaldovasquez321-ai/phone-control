"""Bot de Telegram para manejar el teléfono. Solo biblioteca estándar."""

from __future__ import annotations

import json
import os
import secrets
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from . import backend as adb

API = "https://api.telegram.org/bot{token}/{method}"
MAX_TEXT = 4000
MAX_BUTTON_DATA = 64

HELP = """🤖 *Control de mi Android*

*Acciones*
/foto — captura de pantalla
/estado — modelo, batería y resolución
/tocar X Y — tocar un punto
/deslizar X1 Y1 X2 Y2 [ms] — deslizar
/texto TEXTO — escribir (solo ASCII)
/tecla back|home|recents|power|volume_up|volume_down|wakeup|sleep|enter|delete
/apps [filtro] — abrir apps con botones
/abrir paquete — lanzar una app
/id — mostrar tu chat id
/ayuda — esta ayuda

*Fotos*: si me mandás una foto, la guardo en `Download` del teléfono.

⚠️ Es tu propio dispositivo. No compartas este bot."""

KEYBOARD = {
    "inline_keyboard": [
        [
            {"text": "◀ Atrás", "callback_data": "key:back"},
            {"text": "⌂ Inicio", "callback_data": "key:home"},
            {"text": "▢ Recientes", "callback_data": "key:recents"},
        ],
        [
            {"text": "📸 Captura", "callback_data": "shot"},
            {"text": "☀️ Despertar", "callback_data": "key:wakeup"},
            {"text": "🌙 Dormir", "callback_data": "key:sleep"},
        ],
    ]
}


class TelegramError(RuntimeError):
    """Error devuelto por la API de Telegram o por falta de red."""


def parse_command(text: str) -> tuple[str | None, str]:
    """Devuelve (comando, argumentos) o (None, texto) si no es un comando."""
    text = (text or "").strip()
    if not text.startswith("/"):
        return None, text
    head, _, rest = text.partition(" ")
    command = head[1:].split("@", 1)[0].lower()
    return command, rest.strip()


def temp_dir() -> str:
    """Directorio temporal escribible (Termux no siempre tiene /tmp)."""
    candidates = [
        os.environ.get("TMPDIR"),
        tempfile.gettempdir(),
        "/data/data/com.termux/files/usr/tmp",
    ]
    for candidate in candidates:
        if candidate and os.path.isdir(candidate) and os.access(candidate, os.W_OK):
            return candidate
    return "."


def human_size(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    if size >= 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size} B"


def _encode(
    params: dict, files: dict | None = None
) -> tuple[bytes, dict[str, str]]:
    """Codifica parámetros como formulario o multipart si hay archivos."""
    if not files:
        body = urllib.parse.urlencode(
            {key: value for key, value in params.items() if value is not None}
        ).encode()
        return body, {"Content-Type": "application/x-www-form-urlencoded"}

    boundary = "----phonecontrol" + secrets.token_hex(10)
    chunks: list[bytes] = []
    for key, value in params.items():
        if value is None:
            continue
        chunks.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"'
                f"\r\n\r\n{value}\r\n"
            ).encode()
        )
    for key, (filename, blob, ctype) in files.items():
        chunks.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{key}";'
                f' filename="{filename}"\r\nContent-Type: {ctype}\r\n\r\n'
            ).encode()
        )
        chunks.append(blob)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), {
        "Content-Type": f"multipart/form-data; boundary={boundary}"
    }


class TelegramBot:
    def __init__(
        self,
        token: str,
        allowed: list[int] | None = None,
        serial: str | None = None,
    ):
        self.token = token
        self.allowed = {int(chat) for chat in (allowed or [])}
        self.serial = serial
        self.offset = 0
        self.username = ""

    # ------------------------------------------------------------- transporte
    def call(
        self,
        method: str,
        params: dict | None = None,
        files: dict | None = None,
        timeout: float = 60,
        retry: bool = True,
    ):
        url = API.format(token=self.token, method=method)
        body, headers = _encode(params or {}, files)
        request = urllib.request.Request(url, data=body, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                payload = json.loads(raw.decode("utf-8", "replace"))
            except ValueError:
                payload = {}
            if retry and payload.get("error_code") == 429:
                delay = payload.get("parameters", {}).get("retry_after", 3)
                time.sleep(min(int(delay), 30))
                return self.call(method, params, files, timeout, retry=False)
            detail = payload.get("description") or f"HTTP {exc.code}"
            raise TelegramError(detail) from exc
        except urllib.error.URLError as exc:
            raise TelegramError(f"sin conexión con Telegram: {exc.reason}") from exc
        if not payload.get("ok"):
            raise TelegramError(payload.get("description") or "respuesta inválida")
        return payload.get("result")

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict | None = None,
        markdown: bool = False,
    ):
        params = {
            "chat_id": chat_id,
            "text": text[:MAX_TEXT],
            "disable_web_page_preview": "true",
        }
        if markdown:
            params["parse_mode"] = "Markdown"
        if reply_markup is not None:
            params["reply_markup"] = json.dumps(reply_markup)
        self.call("sendMessage", params)

    def send_photo(self, chat_id: int, png: bytes, caption: str | None = None):
        params = {"chat_id": chat_id}
        if caption:
            params["caption"] = caption[:1000]
        files = {"photo": ("pantalla.png", png, "image/png")}
        self.call("sendPhoto", params, files, timeout=120)

    def send_document(
        self, chat_id: int, blob: bytes, filename: str, caption: str | None = None
    ):
        params = {"chat_id": chat_id}
        if caption:
            params["caption"] = caption[:1000]
        files = {"document": (filename, blob, "application/octet-stream")}
        self.call("sendDocument", params, files, timeout=120)

    def answer_callback(self, callback_id: str, text: str | None = None):
        params = {"callback_query_id": callback_id}
        if text:
            params["text"] = text[:200]
        try:
            self.call("answerCallbackQuery", params, timeout=20)
        except TelegramError:
            pass

    def get_file_bytes(self, file_id: str) -> bytes:
        info = self.call("getFile", {"file_id": file_id}, timeout=30)
        path = info.get("file_path")
        if not path:
            raise TelegramError("Telegram no devolvió la ruta del archivo")
        url = f"https://api.telegram.org/file/bot{self.token}/{path}"
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                return response.read()
        except (urllib.error.URLError, urllib.error.HTTPError) as exc:
            raise TelegramError(f"no pude descargar la foto: {exc}") from exc

    # --------------------------------------------------------------- arranque
    def run(self) -> None:
        me = self.call("getMe", timeout=20)
        self.username = me.get("username", "bot")
        print(f"Bot @{self.username} escuchando.")
        if self.allowed:
            print("Chats autorizados: " + ", ".join(map(str, sorted(self.allowed))))
        else:
            print(
                "[seguridad] Sin --allow: cualquier persona que encuentre el bot "
                "puede controlar el teléfono. Escribí /id y reiniciá con "
                "--allow TU_CHAT_ID."
            )
        while True:
            updates = self.call(
                "getUpdates",
                {
                    "offset": self.offset,
                    "timeout": 50,
                    "allowed_updates": json.dumps(["message", "callback_query"]),
                },
                timeout=65,
            )
            for update in updates:
                self.offset = max(self.offset, update["update_id"] + 1)
                try:
                    self.handle_update(update)
                except TelegramError as exc:
                    print(f"error de Telegram: {exc}", file=sys.stderr)
                except Exception as exc:  # noqa: BLE001
                    print(f"error manejando update: {exc}", file=sys.stderr)

    # ---------------------------------------------------------------- updates
    def handle_update(self, update: dict) -> None:
        if "callback_query" in update:
            self.handle_callback(update["callback_query"])
            return
        message = update.get("message") or update.get("edited_message")
        if message:
            self.handle_message(message)

    def allowed_chat(self, chat_id: int) -> bool:
        return not self.allowed or chat_id in self.allowed

    def handle_message(self, message: dict) -> None:
        chat_id = message["chat"]["id"]
        if not self.allowed_chat(chat_id):
            print(f"ignorado chat no autorizado: {chat_id}", file=sys.stderr)
            return

        if message.get("photo"):
            try:
                self.save_photo(message, chat_id)
            except adb.AdbError as exc:
                self.send_message(chat_id, f"❌ {exc}")
            except TelegramError as exc:
                self.send_message(chat_id, f"❌ {exc}")
            return

        command, argument = parse_command(message.get("text", ""))
        if command is None:
            self.send_message(
                chat_id,
                "Escribí /ayuda para ver los comandos, o mandame una foto "
                "para guardarla en el teléfono.",
            )
            return

        handlers = {
            "start": self.cmd_help,
            "ayuda": self.cmd_help,
            "help": self.cmd_help,
            "id": self.cmd_id,
            "estado": self.cmd_status,
            "foto": self.cmd_photo,
            "captura": self.cmd_photo,
            "tocar": self.cmd_tap,
            "tap": self.cmd_tap,
            "deslizar": self.cmd_swipe,
            "swipe": self.cmd_swipe,
            "texto": self.cmd_text,
            "tecla": self.cmd_key,
            "key": self.cmd_key,
            "apps": self.cmd_apps,
            "abrir": self.cmd_launch,
            "launch": self.cmd_launch,
        }
        handler = handlers.get(command)
        if handler is None:
            self.send_message(chat_id, "Comando desconocido. Probá /ayuda.")
            return
        try:
            handler(chat_id, argument)
        except ValueError as exc:
            self.send_message(chat_id, f"Uso: {exc}")
        except adb.AdbError as exc:
            self.send_message(chat_id, f"❌ {exc}")

    def handle_callback(self, callback: dict) -> None:
        message = callback.get("message") or {}
        chat_id = message.get("chat", {}).get("id")
        data = callback.get("data") or ""
        if chat_id is None or not self.allowed_chat(chat_id):
            return
        try:
            if data == "shot":
                self.answer_callback(callback["id"], "Capturando…")
                self.send_screenshot(chat_id)
            elif data.startswith("key:"):
                name = data[4:]
                adb.key(name, self.serial)
                self.answer_callback(callback["id"], f"✔ {name}")
            elif data.startswith("launch:"):
                package = data[7:]
                adb.launch(package, self.serial)
                self.answer_callback(callback["id"], "Abriendo…")
                self.send_message(chat_id, f"▶️ {package}")
            else:
                self.answer_callback(callback["id"])
        except adb.AdbError as exc:
            self.answer_callback(callback["id"], "Error")
            self.send_message(chat_id, f"❌ {exc}")

    # --------------------------------------------------------------- comandos
    def cmd_help(self, chat_id: int, argument: str) -> None:
        self.send_message(chat_id, HELP, reply_markup=KEYBOARD, markdown=True)

    def cmd_id(self, chat_id: int, argument: str) -> None:
        self.send_message(chat_id, f"Chat ID: {chat_id}")

    def cmd_status(self, chat_id: int, argument: str) -> None:
        data = adb.status(self.serial)
        battery = data["battery"]
        level = battery.get("level")
        charge = " (cargando)" if battery.get("charging") else ""
        text = (
            f"📱 {data.get('model') or 'Android'}\n"
            f"Android {data.get('android') or '?'} · SDK {data.get('sdk') or '?'}\n"
            f"🖥 {data.get('width')}×{data.get('height')}\n"
            f"🔋 {level}%{charge}\n"
            f"🔗 {data.get('serial')}"
        )
        self.send_message(chat_id, text, reply_markup=KEYBOARD)

    def cmd_photo(self, chat_id: int, argument: str) -> None:
        self.send_screenshot(chat_id, argument or None)

    def send_screenshot(self, chat_id: int, caption: str | None = None) -> None:
        png = adb.screenshot(self.serial)
        try:
            self.send_photo(chat_id, png, caption)
        except TelegramError:
            self.send_document(chat_id, png, "pantalla.png", caption)

    def cmd_tap(self, chat_id: int, argument: str) -> None:
        x, y = self._ints(argument, 2, "/tocar X Y")
        adb.tap(x, y, self.serial)
        self.send_message(chat_id, f"👆 Toqué en {x},{y}")

    def cmd_swipe(self, chat_id: int, argument: str) -> None:
        parts = argument.split()
        if len(parts) not in (4, 5):
            raise ValueError("/deslizar X1 Y1 X2 Y2 [ms]")
        try:
            values = [int(part) for part in parts]
        except ValueError:
            raise ValueError("/deslizar X1 Y1 X2 Y2 [ms]") from None
        duration = values[4] if len(values) == 5 else 300
        adb.swipe(values[0], values[1], values[2], values[3], duration, self.serial)
        self.send_message(
            chat_id,
            f"↔️ Deslicé {values[0]},{values[1]} → {values[2]},{values[3]}",
        )

    def cmd_text(self, chat_id: int, argument: str) -> None:
        if not argument:
            raise ValueError("/texto TEXTO")
        adb.input_text(argument, self.serial)
        self.send_message(chat_id, f"⌨️ Escribí: {argument}")

    def cmd_key(self, chat_id: int, argument: str) -> None:
        name = argument.strip()
        if not name:
            raise ValueError("/tecla back|home|recents|power|volume_up|…")
        adb.key(name, self.serial)
        self.send_message(chat_id, f"🔘 Tecla: {name}")

    def cmd_apps(self, chat_id: int, argument: str) -> None:
        packages = adb.apps(self.serial)
        needle = argument.strip().lower()
        matches = [pkg for pkg in packages if needle in pkg.lower()]
        if not matches:
            self.send_message(chat_id, "No encontré apps con ese filtro.")
            return
        rows = []
        for package in matches[:24]:
            data = "launch:" + package
            if len(data.encode("utf-8")) > MAX_BUTTON_DATA:
                continue
            rows.append([{"text": package, "callback_data": data}])
        text = f"📦 {len(matches)} app(s). Tocá una para abrirla:"
        if len(matches) > len(rows):
            text += f"\nMuestro {len(rows)}; afiná con /apps filtro"
        self.send_message(chat_id, text, reply_markup={"inline_keyboard": rows})

    def cmd_launch(self, chat_id: int, argument: str) -> None:
        package = argument.strip()
        if not package:
            raise ValueError("/abrir com.paquete")
        adb.launch(package, self.serial)
        self.send_message(chat_id, f"▶️ {package}")

    # ------------------------------------------------------------------ fotos
    def save_photo(self, message: dict, chat_id: int) -> None:
        photos = message["photo"]
        best = max(
            photos,
            key=lambda item: item.get("file_size")
            or item.get("width", 0) * item.get("height", 1),
        )
        blob = self.get_file_bytes(best["file_id"])
        name = time.strftime("telegram_%Y%m%d_%H%M%S.jpg")
        local = os.path.join(temp_dir(), name)
        with open(local, "wb") as handle:
            handle.write(blob)
        remote = "/sdcard/Download/" + name
        try:
            adb.push(local, remote, self.serial)
            try:
                adb.scan_file(remote, self.serial)
            except adb.AdbError:
                pass
        finally:
            try:
                os.unlink(local)
            except OSError:
                pass
        self.send_message(
            chat_id, f"🖼 Guardada en Download/{name} ({human_size(len(blob))})."
        )

    # --------------------------------------------------------------- helpers
    @staticmethod
    def _ints(argument: str, count: int, usage: str) -> list[int]:
        parts = argument.split()
        if len(parts) != count:
            raise ValueError(usage)
        try:
            return [int(part) for part in parts]
        except ValueError:
            raise ValueError(usage) from None
