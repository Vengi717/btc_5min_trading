"""Backtest: evaluate historical trades using Open-Meteo archive API."""

import json
import re
from pathlib import Path
from typing import Optional, Tuple

import httpx

from utils import city_coordinates

ARCHIVE_URL = (
    "https://archive-api.open-meteo.com/v1/archive"
    "?latitude={lat}&longitude={lon}&start_date={date}&end_date={date}"
    "&daily=temperature_2m_max&timezone=UTC"
)


def run_backtest(path: str) -> None:
    print("📊 Running REAL Historical Backtest...")
    filepath = Path(path)
    if not filepath.exists():
        print(f"File not found: {path}")
        return

    total_pnl = 0.0
    wins = 0
    losses = 0

    with open(filepath) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue

            city = row.get("city") or ""
            bucket_temp = float(row.get("bucket_temp", 0))  # center of bucket in °C
            entry_price = float(row.get("market_prob", 0))
            size = float(row.get("position_size", 0))
            ts_ms = row.get("ts", 0)

            from datetime import datetime
            dt = datetime.utcfromtimestamp(ts_ms / 1000.0)
            date_str = dt.strftime("%Y-%m-%d")

            coords = city_coordinates(city)
            if not coords:
                continue
            lat, lon = coords

            url = ARCHIVE_URL.format(lat=lat, lon=lon, date=date_str)

            with httpx.Client() as client:
                try:
                    resp = client.get(url)
                    resp.raise_for_status()
                    data = resp.json()
                except Exception:
                    continue

            daily = data.get("daily") or {}
            temps = daily.get("temperature_2m_max") or [0.0]
            actual_temp = float(temps[0]) if temps else 0.0

            # bucket_temp is center of bucket in °C; use ±1°C window
            lower = bucket_temp - 1.0
            upper = bucket_temp + 1.0
            payout = 1.0 if lower <= actual_temp < upper else 0.0

            print(f"City: {city} | Date: {date_str} | Actual Temp: {actual_temp}")

            pnl = (payout - entry_price) * size
            total_pnl += pnl
            if pnl > 0:
                wins += 1
            else:
                losses += 1

    n = wins + losses
    print("===============================")
    print("REAL Backtest Results")
    print(f"Total PnL: {total_pnl:.2f}")
    print(f"Wins: {wins}")
    print(f"Losses: {losses}")
    if n:
        print(f"Win Rate: {100.0 * wins / n:.2f}%")
    print("===============================")


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "trade_journal.ndjson"
    run_backtest(path)
