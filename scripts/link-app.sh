#!/data/data/com.termux/files/usr/bin/env bash
# Vincula la app Phone Control con Termux leyendo el token del portapapeles.
# Uso: 1) en la app tocá «Copiar token»  2) volvé a Termux  3) bash scripts/link-app.sh
set -euo pipefail

cd "$(dirname "$0")/.."
CONFIG="${PHONECTL_CONFIG:-$HOME/.config/phone-control/config.env}"
PORT="${PHONECTL_ACCESS_PORT:-8766}"

if ! command -v termux-clipboard-get >/dev/null 2>&1; then
  echo "Falta termux-clipboard-get. Instalá el paquete termux-api." >&2
  exit 1
fi

mkdir -p "$(dirname "$CONFIG")"
touch "$CONFIG"
chmod 600 "$CONFIG"

TOKEN="$(timeout 10 termux-clipboard-get 2>/dev/null | tr -d '[:space:]' || true)"
if ! printf '%s' "$TOKEN" | grep -Eq '^[0-9a-fA-F]{32}$'; then
  echo "El portapapeles no tiene un token válido (32 caracteres hex)." >&2
  echo "Abrí «Phone Control», tocá «Copiar token» y repetí el comando." >&2
  exit 1
fi

python3 - "$CONFIG" "$PORT" "$TOKEN" <<'PY'
import sys
from pathlib import Path

config = Path(sys.argv[1])
port = sys.argv[2]
token = sys.argv[3]
wanted = {"backend": "accessibility", "access_port": port, "access_token": token}

lines = config.read_text(encoding="utf-8").splitlines() if config.exists() else []
seen = set()
out = []
for line in lines:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        out.append(line)
        continue
    key = stripped.split("=", 1)[0].strip().lower()
    if key in wanted:
        if key not in seen:
            out.append(f"{key}={wanted[key]}")
            seen.add(key)
        continue
    out.append(line)

for key, value in wanted.items():
    if key not in seen:
        out.append(f"{key}={value}")

config.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
print(f"Guardado en {config} (token ...{token[-4:]})")
PY

chmod 600 "$CONFIG"

echo "==> Probando la app en 127.0.0.1:$PORT"
if PHONECTL_BACKEND=accessibility python3 pc.py status; then
  echo "Listo: backend de accesibilidad conectado."
else
  echo "La app no respondió. Verificá que el servicio de accesibilidad esté ACTIVO." >&2
  exit 1
fi
