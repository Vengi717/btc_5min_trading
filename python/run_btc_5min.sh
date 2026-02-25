#!/usr/bin/env bash
# Run BTC 5min bot from this directory on Linux/macOS. Use: ./run_btc_5min.sh

cd "$(dirname "$0")"
if ! command -v python3 &>/dev/null; then
  python main_btc_5min.py
else
  python3 main_btc_5min.py
fi
