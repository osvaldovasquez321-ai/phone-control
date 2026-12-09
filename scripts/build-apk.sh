#!/data/data/com.termux/files/usr/bin/env bash
# Compila la app de accesibilidad (sin Android Studio) y la deja firmada.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$PWD"
OUT="$ROOT/build"
SDK="${PHONECTL_SDK:-$HOME/.cache/phone-control/android-sdk}"
JAR="$SDK/android.jar"
PKG="com.valdoplox.phonecontrol"

for tool in aapt javac d8 apksigner keytool curl unzip; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "Falta $tool. Instalá con: pkg install aapt apksigner d8 openjdk-17 curl unzip" >&2
    exit 1
  fi
done

if [ ! -f "$JAR" ]; then
  echo "==> Descargando android.jar (API 34, ~63 MB)"
  mkdir -p "$SDK"
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  curl -fL --retry 3 \
    "https://dl.google.com/android/repository/platform-34-ext7_r03.zip" \
    -o "$tmp/platform.zip"
  unzip -q "$tmp/platform.zip" -d "$tmp/platform"
  found="$(find "$tmp/platform" -name android.jar -type f | head -1)"
  if [ -z "$found" ]; then
    echo "No encontré android.jar dentro del zip" >&2
    exit 1
  fi
  cp "$found" "$JAR"
  echo "==> android.jar listo en $JAR"
fi

echo "==> Limpiando build"
rm -rf "$OUT"
mkdir -p "$OUT/classes" "$OUT/dex" "$OUT/gen"

echo "==> Empaquetando recursos y generando R.java"
aapt package -f \
  -M android/AndroidManifest.xml \
  -S android/res \
  -I "$JAR" \
  -J "$OUT/gen" \
  -F "$OUT/base.apk"

echo "==> Compilando Java"
find android/java "$OUT/gen" -name '*.java' > "$OUT/sources.txt"
javac --release 8 -classpath "$JAR" \
  -d "$OUT/classes" @"$OUT/sources.txt"

echo "==> Convirtiendo a DEX"
find "$OUT/classes" -name '*.class' > "$OUT/classes.txt"
d8 --lib "$JAR" --min-api 30 --output "$OUT/dex" @"$OUT/classes.txt"

echo "==> Agregando classes.dex"
(
  cd "$OUT/dex"
  aapt add "$OUT/base.apk" classes.dex >/dev/null
)

echo "==> Firmando"
KS="$HOME/.config/phone-control/phone-control.keystore"
if [ ! -f "$KS" ]; then
  mkdir -p "$(dirname "$KS")"
  keytool -genkeypair \
    -keystore "$KS" \
    -storepass phonecontrol -keypass phonecontrol \
    -alias phonecontrol -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=Phone Control, O=Local, C=AR" >/dev/null 2>&1
  chmod 600 "$KS"
fi
apksigner sign \
  --ks "$KS" \
  --ks-key-alias phonecontrol \
  --ks-pass pass:phonecontrol \
  --key-pass pass:phonecontrol \
  --min-sdk-version 30 \
  --v1-signing-enabled true \
  --v2-signing-enabled true \
  --v3-signing-enabled true \
  --out "$OUT/phone-control.apk" \
  "$OUT/base.apk"
apksigner verify --print-certs "$OUT/phone-control.apk" | head -3

echo
echo "APK listo: $OUT/phone-control.apk"
echo "Instalalo con: bash scripts/install-apk.sh"
