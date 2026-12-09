#!/data/data/com.termux/files/usr/bin/env bash
# Instala el agente oficial de ngrok para Android/Termux (ARM64 o ARM).
# Después hay que configurar el authtoken: ngrok config add-authtoken TU_TOKEN
set -euo pipefail

if command -v ngrok >/dev/null 2>&1; then
  ngrok version
  exit 0
fi

echo "==> Descargando ngrok"
case "$(uname -m)" in
  aarch64 | arm64) url="https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-arm64.tgz" ;;
  armv7l | arm) url="https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-arm.tgz" ;;
  *)
    echo "Arquitectura no soportada por este script: $(uname -m)" >&2
    echo "Descargá el binario a mano desde https://ngrok.com/download" >&2
    exit 1
    ;;
esac

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
curl -fL --retry 3 "$url" -o "$tmp/ngrok.tgz"
tar -xzf "$tmp/ngrok.tgz" -C "$tmp"
install -m 700 "$tmp/ngrok" "$PREFIX/bin/ngrok"
ngrok version

if [ ! -f /etc/resolv.conf ] && ! command -v proot >/dev/null 2>&1; then
  echo "==> Instalando proot (ngrok lo usa para resolver DNS en Android)"
  pkg install -y proot || true
fi

echo
echo "Falta el authtoken (cuenta gratuita):"
echo "  1. https://dashboard.ngrok.com/signup"
echo "  2. https://dashboard.ngrok.com/get-started/your-authtoken"
echo "  3. ngrok config add-authtoken TU_TOKEN"
echo "     o agregá ngrok_token=TU_TOKEN a ~/.config/phone-control/config.env"
