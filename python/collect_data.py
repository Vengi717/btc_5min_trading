"""Collect weather market snapshots from Polymarket and append to NDJSON."""

import asyncio
import json
import os
from typing import Any, List, Set

import httpx
from dotenv import load_dotenv

BASE_EVENTS_URL = "https://gamma-api.polymarket.com/public-search"
WEATHER_QUERIES = [
    "highest temperature",
    "lowest temperature",
    "temperature",
    "rain",
    "snow",
    "precipitation",
    "wind",
    "humidity",
    "storm",
    "hurricane",
]
PAGE_LIMIT = 200
SNAPSHOT_INTERVAL_SECS = 120
OUT_FILE = "weather_markets.ndjson"


def is_weather_market(question: str) -> bool:
    q = question.lower()
    return (
        "temperature" in q
        or "precipitation" in q
        or "inches" in q
        or "rain" in q
        or "snow" in q
        or "hurricane" in q
        or "wind speed" in q
        or "humidity" in q
    )


def parse_outcome_prices(v: Any) -> Any:
    if isinstance(v, list):
        nums = []
        for x in v:
            if isinstance(x, (int, float)):
                nums.append(float(x))
            elif isinstance(x, str):
                try:
                    nums.append(float(x))
                except ValueError:
                    pass
        return nums
    if isinstance(v, str):
        try:
            return parse_outcome_prices(json.loads(v))
        except json.JSONDecodeError:
            return None
    return None


async def fetch_all_events_for_query(client: httpx.AsyncClient, query: str) -> List[dict]:
    all_events = []
    offset = 0
    while True:
        resp = await client.get(
            BASE_EVENTS_URL,
            params={"q": query, "limit_per_type": PAGE_LIMIT, "page": offset},
        )
        resp.raise_for_status()
        data = resp.json()
        events = data.get("events") or []
        if not events:
            break
        all_events.extend(events)
        offset += PAGE_LIMIT
        if offset > 5000:
            break
        await asyncio.sleep(0.1)
    return all_events


def append_ndjson(path: str, obj: dict) -> None:
    with open(path, "a") as f:
        f.write(json.dumps(obj) + "\n")


async def main() -> None:
    load_dotenv()
    print("🚀 Weather Market Collector starting…")

    async with httpx.AsyncClient(
        timeout=15.0,
        headers={"User-Agent": "Mozilla/5.0 (weather-collector)"},
    ) as client:
        while True:
            start_ts_ms = int(__import__("time").time() * 1000)
            seen_market_ids: Set[str] = set()
            total_events = 0
            total_markets = 0
            written = 0

            for q in WEATHER_QUERIES:
                try:
                    events = await fetch_all_events_for_query(client, q)
                    total_events += len(events)
                    for event in events:
                        markets = event.get("markets") or []
                        for m in markets:
                            total_markets += 1
                            market_id = m.get("id") or ""
                            if not market_id or market_id in seen_market_ids:
                                continue
                            seen_market_ids.add(market_id)

                            question = (m.get("question") or "")
                            if not is_weather_market(question):
                                continue
                            m_active = m.get("active", event.get("active", False))
                            m_closed = m.get("closed", event.get("closed", False))
                            if not m_active or m_closed:
                                continue

                            outcome_prices_raw = m.get("outcomePrices")
                            parsed_prices = parse_outcome_prices(outcome_prices_raw)

                            row = {
                                "ts_ms": start_ts_ms,
                                "search_query": q,
                                "event": {
                                    "id": event.get("id"),
                                    "slug": event.get("slug"),
                                    "title": event.get("title"),
                                    "endDateIso": event.get("endDateIso"),
                                },
                                "market": {
                                    "id": market_id,
                                    "question": m.get("question"),
                                    "active": m_active,
                                    "closed": m_closed,
                                    "outcomePrices": parsed_prices,
                                    "liquidityNum": m.get("liquidityNum"),
                                    "bestBid": m.get("bestBid"),
                                    "bestAsk": m.get("bestAsk"),
                                },
                            }
                            append_ndjson(OUT_FILE, row)
                            written += 1
                except Exception as e:
                    print(f"⚠ Query fetch failed for {q!r}: {e}")

                await asyncio.sleep(0.25)

            print(f"✅ Snapshot done | events_seen={total_events} markets_seen={total_markets} rows_written={written}")
            await asyncio.sleep(SNAPSHOT_INTERVAL_SECS)


if __name__ == "__main__":
    asyncio.run(main())
