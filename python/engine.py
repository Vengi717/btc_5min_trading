"""Core engine: run_cycle, execute_portfolio, trade execution."""

import asyncio
import json
import math
import os
import subprocess
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Set

import httpx

from config import (
    BASE_URL,
    BANKROLL,
    LIVE_TRADING,
    MAX_ALLOWED_DISTANCE,
    MAX_CITY_EXPOSURE,
    MAX_SPREAD,
    MAX_TOTAL_EXPOSURE,
    MAX_TRADES_PER_CYCLE,
    MAX_SIBLING_PROB,
    MIN_LIQUIDITY,
    OPEN_POSITIONS_FILE,
    WEATHER_QUERIES,
)
from models import Position, TradeSignal
from utils import (
    adaptive_sigma,
    bucket_center,
    city_coordinates,
    days_until_event,
    distance_to_bucket,
    extract_city_from_slug,
    extract_temperature_range,
    fetch_forecast_temperature,
    forecast_probability,
)


# Path to order.py (run from project root or python/)
ORDER_SCRIPT = Path(__file__).resolve().parent.parent / "src" / "py" / "order.py"
if not ORDER_SCRIPT.exists():
    ORDER_SCRIPT = Path(__file__).resolve().parent / ".." / "src" / "py" / "order.py"


def _run_order_script(
    private_key: str,
    token_id: str,
    side: str,
    amount: float,
    price: float,
) -> tuple[bool, str, str]:
    """Run order.py via subprocess. Returns (success, stdout, stderr)."""
    cmd = [
        sys.executable,
        str(ORDER_SCRIPT),
        private_key,
        token_id,
        side,
        str(amount),
        str(price),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        return result.returncode == 0, result.stdout, result.stderr
    except Exception as e:
        return False, "", str(e)


async def execute_trade(signal: TradeSignal) -> None:
    """Place a BUY order for the given signal."""
    key = os.environ.get("PRIVATE_KEY")
    if not key:
        print("❌ PRIVATE_KEY not set")
        return
    success, stdout, stderr = await asyncio.to_thread(
        _run_order_script,
        key,
        signal.token_id,
        "BUY",
        signal.position_size,
        signal.market_prob,
    )
    if success:
        print(f"📨 BUY order response: {stdout}")
    else:
        print(f"❌ BUY order failed (stdout): {stdout}")
        print(f"❌ BUY order failed (stderr): {stderr}")


async def execute_exit_trade(token_id: str, best_bid: float, position_size: float) -> None:
    """Place a SELL order."""
    key = os.environ.get("PRIVATE_KEY")
    if not key:
        print("❌ PRIVATE_KEY not set")
        return
    success, stdout, stderr = await asyncio.to_thread(
        _run_order_script,
        key,
        token_id,
        "SELL",
        position_size,
        best_bid,
    )
    if success:
        print(f"📨 SELL order response: {stdout}")
    else:
        print(f"❌ SELL order failed (stdout): {stdout}")
        print(f"❌ SELL order failed (stderr): {stderr}")


def load_open_positions(path: str = OPEN_POSITIONS_FILE) -> List[Position]:
    """Load open positions from JSON file. Returns [] if file missing or invalid."""
    if not os.path.exists(path):
        return []
    try:
        with open(path) as f:
            data = json.load(f)
        return [Position(**d) for d in data]
    except (json.JSONDecodeError, TypeError, KeyError):
        return []


def save_open_positions(positions: List[Position], path: str = OPEN_POSITIONS_FILE) -> None:
    """Persist open positions to JSON file."""
    with open(path, "w") as f:
        json.dump([asdict(p) for p in positions], f, indent=2)


def log_trade(ts: int, signal: TradeSignal) -> None:
    row = {
        "ts": ts,
        "market_id": signal.market_id,
        "token_id": signal.token_id,
        "question": signal.event,
        "city": signal.city,
        "bucket_temp": signal.bucket_temp,
        "forecast_temp": signal.forecast_temp,
        "forecast_prob": signal.forecast_prob,
        "market_prob": signal.market_prob,
        "edge": signal.edge,
        "position_size": signal.position_size,
    }
    with open("trade_journal.ndjson", "a") as f:
        f.write(json.dumps(row) + "\n")

def hours_until_end(end_date: str):
    if not end_date:
        return None

    # Fix Zulu time format (Z → +00:00)
    if end_date.endswith("Z"):
        end_date = end_date.replace("Z", "+00:00")

    try:
        end = datetime.fromisoformat(end_date)
    except ValueError:
        print(f"⚠️ Invalid date format: {end_date}")
        return None

    now = datetime.now(timezone.utc)
    return (end - now).total_seconds() / 3600

async def run_cycle(
    client: httpx.AsyncClient,
    open_positions: List[Position],
    forecast_cache: Dict[str, float],
) -> None:
    ts = int(datetime.utcnow().timestamp() * 1000)
    signals: List[TradeSignal] = []
    seen_markets: Set[str] = set()
    current_prices: Dict[str, float] = {}
    open_tokens: Set[str] = {p.token_id for p in open_positions}

    for q in WEATHER_QUERIES:
        try:
            resp = await client.get(
                BASE_URL,
                params={"q": q, "limit_per_type": "200", "page": "0"},
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            print(f"❌ Request error: {e}")
            continue

        events = data.get("events") or []

        for event in events:

            markets = event.get("markets") or []
            for m in markets:
                market_id = m.get("id") or ""
                if not market_id or market_id in seen_markets:
                    continue
                seen_markets.add(market_id)
                
                slug = m.get("slug") or ""
                city = extract_city_from_slug(slug)
                if not city:
                    continue
                coords = city_coordinates(city)
                if not coords:
                    continue
                lat, lon = coords

                if not m.get("active", False) or m.get("closed", True):
                    continue

                question = (m.get("question") or "").lower()
                
                group_item_title = m.get("groupItemTitle") or ""
                if not group_item_title:
                    continue

                bucket_range = extract_temperature_range(group_item_title)
                if bucket_range is None:
                    continue  # not a temperature bucket (e.g. precipitation inches)
                bucket_low, bucket_high = bucket_range

                # Use this market's resolution date (can differ from event endDate)
                market_end = m.get("endDate") or m.get("endDateIso") or ""
                days_ahead = days_until_event(market_end)
                if days_ahead is None or days_ahead < 0:
                    days_ahead = 0
                day_index = min(days_ahead, 6)  # Open-Meteo daily typically returns 7 days

                # Fetch once per (city, day_index): reuse cache to avoid duplicate API calls
                cache_key = f"{city}|{day_index}"
                if cache_key in forecast_cache:
                    forecast_temp = forecast_cache[cache_key]
                else:
                    forecast_temp = await fetch_forecast_temperature(client, lat, lon, day_index=day_index)
                    if forecast_temp is None:
                        print(f"⚠️ Could not fetch forecast for city: {city}")
                        continue
                    prev = forecast_cache.get(cache_key)
                    forecast_cache[cache_key] = forecast_temp
                    # print(f"Forecast temp from API {market_end} ___  (day +{day_index}): {forecast_temp} | {city}")
                    if prev is not None and abs(forecast_temp - prev) >= 1.0:
                        print(f"🔄 Forecast Revision | {city} (day +{day_index}) | shift={forecast_temp - prev:.2f}°C")
                
                best_ask = float(m.get("bestAsk") or 1.0)
                best_bid = float(m.get("bestBid") or best_ask)
                liquidity = float(m.get("liquidityNum") or 0)
                if liquidity < MIN_LIQUIDITY or (best_ask - best_bid) > MAX_SPREAD:
                    continue

                # Skip if any sibling bucket in the same event is heavily favored (e.g. 47-48 at 99% -> don't buy 46-47).
                max_sibling_ask = 0.0
                for other in markets:
                    if other.get("id") == market_id:
                        continue
                    other_ask = float(other.get("bestAsk") or 0)
                    if other_ask > max_sibling_ask:
                        max_sibling_ask = other_ask
                if max_sibling_ask >= MAX_SIBLING_PROB:
                    continue

                clob_ids_str = m.get("clobTokenIds")
                if not clob_ids_str:
                    continue
                try:
                    clob_token_ids = json.loads(clob_ids_str) if isinstance(clob_ids_str, str) else clob_ids_str
                except (json.JSONDecodeError, TypeError):
                    continue

                end_date = m.get("endDate") or m.get("endDateIso") or ""
                hours_left = hours_until_end(end_date)

                if hours_left < 6:
                    continue  # too late, no edge

                days_out = days_until_event(end_date) or 1
                sigma = adaptive_sigma(days_out)

                # Polymarket clobTokenIds order: [YES token, NO token]. We only buy YES (index 0).
                # Our edge/Kelly are for the YES side: we bet outcome happens with prob forecast_prob.
                yes_token_id = clob_token_ids[0] if clob_token_ids else None
                
                if not yes_token_id or yes_token_id in open_tokens:    
                    if yes_token_id:        
                        current_prices[yes_token_id] = best_bid    
                    continue
                current_prices[yes_token_id] = best_bid

                # All calculations are for buying the YES token (outcome happens).
                forecast_prob = forecast_probability(bucket_low, bucket_high, forecast_temp, sigma)
                market_prob = best_ask  # price of YES token
                edge = forecast_prob - market_prob  # we buy YES when our P(outcome) > market price
                if edge <= 0.05:
                    continue

                distance = distance_to_bucket(forecast_temp, bucket_low, bucket_high)
                if distance > MAX_ALLOWED_DISTANCE:
                    continue

                distance_penalty = math.exp(-0.5 * (distance / sigma) ** 2)
                adjusted_edge = edge * distance_penalty
                if adjusted_edge <= 0.05:
                    continue

                # Kelly for binary YES: payoff 1 if right, cost market_prob. b = (1/market_prob) - 1.
                b = (1.0 / market_prob) - 1.0
                p, q = forecast_prob, 1.0 - forecast_prob
                kelly = (p * b - q) / b
                if not (0 < kelly < float("inf")):
                    continue
                kelly *= 0.25

                if market_prob <= 0:
                    continue

                fraction = min(kelly, 0.05)
                dollar_size = BANKROLL * fraction

                # Polymarket rule: minimum $1 per transaction
                if dollar_size < 1.0:
                    dollar_size = 1.0

                position_size = math.ceil(dollar_size / market_prob)

                bucket_temp_display = bucket_center(bucket_low, bucket_high)
                signals.append(
                    TradeSignal(
                        market_id=market_id,
                        token_id=yes_token_id,
                        event=question,
                        city=city,
                        bucket_temp=bucket_temp_display,
                        forecast_temp=forecast_temp,
                        forecast_prob=forecast_prob,
                        market_prob=market_prob,
                        edge=edge,
                        kelly_fraction=kelly,
                        position_size=position_size,
                    )
                )

    await execute_portfolio(client, signals, ts, open_positions, current_prices)


async def execute_portfolio(
    client: httpx.AsyncClient,
    signals: List[TradeSignal],
    ts: int,
    open_positions: List[Position],
    current_prices: Dict[str, float],
) -> None:
    signals = sorted(signals, key=lambda s: s.edge, reverse=True)

    total_exposure = 0.0
    token_exposure: Dict[str, float] = {}
    city_exposure: Dict[str, float] = {}
    approved: List[TradeSignal] = []

    for signal in signals:
        if signal.edge < 0.05 or signal.market_prob < 0.005:
            continue
        
        # Convert shares -> dollar exposure
        notional = signal.position_size * signal.market_prob

        city_used = city_exposure.get(signal.city, 0.0)
        token_used = token_exposure.get(signal.token_id, 0.0)

        if (
            total_exposure + notional <= BANKROLL * MAX_TOTAL_EXPOSURE
            and city_used + notional <= BANKROLL * MAX_CITY_EXPOSURE
            and token_used + notional <= BANKROLL * 0.05
        ):
            token_exposure[signal.token_id] = token_used + notional
            total_exposure += notional
            city_exposure[signal.city] = city_used + notional

            approved.append(signal)

            if len(approved) >= MAX_TRADES_PER_CYCLE:
                break

    print("✅ Pre-flight approved trades:")
    for t in approved:
        print(f"  {t.city} | {t.bucket_temp}°C | edge={t.edge:.3f} | size={t.position_size:.2f}")

    # Execute entries
    for signal in approved:
        print(f"📈 ENTRY | {signal.city} | {signal.bucket_temp}°C | size={signal.position_size:.2f}")
        if LIVE_TRADING:
            await execute_trade(signal)
        log_trade(ts, signal)
        open_positions.append(
            Position(
                market_id=signal.market_id,
                token_id=signal.token_id,
                event=signal.event,
                city=signal.city,
                bucket_temp=signal.bucket_temp,
                entry_price=signal.market_prob,
                entry_edge=signal.edge,
                forecast_temp=signal.forecast_temp,
                size=signal.position_size,
                timestamp=ts,
            )
        )
    if approved:
        save_open_positions(open_positions)

    # Exit logic: which positions to close
    to_close: List[str] = []
    for pos in open_positions:
        # We don't have "current_signal" per token in this simplified flow;
        # use entry_edge/entry_price as proxy (no live refresh of edge here).
        if pos.entry_edge < 0.05:
            to_close.append(pos.token_id)
            print(f"📉 EDGE DECAY EXIT | {pos.token_id}")
            continue
        # Profit target
        best_bid = current_prices.get(pos.token_id, 0.0)
        if best_bid >= pos.entry_price * 1.8:
            to_close.append(pos.token_id)
            print(f"💰 PROFIT EXIT | {pos.token_id}")

    for pos in list(open_positions):
        if pos.token_id not in to_close:
            continue
        best_bid = current_prices.get(pos.token_id, 0.0)
        print(f"📤 Closing position: {pos.token_id} | size={pos.size:.2f} | bid={best_bid:.3f}")
        if LIVE_TRADING:
            await execute_exit_trade(pos.token_id, best_bid, pos.size)
        open_positions.remove(pos)
    if to_close:
        save_open_positions(open_positions)

    print(f"💼 Total exposure after entries: {total_exposure:.2f} / {BANKROLL * MAX_TOTAL_EXPOSURE:.2f}")
