#!/data/data/com.termux/files/usr/bin/env bash
# Túnel TCP de ngrok hacia el SSH local (requiere tarjeta en ngrok gratis).
set -euo pipefail

cd "$(dirname "$0")/.."
PORT="${PHONECTL_SSH_PORT:-8022}"
RESOLV="$HOME/.config/phone-control/resolv.conf"

if ! command -v ngrok >/dev/null 2>&1; then
  echo "Falta ngrok. Ejecutá: bash scripts/install-ngrok.sh" >&2
  exit 1
fi

if python3 - "$PORT" <<'PY'
import socket, sys
sock = socket.socket()
sock.settimeout(3)
try:
    sock.connect(("127.0.0.1", int(sys.argv[1])))
except OSError:
    raise SystemExit(1)
finally:
    sock.close()
PY
then
  :
else
  echo "SSH no está escuchando en $PORT. Ejecutá primero: bash scripts/ssh-setup.sh" >&2
  exit 1
fi

echo "Abriendo túnel TCP hacia 127.0.0.1:$PORT …"
echo "Si aparece ERR_NGROK_8013, ngrok gratis exige tarjeta para TCP."
echo

ARGS=(ngrok tcp "$PORT" --log stdout)
if [ ! -f /etc/resolv.conf ] && command -v proot >/dev/null 2>&1 && [ -f "$RESOLV" ]; then
  exec proot -b "$RESOLV:/etc/resolv.conf" "${ARGS[@]}"
fi
exec "${ARGS[@]}"
