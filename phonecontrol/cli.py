"""CLI de phone-control."""

from __future__ import annotations

import argparse
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
from collections import deque
from pathlib import Path

from . import __version__, adb, server

TUNNEL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com(?![a-z0-9.-])")

RATE_LIMIT_HINT = (
    "Cloudflare limitó los túneles rápidos por IP (HTTP 429).\n"
    "Esperá unos minutos y reintentá, o usá un túnel con nombre\n"
    "(cuenta de Cloudflare) o Tailscale."
)


def tunnel_error_hint(lines: list[str]) -> str | None:
    """Explica el error más común de los túneles rápidos, si aparece."""
    if any("429" in line for line in lines):
        return RATE_LIMIT_HINT
    return None


def _status_line(data: dict) -> str:
    battery = data.get("battery") or {}
    charge = "cargando" if battery.get("charging") else "batería"
    level = battery.get("level")
    level_txt = f"{level}% {charge}" if level is not None else "batería desconocida"
    return (
        f"{data.get('model') or 'dispositivo'} · Android {data.get('android') or '?'} "
        f"· {data.get('width')}x{data.get('height')} · {level_txt} · {data.get('serial')}"
    )


def cmd_status(args: argparse.Namespace) -> int:
    print(_status_line(adb.status(args.serial)))
    return 0


def cmd_devices(args: argparse.Namespace) -> int:
    rows = adb.connected()
    if not rows:
        print("Sin dispositivos. Emparejá con `python pc.py pair ...`.")
        return 1
    for row in rows:
        mark = "*" if row["state"] == "device" else " "
        print(f"{mark} {row['serial']}\t{row['state']}")
    return 0


def cmd_shot(args: argparse.Namespace) -> int:
    out = Path(args.out)
    out.write_bytes(adb.screenshot(args.serial))
    print(f"Captura guardada en {out} ({out.stat().st_size} bytes)")
    return 0


def cmd_tap(args: argparse.Namespace) -> int:
    adb.tap(args.x, args.y, args.serial)
    print(f"tap {args.x},{args.y}")
    return 0


def cmd_swipe(args: argparse.Namespace) -> int:
    adb.swipe(args.x1, args.y1, args.x2, args.y2, args.ms, args.serial)
    print(f"swipe {args.x1},{args.y1} -> {args.x2},{args.y2} ({args.ms} ms)")
    return 0


def cmd_text(args: argparse.Namespace) -> int:
    adb.input_text(args.text, args.serial)
    print("texto enviado")
    return 0


def cmd_key(args: argparse.Namespace) -> int:
    adb.key(args.name, args.serial)
    print(f"tecla {args.name}")
    return 0


def cmd_apps(args: argparse.Namespace) -> int:
    for package in adb.apps(args.serial):
        print(package)
    return 0


def cmd_launch(args: argparse.Namespace) -> int:
    print(adb.launch(args.package, args.serial).strip())
    return 0


def cmd_pair(args: argparse.Namespace) -> int:
    print(adb.run_command("pair", args.address, args.code).strip())
    print("\nAhora conectá con: python pc.py connect [IP:PUERTO]")
    return 0


def cmd_connect(args: argparse.Namespace) -> int:
    if args.address:
        print(adb.run_command("connect", args.address).strip())
    else:
        found = _mdns_addresses()
        if not found:
            print(
                "No encontré el servicio por mDNS. Pasá la dirección a mano, "
                "por ejemplo: python pc.py connect 192.168.1.50:41234"
            )
            return 1
        for address in found:
            print(adb.run_command("connect", address).strip())
    return cmd_devices(args)


def cmd_mdns(args: argparse.Namespace) -> int:
    print(adb.run_command("mdns", "services").strip())
    return 0


def _mdns_addresses() -> list[str]:
    found: list[str] = []
    try:
        raw = adb.run_command("mdns", "services")
    except adb.AdbError:
        return found
    for line in raw.splitlines():
        fields = line.split()
        if len(fields) >= 2 and "_adb-tls-connect._tcp" in fields[0]:
            address = fields[-1]
            if ":" in address:
                found.append(address)
    return found


def cmd_serve(args: argparse.Namespace) -> int:
    token = args.token or os.environ.get("PHONECTL_TOKEN")
    token = server.ensure_token(args.host, token)
    try:
        httpd = server.make_server(args.host, args.port, token)
    except OSError as exc:
        print(f"No pude abrir {args.host}:{args.port}: {exc}", file=sys.stderr)
        return 1
    port = httpd.server_address[1]
    local_url = f"http://127.0.0.1:{port}/"
    print(f"Panel listo: {local_url}")
    if args.host in ("0.0.0.0", "::"):
        print(f"En la red local: http://{server.lan_ip()}:{port}/")
    if token:
        print(f"Token: {token}")
    print("Ctrl+C para detener.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nCerrando…")
    finally:
        httpd.server_close()
    return 0


def cmd_tunnel(args: argparse.Namespace) -> int:
    binary = shutil.which("cloudflared")
    if not binary:
        print(
            "Falta cloudflared. Ejecutá: bash scripts/install-cloudflared.sh",
            file=sys.stderr,
        )
        return 1

    token = (
        args.token
        or os.environ.get("PHONECTL_TOKEN")
        or secrets.token_urlsafe(18)
    )
    try:
        httpd = server.make_server("127.0.0.1", args.port, token)
    except OSError as exc:
        print(f"No pude abrir 127.0.0.1:{args.port}: {exc}", file=sys.stderr)
        return 1
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print(f"Panel local: http://127.0.0.1:{port}/", flush=True)

    command = [
        binary,
        "tunnel",
        "--url",
        f"http://127.0.0.1:{port}",
        "--no-autoupdate",
        "--protocol",
        "http2",
    ]
    proc = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    found: dict[str, str] = {}
    ready = threading.Event()
    tail: deque[str] = deque(maxlen=10)

    def pump() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip()
            tail.append(line)
            match = TUNNEL_RE.search(line)
            if match:
                found.setdefault("url", match.group(0))
                ready.set()
            elif line and (
                "ERR" in line
                or "Registered tunnel connection" in line
                or "Quick Tunnel" in line
            ):
                print(f"  [cloudflared] {line}", file=sys.stderr, flush=True)
        ready.set()

    threading.Thread(target=pump, daemon=True).start()

    def stop(signum, frame) -> None:
        raise KeyboardInterrupt

    previous = {}
    for name in ("SIGTERM", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            previous[sig] = signal.signal(sig, stop)
        except (ValueError, OSError):
            pass

    try:
        print("Esperando la URL de Cloudflare…", flush=True)
        ready.wait(timeout=60)
        if "url" not in found:
            print(
                "No obtuve la URL del túnel tras 60 s.",
                file=sys.stderr,
            )
            if tail:
                print("Últimas líneas de cloudflared:", file=sys.stderr)
                for line in tail:
                    print(f"  {line}", file=sys.stderr)
            hint = tunnel_error_hint(list(tail))
            if hint:
                print(hint, file=sys.stderr)
            print(
                f"Probá a mano: cloudflared tunnel --url http://127.0.0.1:{port}",
                file=sys.stderr,
            )
            return 1

        url = found["url"]
        print("=" * 64, flush=True)
        print(f"Enlace público: {url}/?token={token}", flush=True)
        print(f"Token: {token}", flush=True)
        print("Quien tenga ese enlace Y el token puede controlar el teléfono.")
        print("Ctrl+C para cerrar el túnel.")
        print("=" * 64, flush=True)
        proc.wait()
    except KeyboardInterrupt:
        print("\nCerrando túnel…", flush=True)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        httpd.shutdown()
        httpd.server_close()
        for sig, handler in previous.items():
            try:
                signal.signal(sig, handler)
            except (ValueError, OSError):
                pass
    return 0


def cmd_bot(args: argparse.Namespace) -> int:
    from .telegram import TelegramBot, TelegramError

    token = args.token or os.environ.get("PHONECTL_TELEGRAM_TOKEN")
    if not token:
        print(
            "Falta el token del bot.\n"
            "  1. En Telegram, hablá con @BotFather y usá /newbot.\n"
            "  2. Copiá el token y ejecutá:\n"
            "     python pc.py bot --token 123456:ABC --allow TU_CHAT_ID\n"
            "  3. Tu chat id aparece con /id dentro del bot.",
            file=sys.stderr,
        )
        return 1
    bot = TelegramBot(token, allowed=args.allow, serial=args.serial)
    try:
        bot.run()
    except KeyboardInterrupt:
        print("\nBot detenido.")
    except TelegramError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pc",
        description="Controlá tu propio Android desde Termux mediante ADB.",
    )
    parser.add_argument("--serial", help="serial de adb (si hay varios dispositivos)")
    parser.add_argument(
        "--version", action="version", version=f"phone-control {__version__}"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("serve", help="levantar el panel web")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--token", help="token de acceso (o variable PHONECTL_TOKEN)")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser(
        "tunnel", help="exponer el panel por un enlace de Cloudflare"
    )
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--token", help="token de acceso (se genera si falta)")
    p.set_defaults(func=cmd_tunnel)

    p = sub.add_parser("bot", help="bot de Telegram para controlar el teléfono")
    p.add_argument("--token", help="token de @BotFather")
    p.add_argument(
        "--allow",
        action="append",
        type=int,
        default=[],
        metavar="CHAT_ID",
        help="chat id autorizado (repetible)",
    )
    p.set_defaults(func=cmd_bot)

    sub.add_parser("status", help="estado del dispositivo").set_defaults(
        func=cmd_status
    )
    sub.add_parser("devices", help="dispositivos conectados").set_defaults(
        func=cmd_devices
    )
    sub.add_parser("mdns", help="listar servicios ADB descubiertos").set_defaults(
        func=cmd_mdns
    )

    p = sub.add_parser("shot", help="guardar una captura de pantalla")
    p.add_argument("--out", default="pantalla.png")
    p.set_defaults(func=cmd_shot)

    p = sub.add_parser("tap", help="tocar un punto")
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)
    p.set_defaults(func=cmd_tap)

    p = sub.add_parser("swipe", help="deslizar")
    p.add_argument("x1", type=int)
    p.add_argument("y1", type=int)
    p.add_argument("x2", type=int)
    p.add_argument("y2", type=int)
    p.add_argument("--ms", type=int, default=300)
    p.set_defaults(func=cmd_swipe)

    p = sub.add_parser("text", help="escribir texto (solo ASCII)")
    p.add_argument("text")
    p.set_defaults(func=cmd_text)

    p = sub.add_parser("key", help="pulsar una tecla (back, home, power, ...)")
    p.add_argument("name")
    p.set_defaults(func=cmd_key)

    sub.add_parser("apps", help="listar paquetes instalados").set_defaults(
        func=cmd_apps
    )

    p = sub.add_parser("launch", help="abrir una app por paquete")
    p.add_argument("package")
    p.set_defaults(func=cmd_launch)

    p = sub.add_parser("pair", help="emparejar depuración inalámbrica")
    p.add_argument("address", help="IP:PUERTO del diálogo de emparejamiento")
    p.add_argument("code", help="código de 6 dígitos")
    p.set_defaults(func=cmd_pair)

    p = sub.add_parser("connect", help="conectar (autodetecta por mDNS)")
    p.add_argument("address", nargs="?")
    p.set_defaults(func=cmd_connect)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except adb.AdbError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
