#!/bin/sh
# Build the TV Guard webOS .ipk.
#
# Needs the webOS CLI (ares-package):
#   npm install -g @webos-tools/cli
# Icons: webOS requires PNG icons (80x80 icon.png, 130x130
# largeIcon.png) — SVG is not accepted in appinfo.json. They are
# generated here from ../tv_guard/icon.png (or ./icon.svg via
# rsvg-convert) so no binary files need to live in git.
set -eu
cd "$(dirname "$0")"
OUT="${1:-dist}"
mkdir -p "$OUT" .build
cp appinfo.json index.html .build/

if [ -f icon.png ] && [ -f largeIcon.png ]; then
  cp icon.png largeIcon.png .build/
elif [ -f ../tv_guard/icon.png ] && command -v python3 >/dev/null; then
  python3 - <<'PY'
from PIL import Image
src = Image.open("../tv_guard/icon.png").convert("RGBA")
src.resize((80, 80)).save(".build/icon.png")
src.resize((130, 130)).save(".build/largeIcon.png")
PY
elif command -v rsvg-convert >/dev/null; then
  rsvg-convert -w 80 -h 80 icon.svg -o .build/icon.png
  rsvg-convert -w 130 -h 130 icon.svg -o .build/largeIcon.png
else
  echo "Need icon.png+largeIcon.png, or ../tv_guard/icon.png + python3/Pillow," >&2
  echo "or rsvg-convert to render icon.svg." >&2
  exit 1
fi

if command -v ares-package >/dev/null; then
  ares-package .build -o "$OUT"
else
  echo "ares-package not found. Install: npm install -g @webos-tools/cli" >&2
  exit 1
fi
ls -l "$OUT"/*.ipk
