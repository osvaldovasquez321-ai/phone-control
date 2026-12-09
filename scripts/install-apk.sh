#!/data/data/com.termux/files/usr/bin/env bash
# Abre el instalador de Android con la APK compilada.
set -euo pipefail

cd "$(dirname "$0")/.."
APK="$PWD/build/phone-control.apk"

if [ ! -f "$APK" ]; then
  echo "No existe $APK. Compilá primero: bash scripts/build-apk.sh" >&2
  exit 1
fi

if ! command -v termux-open >/dev/null 2>&1; then
  echo "Falta termux-open (paquete termux-api)." >&2
  exit 1
fi

termux-open "$APK"
echo "Se abrió el instalador. Aceptá la instalación y después activá la accesibilidad."
