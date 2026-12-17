#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ -x ".venv/bin/python" ]; then
    PY=".venv/bin/python"
else
    PY="python3"
fi

echo "Generating macOS app icon..."
rm -rf NotchType.iconset NotchType.icns
mkdir -p NotchType.iconset
sips -s format png -z 16 16     NotchType.png --out NotchType.iconset/icon_16x16.png >/dev/null
sips -s format png -z 32 32     NotchType.png --out NotchType.iconset/icon_16x16@2x.png >/dev/null
sips -s format png -z 32 32     NotchType.png --out NotchType.iconset/icon_32x32.png >/dev/null
sips -s format png -z 64 64     NotchType.png --out NotchType.iconset/icon_32x32@2x.png >/dev/null
sips -s format png -z 128 128   NotchType.png --out NotchType.iconset/icon_128x128.png >/dev/null
sips -s format png -z 256 256   NotchType.png --out NotchType.iconset/icon_128x128@2x.png >/dev/null
sips -s format png -z 256 256   NotchType.png --out NotchType.iconset/icon_256x256.png >/dev/null
sips -s format png -z 512 512   NotchType.png --out NotchType.iconset/icon_256x256@2x.png >/dev/null
sips -s format png -z 512 512   NotchType.png --out NotchType.iconset/icon_512x512.png >/dev/null
sips -s format png -z 1024 1024 NotchType.png --out NotchType.iconset/icon_512x512@2x.png >/dev/null
iconutil -c icns NotchType.iconset -o NotchType.icns
rm -rf NotchType.iconset

echo "Building NotchType for macOS..."
"$PY" -m PyInstaller --noconfirm --clean --windowed --onedir --name NotchType --icon NotchType.icns --add-data "NotchType.png:." --osx-bundle-identifier com.shawonpaul.notchtype --hidden-import=pynput.keyboard._darwin --hidden-import=pynput.mouse._darwin main.py

echo "Signing macOS app bundle (ad-hoc)..."
codesign --force --deep --sign - dist/NotchType.app

echo ""
echo "Build complete: dist/NotchType.app"
