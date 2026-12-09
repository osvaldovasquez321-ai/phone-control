#!/data/data/com.termux/files/usr/bin/env bash
# Empareja este teléfono con su propia depuración inalámbrica.
set -euo pipefail

ADB="${ADB:-adb}"
if ! command -v "$ADB" >/dev/null 2>&1; then
  echo "Falta adb. Ejecutá: bash scripts/setup-termux.sh" >&2
  exit 1
fi

cat <<'TXT'
Ajustes > Opciones de desarrollador > Depuración inalámbrica >
"Emparejar dispositivo con código". Copiá IP:PUERTO y el código.
TXT

read -r -p "IP:PUERTO de emparejamiento: " pair_address
read -r -p "Código de 6 dígitos: " pair_code

"$ADB" pair "$pair_address" "$pair_code"

echo
echo "==> Buscando el puerto de conexión por mDNS…"
"$ADB" mdns services || true

echo
read -r -p "IP:PUERTO de conexión (Enter para autodetectar): " connect_address
if [ -n "$connect_address" ]; then
  "$ADB" connect "$connect_address"
else
  bash "$(dirname "$0")/connect.sh"
fi

echo
"$ADB" devices
