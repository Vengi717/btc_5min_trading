#!/usr/bin/env bash
# Build standalone app for another PC (no Python needed there).
# Run this on your dev machine, then copy the dist folder to the other computer.

set -e
cd "$(dirname "$0")"

echo "Installing PyInstaller if needed..."
pip install pyinstaller

echo "Building..."
pyinstaller --noconfirm btc5min.spec

if [ ! -f "dist/btc5min/btc5min" ] && [ ! -f "dist/btc5min/btc5min.exe" ]; then
  echo "Build failed."
  exit 1
fi

# Copy .env example and run instructions (do not copy .env - it has secrets)
[ -f .env.example ] && cp .env.example dist/btc5min/.env.example
[ -f HOW_TO_RUN.txt ] && cp HOW_TO_RUN.txt dist/btc5min/

echo ""
echo "Done. Copy the folder  dist/btc5min  to the other computer."
echo "On that PC: create .env with PRIVATE_KEY=... if using live trading, then run btc5min (or btc5min.exe)."
