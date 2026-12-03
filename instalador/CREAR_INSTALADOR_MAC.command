#!/bin/bash
# Master Clip - crea el instalador para Mac (.dmg).
# Uso: copia la carpeta master_clip a una Mac y haz doble clic en este archivo.
# (Si macOS no deja abrirlo: clic derecho > Abrir.)
set -e
cd "$(dirname "$0")/.."
ROOT="$PWD"
ARCH="$(uname -m)"   # arm64 (chip M) o x86_64 (Intel)
echo "== Master Clip: creando instalador para Mac ($ARCH) =="

# 1) Python 3.12 (o 3.11 / 3.13)
PY=""
for v in python3.12 python3.13 python3.11 python3; do
  if command -v "$v" >/dev/null 2>&1; then PY="$v"; break; fi
done
if [ -z "$PY" ]; then
  echo "Falta Python. Instalalo desde https://www.python.org/downloads/macos/ y vuelve a abrir este archivo."
  open "https://www.python.org/downloads/macos/"
  read -p "Pulsa Enter para cerrar"; exit 1
fi
echo "Usando $($PY --version)"

# 2) Entorno y dependencias
$PY -m venv .venv-mac
source .venv-mac/bin/activate
python -m pip install --upgrade pip -q
pip install -r requirements.txt -q

# 3) FFmpeg estatico con subtitulos (libass)
mkdir -p ff-mac
if [ ! -x ff-mac/ffmpeg ]; then
  A=$([ "$ARCH" = "arm64" ] && echo arm64 || echo amd64)
  curl -sSL -o ff-mac/ffmpeg.zip  "https://ffmpeg.martin-riedl.de/redirect/latest/macos/$A/release/ffmpeg.zip"
  curl -sSL -o ff-mac/ffprobe.zip "https://ffmpeg.martin-riedl.de/redirect/latest/macos/$A/release/ffprobe.zip"
  (cd ff-mac && unzip -o -q ffmpeg.zip && unzip -o -q ffprobe.zip && chmod +x ffmpeg ffprobe)
  xattr -dr com.apple.quarantine ff-mac 2>/dev/null || true
fi
ff-mac/ffmpeg -hide_banner -filters | grep -q " ass " || { echo "El FFmpeg descargado no tiene subtitulos (libass)."; exit 1; }
export MC_FFMPEG_DIR="$ROOT/ff-mac"

# 4) Empaquetar la app
cd instalador
python make_icon.py
python -m PyInstaller MasterClip.spec --noconfirm

# 5) Crear el .dmg
rm -rf dmg && mkdir -p dmg salida
cp -R "dist/Master Clip.app" dmg/
ln -s /Applications dmg/Aplicaciones
hdiutil create -volname "Master Clip" -srcfolder dmg -ov -format UDZO "salida/MasterClip-Mac-$ARCH.dmg"
rm -rf dmg
echo
echo "LISTO: instalador/salida/MasterClip-Mac-$ARCH.dmg"
open salida
read -p "Pulsa Enter para cerrar"
