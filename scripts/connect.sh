#!/data/data/com.termux/files/usr/bin/env bash
# Reconecta usando el descubrimiento mDNS de ADB.
set -euo pipefail

ADB="${ADB:-adb}"
if ! command -v "$ADB" >/dev/null 2>&1; then
  echo "Falta adb. Ejecutá: bash scripts/setup-termux.sh" >&2
  exit 1
fi

addrs=()
while IFS= read -r addr; do
  [ -n "$addr" ] && addrs+=("$addr")
done < <("$ADB" mdns services 2>/dev/null | awk '/_adb-tls-connect\._tcp/ {print $NF}')

if [ ${#addrs[@]} -eq 0 ]; then
  echo "No encontré dispositivos por mDNS." >&2
  echo "Probá a mano: adb connect IP:PUERTO" >&2
  exit 1
fi

for addr in "${addrs[@]}"; do
  echo "==> Conectando a $addr"
  "$ADB" connect "$addr" || true
done

echo
"$ADB" devices
