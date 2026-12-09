#!/data/data/com.termux/files/usr/bin/env bash
# Prepara y arranca un servidor SSH solo con clave pública (sin contraseñas).
# Uso:
#   bash scripts/ssh-setup.sh
#   bash scripts/ssh-setup.sh --key "ssh-ed25519 AAAA... usuario@pc"
#   bash scripts/ssh-setup.sh --key-file /ruta/id_ed25519.pub
set -euo pipefail

PREFIX="${PREFIX:-/data/data/com.termux/files/usr}"
HOME_DIR="$HOME"
SSH_DIR="$HOME_DIR/.ssh"
CONFIG="$SSH_DIR/phonecontrol_sshd_config"
PIDFILE="$SSH_DIR/phonecontrol_sshd.pid"
PORT="${PHONECTL_SSH_PORT:-8022}"
USER_NAME="$(whoami)"

for tool in sshd ssh-keygen; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "Falta $tool. Instalá con: pkg install openssh" >&2
    exit 1
  fi
done

PUBKEY=""
case "${1:-}" in
  --key)
    PUBKEY="${2:-}"
    ;;
  --key-file)
    if [ ! -f "${2:-}" ]; then
      echo "No existe el archivo: ${2:-}" >&2
      exit 1
    fi
    PUBKEY="$(cat "$2")"
    ;;
  "")
    ;;
  *)
    echo "Opción desconocida: $1" >&2
    exit 1
    ;;
esac

mkdir -p "$SSH_DIR"
chmod 700 "$SSH_DIR"
touch "$SSH_DIR/authorized_keys"
chmod 600 "$SSH_DIR/authorized_keys"

if [ -n "$PUBKEY" ]; then
  if ! printf '%s\n' "$PUBKEY" | grep -Eq '^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp256) [A-Za-z0-9+/=]+( .*)?$'; then
    echo "La clave pública no parece válida." >&2
    exit 1
  fi
  if grep -Fxq "$PUBKEY" "$SSH_DIR/authorized_keys"; then
    echo "Esa clave ya estaba autorizada."
  else
    printf '%s\n' "$PUBKEY" >> "$SSH_DIR/authorized_keys"
    echo "Clave pública agregada."
  fi
fi

if [ ! -s "$SSH_DIR/authorized_keys" ]; then
  echo "Aviso: todavía no hay claves autorizadas. El SSH no aceptará accesos." >&2
  echo "Agregá la tuya con: bash scripts/ssh-setup.sh --key 'ssh-ed25519 AAAA...'" >&2
fi

cat > "$CONFIG" <<EOF
Port $PORT
ListenAddress 0.0.0.0
HostKey $PREFIX/etc/ssh/ssh_host_ed25519_key
HostKey $PREFIX/etc/ssh/ssh_host_rsa_key
HostKey $PREFIX/etc/ssh/ssh_host_ecdsa_key
PasswordAuthentication no
KbdInteractiveAuthentication no
ChallengeResponseAuthentication no
PubkeyAuthentication yes
PermitEmptyPasswords no
PermitRootLogin no
AllowUsers $USER_NAME
AuthorizedKeysFile .ssh/authorized_keys
PidFile $PIDFILE
Subsystem sftp $PREFIX/libexec/sftp-server
LogLevel INFO
EOF
chmod 600 "$CONFIG"

if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE" 2>/dev/null)" 2>/dev/null; then
  echo "==> Reiniciando sshd"
  kill "$(cat "$PIDFILE")" 2>/dev/null || true
  sleep 1
fi

echo "==> Arrancando sshd en el puerto $PORT"
"$PREFIX/bin/sshd" -f "$CONFIG"

sleep 1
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
  IP="$(python3 - <<'PY'
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    s.connect(("8.8.8.8", 80))
    print(s.getsockname()[0])
finally:
    s.close()
PY
)"
  echo
  echo "SSH activo."
  echo "  Red local:  ssh -p $PORT $USER_NAME@$IP"
  echo "  Archivos:   scp -P $PORT archivo $USER_NAME@$IP:~/"
  echo "  Claves:     $SSH_DIR/authorized_keys"
  echo "  Config:     $CONFIG"
  echo
  echo "Para acceso público sin tarjeta, usá Tailscale (ver README)."
else
  echo "sshd no quedó escuchando. Revisá $CONFIG" >&2
  exit 1
fi
