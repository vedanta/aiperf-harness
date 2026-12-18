#!/usr/bin/env bash
# Render images/architecture.svg to a 2x PNG with headless Chrome.
# Usage: images/src/render.sh [path/to/chrome]
set -euo pipefail
cd "$(dirname "$0")/.."
python3 src/architecture.py
CHROME="${1:-$(ls -d "$HOME"/.cache/puppeteer/chrome/*/chrome-*/"Google Chrome for Testing.app"/Contents/MacOS/"Google Chrome for Testing" 2>/dev/null | tail -1)}"
[ -x "$CHROME" ] || { echo "Chrome not found; pass its path as the first argument." >&2; exit 1; }
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 \
  --default-background-color=00000000 --window-size=1200,760 \
  --screenshot="$PWD/architecture.png" "file://$PWD/architecture.svg" >/dev/null 2>&1
echo "wrote images/architecture.png ($(sips -g pixelWidth -g pixelHeight architecture.png | awk '/pixel/{printf "%s ", $2}'))"
