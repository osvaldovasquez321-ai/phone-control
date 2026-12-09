#!/data/data/com.termux/files/usr/bin/env bash
# Instala cloudflared (paquete de Termux o binario oficial como respaldo).
set -euo pipefail

if command -v cloudflared >/dev/null 2>&1; then
  cloudflared --version
  exit 0
fi

echo "==> Probando el paquete de Termux"
if pkg install -y cloudflared; then
  cloudflared --version
  exit 0
fi

echo "==> El paquete falló; descargando binario oficial"
case "$(uname -m)" in
  aarch64 | arm64) asset="cloudflared-linux-arm64" ;;
  armv7l | arm) asset="cloudflared-linux-arm" ;;
  x86_64 | amd64) asset="cloudflared-linux-amd64" ;;
  *)
    echo "Arquitectura no soportada: $(uname -m)" >&2
    exit 1
    ;;
esac
curl -fL --retry 3 \
  "https://github.com/cloudflare/cloudflared/releases/latest/download/$asset" \
  -o "$PREFIX/bin/cloudflared"
chmod +x "$PREFIX/bin/cloudflared"
cloudflared --version
