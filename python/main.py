"""Weather Fund Engine V2 — entry point."""

import asyncio
import os

import httpx
from dotenv import load_dotenv

from config import SNAPSHOT_INTERVAL
from engine import load_open_positions, run_cycle


async def async_main() -> None:
    load_dotenv()
    print("🚀 Weather Fund Engine V2 Starting...")

    open_positions = load_open_positions()
    if open_positions:
        print(f"📂 Loaded {len(open_positions)} open position(s) from disk")
    forecast_cache: dict = {}

    async with httpx.AsyncClient(timeout=60.0, headers={"User-Agent": "weather-fund-engine/2.0"}) as client:
        while True:
            try:
                await run_cycle(client, open_positions, forecast_cache)
            except Exception as e:
                print(f"❌ Engine error: {e}")
            await asyncio.sleep(SNAPSHOT_INTERVAL)


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
