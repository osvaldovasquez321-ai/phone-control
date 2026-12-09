"""CLI de phone-control."""

from __future__ import annotations

import argparse
import os
import shlex
import sys
from pathlib import Path

from . import __version__, adb, server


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
