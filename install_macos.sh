#!/usr/bin/env bash
set -euo pipefail

APP_NAME="NotchType.app"
ZIP_URL="https://github.com/ShawonPaul7/NotchType/releases/latest/download/NotchType-macOS.zip"
TMP_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

echo "Downloading latest NotchType for macOS..."
curl -fL "$ZIP_URL" -o "$TMP_DIR/NotchType-macOS.zip"

echo "Extracting $APP_NAME..."
ditto -x -k "$TMP_DIR/NotchType-macOS.zip" "$TMP_DIR/extracted"

if [ ! -d "$TMP_DIR/extracted/$APP_NAME" ]; then
  echo "Error: $APP_NAME was not found in the downloaded archive." >&2
  exit 1
fi

echo "Installing to /Applications/$APP_NAME..."
if [ -w "/Applications" ]; then
  rm -rf "/Applications/$APP_NAME"
  mv "$TMP_DIR/extracted/$APP_NAME" "/Applications/$APP_NAME"
  xattr -cr "/Applications/$APP_NAME" 2>/dev/null || true
else
  sudo rm -rf "/Applications/$APP_NAME"
  sudo mv "$TMP_DIR/extracted/$APP_NAME" "/Applications/$APP_NAME"
  sudo xattr -cr "/Applications/$APP_NAME" 2>/dev/null || true
fi

echo "NotchType installed! Launching..."
open "/Applications/$APP_NAME"
