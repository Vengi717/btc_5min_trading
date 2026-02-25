"""Fetch current BTC price and 5min BTC market yes/no token prices."""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

import httpx

from config import (
    BASE_URL as GAMMA_BASE_URL,
    BTC_SPOT_PRICE_URL,
    BTC_5MIN_MARKET_QUERY_PREFIX,
    BTC_5MIN_MARKET_SLUG,
    CLOB_BASE_URL,
)

ET = ZoneInfo("America/New_York")


def get_btc_5min_market_query_et() -> str:
    """
    Build Polymarket search query for the current 5-min window in Eastern Time.
    Format: "Bitcoin Up or Down - February 23, 11:50AM-11:55AM"
    """
    now_et = datetime.now(ET)
    # Floor to 5-minute boundary
    minute = (now_et.minute // 5) * 5
    start = now_et.replace(minute=minute, second=0, microsecond=0)
    # End = start + 5 min
    end = start + timedelta(minutes=5)
    month = start.strftime("%B")
    day = start.day
    start_h = start.hour % 12 or 12
    start_ampm = "AM" if start.hour < 12 else "PM"
    end_h = end.hour % 12 or 12
    end_ampm = "AM" if end.hour < 12 else "PM"
    start_str = f"{start_h}:{start.minute:02d}{start_ampm}"
    end_str = f"{end_h}:{end.minute:02d}{end_ampm}"
    return f"{BTC_5MIN_MARKET_QUERY_PREFIX} - {month} {day}, {start_str}-{end_str}"


@dataclass
class Btc5MinPrices:
    """Current BTC spot price and yes/no token data for 5min BTC market."""

    current_btc_price: Optional[float]
    yes_token_id: Optional[str]
    no_token_id: Optional[str]
    yes_price: Optional[float]
    no_price: Optional[float]
    market_question: Optional[str]
    market_id: Optional[str]


def _parse_outcome_prices(raw) -> Optional[list[float]]:
    """Parse outcomePrices from gamma (string or list) -> [yes_price, no_price]."""
    if raw is None:
        return None
    if isinstance(raw, list):
        out = []
        for x in raw:
            try:
                out.append(float(x))
            except (TypeError, ValueError):
                pass
        return out if len(out) >= 2 else None
    if isinstance(raw, str):
        try:
            arr = json.loads(raw)
            return _parse_outcome_prices(arr)
        except json.JSONDecodeError:
            return None
    return None


def _normalize_price(p: float) -> float:
    """Polymarket uses 0-1. If API returns 0-100 (e.g. 62 for 62%), convert to 0-1."""
    if p > 1.0:
        return p / 100.0
    return p


def _parse_clob_token_ids(raw) -> Optional[list[str]]:
    """Parse clobTokenIds from gamma -> [yes_token_id, no_token_id]."""
    if raw is None:
        return None
    if isinstance(raw, list):
        ids = [str(x).strip() for x in raw if x]
        return ids if len(ids) >= 2 else None
    if isinstance(raw, str):
        try:
            arr = json.loads(raw)
            return _parse_clob_token_ids(arr)
        except json.JSONDecodeError:
            return None
    return None


async def fetch_btc_spot_price(client: httpx.AsyncClient) -> Optional[float]:
    """Fetch current BTC/USDT price from Binance (no auth). Returns None on error."""
    try:
        r = await client.get(BTC_SPOT_PRICE_URL)
        r.raise_for_status()
        data = r.json()
        return float(data.get("price", 0))
    except Exception:
        return None


async def fetch_btc_5min_yes_no_prices(
    client: httpx.AsyncClient,
) -> Btc5MinPrices:
    """
    Fetch current BTC price and yes/no token IDs and prices for the 5min BTC market.
    Uses Polymarket gamma search; optionally CLOB for best bid/ask.
    """
    current_btc = await fetch_btc_spot_price(client)

    yes_token_id = None
    no_token_id = None
    yes_price = None
    no_price = None
    market_question = None
    market_id = None

    # Find 5min BTC market via gamma search (query = current ET 5-min window)
    query = get_btc_5min_market_query_et()

    # print(f"Searching for 5min BTC market in Polymarket: {query}")

    try:
        params = {"q": query, "limit_per_type": "50", "page": "0"}
        if BTC_5MIN_MARKET_SLUG:
            params["slug"] = BTC_5MIN_MARKET_SLUG
        r = await client.get(GAMMA_BASE_URL, params=params)
        r.raise_for_status()
        data = r.json()
        events = data.get("events") or []

        for event in events:
            for m in event.get("markets") or []:
                if not m.get("active", True) or m.get("closed", False):
                    continue
                # Match market by exact question (Polymarket uses same format as our query)
                m_question = (m.get("question") or "").strip()
                if m_question != query and query not in m_question:
                    continue

                outcome_prices = _parse_outcome_prices(m.get("outcomePrices"))
                
                clob_ids = _parse_clob_token_ids(m.get("clobTokenIds"))

                if not outcome_prices or not clob_ids:
                    continue

                # Polymarket: clobTokenIds = [YES, NO], outcomePrices = [yes, no]
                # Gamma may return 0-100 (e.g. 62, 38); normalize to 0-1 to match UI (62% → 0.62)
                yes_token_id = clob_ids[0]
                no_token_id = clob_ids[1]
                yes_price = _normalize_price(float(outcome_prices[0]))
                no_price = _normalize_price(float(outcome_prices[1]))
                market_question = m.get("question") or ""
                market_id = m.get("id") or ""
                break

            if yes_token_id is not None:
                break

        # Override with CLOB prices (POST with request body)
        if yes_token_id and no_token_id:
            try:
                body = [
                    {"token_id": yes_token_id, "side": "BUY"},
                    {"token_id": no_token_id, "side": "BUY"},
                ]
                r2 = await client.post(
                    f"{CLOB_BASE_URL}/prices",
                    json=body,
                )
                if r2.is_success:
                    data2 = r2.json()
                    if yes_token_id in data2 and "BUY" in data2[yes_token_id]:
                        yes_price = _normalize_price(float(data2[yes_token_id]["BUY"]))
                    if no_token_id in data2 and "BUY" in data2[no_token_id]:
                        no_price = _normalize_price(float(data2[no_token_id]["BUY"]))
            except Exception:
                pass
    except Exception:
        pass

    return Btc5MinPrices(
        current_btc_price=current_btc,
        yes_token_id=yes_token_id,
        no_token_id=no_token_id,
        yes_price=yes_price,
        no_price=no_price,
        market_question=market_question,
        market_id=market_id,
    )
