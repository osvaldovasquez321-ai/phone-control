#!/data/data/com.termux/files/usr/bin/env bash
# Instala ADB en Termux y explica cómo habilitar la depuración inalámbrica.
set -euo pipefail

echo "==> Instalando android-tools (adb)"
pkg update -y >/dev/null 2>&1 || true
pkg install -y android-tools

echo
echo "==> Versión de adb"
adb version

cat <<'TXT'

Siguiente paso (en el mismo teléfono):
  1. Ajustes > Información del teléfono > tocar "Número de compilación" 7 veces.
  2. Ajustes > Sistema > Opciones de desarrollador > activar "Depuración inalámbrica".
  3. Entrar en "Emparejar dispositivo con código".
  4. Ejecutar:  bash scripts/pair.sh
     (usa la IP:PUERTO y el código de 6 dígitos que muestra el diálogo)

Después levantá el panel con:
     python pc.py serve
TXT
