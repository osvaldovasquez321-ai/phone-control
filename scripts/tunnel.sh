#!/data/data/com.termux/files/usr/bin/env bash
# Atajo para `python pc.py tunnel`.
set -euo pipefail

cd "$(dirname "$0")/.."
if ! command -v cloudflared >/dev/null 2>&1 && ! command -v ngrok >/dev/null 2>&1; then
  echo "Falta cloudflared o ngrok. Ejecutá:" >&2
  echo "  bash scripts/install-cloudflared.sh" >&2
  echo "  bash scripts/install-ngrok.sh" >&2
  exit 1
fi
exec python pc.py tunnel "$@"
