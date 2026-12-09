"""Cliente ADB mínimo, sin dependencias externas.

Todo pasa por el binario `adb`. Si no está instalado, se lanza AdbError con
un mensaje que explica cómo instalarlo (ver scripts/setup-termux.sh).
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess

KEYCODES: dict[str, int] = {
    "back": 4,
    "home": 3,
    "recents": 187,
    "app_switch": 187,
    "menu": 82,
    "enter": 66,
    "delete": 67,
    "tab": 61,
    "space": 62,
    "escape": 111,
    "power": 26,
    "wakeup": 224,
    "sleep": 223,
    "volume_up": 24,
    "volume_down": 25,
    "mute": 164,
    "play_pause": 85,
    "next": 87,
    "previous": 88,
    "camera": 27,
    "search": 84,
}

_SIZE_RE = re.compile(r"(Physical|Override) size:\s*(\d+)x(\d+)")
_PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")
_LEVEL_RE = re.compile(r"level:\s*(\d+)")
_STATUS_RE = re.compile(r"status:\s*(\d+)")
_POWERED_RE = re.compile(r"(AC|USB|Wireless|Dock) powered:\s*true")


class AdbError(RuntimeError):
    """Error de ADB o del dispositivo. `code` es el HTTP status sugerido."""

    def __init__(self, message: str, code: int = 502):
        super().__init__(message)
        self.code = code


def adb_bin() -> str:
    return os.environ.get("PHONECTL_ADB") or shutil.which("adb") or "adb"


def _adb(
    args: list[str],
    serial: str | None = None,
    timeout: float = 30.0,
    data: bytes | None = None,
) -> bytes:
    cmd = [adb_bin()]
    if serial:
        cmd += ["-s", serial]
    cmd += args
    try:
        proc = subprocess.run(cmd, input=data, capture_output=True, timeout=timeout)
    except FileNotFoundError as exc:
        raise AdbError(
            "adb no está instalado. Ejecutá scripts/setup-termux.sh "
            "(o `pkg install android-tools`).",
            503,
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise AdbError(f"adb tardó más de {timeout:g}s en responder", 504) from exc

    if proc.returncode != 0:
        detail = proc.stderr.decode(errors="replace").strip()
        if not detail:
            detail = proc.stdout.decode(errors="replace").strip()
        raise AdbError(detail or f"adb terminó con código {proc.returncode}")
    return proc.stdout


def _text(*args: str, serial: str | None = None, timeout: float = 30.0) -> str:
    return _adb(list(args), serial, timeout).decode(errors="replace")


def run_command(*args: str, timeout: float = 60.0) -> str:
    """Ejecuta un subcomando adb libre (pair, connect, mdns, ...)."""
    return _adb(list(args), None, timeout).decode(errors="replace")


# --------------------------------------------------------------------------- #
# Dispositivos
# --------------------------------------------------------------------------- #


def connected() -> list[dict[str, str]]:
    """Lista los dispositivos que ve adb, con su estado."""
    rows: list[dict[str, str]] = []
    for line in _text("devices", timeout=15).splitlines():
        line = line.rstrip()
        if not line or "\t" not in line or line.startswith("List of devices"):
            continue
        serial, _, state = line.partition("\t")
        rows.append({"serial": serial, "state": state.strip()})
    return rows


def resolve_serial(serial: str | None = None) -> str:
    """Devuelve el serial a usar, con errores explicativos si no hay ninguno."""
    if serial:
        return serial
    rows = connected()
    ready = [row for row in rows if row["state"] == "device"]
    if ready:
        return ready[0]["serial"]
    if rows:
        states = ", ".join(f"{row['serial']} ({row['state']})" for row in rows)
        raise AdbError(
            f"el dispositivo no está listo: {states}. "
            "Revisá que la depuración inalámbrica siga activa y reconectá.",
            503,
        )
    raise AdbError(
        "no hay ningún dispositivo conectado. Emparejá con "
        "`python pc.py pair IP:PUERTO CODIGO` y luego `python pc.py connect`.",
        503,
    )


# --------------------------------------------------------------------------- #
# Estado del dispositivo
# --------------------------------------------------------------------------- #


def parse_size(text: str) -> tuple[int | None, int | None]:
    physical = None
    override = None
    for label, width, height in _SIZE_RE.findall(text):
        if label == "Override":
            override = (int(width), int(height))
        else:
            physical = (int(width), int(height))
    chosen = override or physical
    return chosen if chosen else (None, None)


def battery_info(serial: str | None = None) -> dict:
    raw = _text("shell", "dumpsys", "battery", serial=serial)
    level = None
    status = None
    powered = False
    for line in raw.splitlines():
        line = line.strip()
        match = _LEVEL_RE.match(line)
        if match:
            level = int(match.group(1))
            continue
        match = _STATUS_RE.match(line)
        if match:
            status = int(match.group(1))
            continue
        if _POWERED_RE.match(line):
            powered = True
    return {"level": level, "charging": powered or status in (2, 5)}


def status(serial: str | None = None) -> dict:
    serial = resolve_serial(serial)
    width, height = parse_size(_text("shell", "wm", "size", serial=serial))
    return {
        "serial": serial,
        "model": _text("shell", "getprop", "ro.product.model", serial=serial).strip(),
        "android": _text(
            "shell", "getprop", "ro.build.version.release", serial=serial
        ).strip(),
        "sdk": _text("shell", "getprop", "ro.build.version.sdk", serial=serial).strip(),
        "width": width,
        "height": height,
        "battery": battery_info(serial=serial),
    }


def apps(serial: str | None = None) -> list[str]:
    serial = resolve_serial(serial)
    packages: list[str] = []
    for flag in ("-3", "-e"):
        raw = _text("shell", "pm", "list", "packages", flag, serial=serial)
        packages = sorted(
            line.split(":", 1)[1].strip()
            for line in raw.splitlines()
            if line.startswith("package:")
        )
        if packages:
            break
    return packages


def screenshot(serial: str | None = None) -> bytes:
    serial = resolve_serial(serial)
    png = _adb(["exec-out", "screencap", "-p"], serial, timeout=30)
    if not png.startswith(b"\x89PNG"):
        raise AdbError("el dispositivo no devolvió una captura PNG válida")
    return png


# --------------------------------------------------------------------------- #
# Acciones
# --------------------------------------------------------------------------- #


def tap(x: int, y: int, serial: str | None = None) -> str:
    serial = resolve_serial(serial)
    return _text(
        "shell", "input", "tap", str(int(x)), str(int(y)), serial=serial
    ).strip()


def swipe(
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    duration: int = 300,
    serial: str | None = None,
) -> str:
    serial = resolve_serial(serial)
    return _text(
        "shell",
        "input",
        "swipe",
        str(int(x1)),
        str(int(y1)),
        str(int(x2)),
        str(int(y2)),
        str(int(duration)),
        serial=serial,
    ).strip()


def input_text(text: str, serial: str | None = None) -> str:
    """Escribe texto ASCII. `input text` no soporta Unicode en la mayoría de equipos."""
    serial = resolve_serial(serial)
    payload = str(text).replace(" ", "%s")
    # Un solo argumento: adb lo entrega al shell del dispositivo ya citado.
    return _text(
        "shell", "input text " + shlex.quote(payload), serial=serial
    ).strip()


def key(name: str, serial: str | None = None) -> str:
    name = str(name).lower()
    code = KEYCODES.get(name)
    if code is None:
        valid = ", ".join(sorted(KEYCODES))
        raise AdbError(f"tecla desconocida: {name}. Válidas: {valid}", 400)
    serial = resolve_serial(serial)
    return _text(
        "shell", "input", "keyevent", str(code), serial=serial
    ).strip()


def launch(package: str, serial: str | None = None) -> str:
    if not _PACKAGE_RE.match(str(package)):
        raise AdbError(f"nombre de paquete inválido: {package}", 400)
    serial = resolve_serial(serial)
    return _text(
        "shell",
        "monkey",
        "-p",
        package,
        "-c",
        "android.intent.category.LAUNCHER",
        "1",
        serial=serial,
    ).strip()


def push(local_path: str, remote_path: str, serial: str | None = None) -> str:
    """Copia un archivo local al dispositivo (por ejemplo a /sdcard/Download)."""
    serial = resolve_serial(serial)
    return _text("push", local_path, remote_path, serial=serial, timeout=120).strip()


def scan_file(remote_path: str, serial: str | None = None) -> str:
    """Pide al dispositivo que indexe un archivo nuevo en la galería."""
    serial = resolve_serial(serial)
    return _text(
        "shell",
        "am",
        "broadcast",
        "-a",
        "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
        "-d",
        f"file://{remote_path}",
        serial=serial,
    ).strip()
