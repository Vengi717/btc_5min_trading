"""BTC 5min bot — entry point. Order logic merged in (no external order.py call)."""

import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from dotenv import load_dotenv

# When run as built exe (PyInstaller), load config/btc_data from the exe's folder so user can edit them
if getattr(sys, "frozen", False):
    _exe_dir = os.path.dirname(sys.executable)
    if _exe_dir not in sys.path:
        sys.path.insert(0, _exe_dir)
import httpx
from py_clob_client.client import ClobClient
from py_clob_client.order_builder.constants import BUY, SELL
from py_clob_client.clob_types import OrderArgs, OrderType, PartialCreateOrderOptions

from config import (
    BOT_MODE,
    SYMBOL,
    TIMEFRAME,
    BTC_SNAPSHOT_INTERVAL,
    BTC_BANKROLL,
    BTC_LIVE_TRADING,
    BTC_LIVE_POSITION_SIZE,
    SIM_BUY_PRICE_MIN,
    SIM_BUY_PRICE_MAX,
    SIM_BUY_INCREASING_FROM_BELOW,
    SIM_BUY_NOT_DECREASED_FROM_ABOVE,
    SIM_TAKE_PROFIT_DELTA,
    SIM_STOP_LOSS_DELTA,
    SIM_LOG_FILE,
)
from btc_data import fetch_btc_5min_yes_no_prices, Btc5MinPrices

# --- Inlined from order.py (no separate file call) ---
CLOB_HOST = "https://clob.polymarket.com"
CLOB_CHAIN_ID = 137
CLOB_FUNDER = "0x1248BC7B385497342b620CE4D8547229862C312B"


def _clob_build_client(private_key: str) -> ClobClient:
    client = ClobClient(CLOB_HOST, key=private_key, chain_id=CLOB_CHAIN_ID)
    api_creds = client.create_or_derive_api_creds()
    if api_creds is None:
        raise RuntimeError(
            "create_or_derive_api_creds() returned None. "
            "Check network and that the wallet is registered on Polymarket."
        )
    return ClobClient(
        CLOB_HOST,
        key=private_key,
        chain_id=CLOB_CHAIN_ID,
        creds=api_creds,
        signature_type=2,
        funder=CLOB_FUNDER,
    )


def _clob_place_limit_order(
    client: ClobClient, token_id: str, side: int, amount: float, price: float,
    tick_size: str = "0.01", neg_risk: str = "false",
):
    options = PartialCreateOrderOptions(
        tick_size=tick_size if tick_size != "auto" else None,
        neg_risk=neg_risk.lower() == "true" if neg_risk != "auto" else None,
    )
    expiration = 0  # GTC (good-til-cancel)
    signed = client.create_order(
        OrderArgs(token_id=token_id, side=side, size=amount, price=price, expiration=expiration),
        options=options,
    )
    return client.post_order(signed, orderType=OrderType.GTC)


def _place_order_sync(private_key: str, token_id: str, side: str, amount: float, price: float) -> tuple[bool, str]:
    """Place a limit order (all logic in-process). Returns (success, message)."""
    try:
        client = _clob_build_client(private_key)
        response = _clob_place_limit_order(
            client, token_id, BUY if side == "BUY" else SELL, amount, price
        )
        out = json.dumps(response) if not isinstance(response, str) else response
        ok = response.get("success", True) if isinstance(response, dict) else True
        return ok, out
    except Exception as e:
        return False, str(e)


async def _execute_buy(token_id: str, price: float, size: float) -> bool:
    """Place real BUY order (in-process CLOB). Returns True on success."""
    key = os.environ.get("PRIVATE_KEY")
    if not key:
        print("❌ PRIVATE_KEY not set — skip live BUY")
        return False
    success, msg = await asyncio.to_thread(
        _place_order_sync, key, token_id, "BUY", size, price
    )
    if success:
        print(f"📨 LIVE BUY order response: {msg}")
    else:
        print(f"❌ LIVE BUY failed: {msg}")
    return success


async def _execute_sell(token_id: str, price: float, size: float) -> bool:
    """Place real SELL order (in-process CLOB). Returns True on success."""
    key = os.environ.get("PRIVATE_KEY")
    if not key:
        print("❌ PRIVATE_KEY not set — skip live SELL")
        return False
    success, msg = await asyncio.to_thread(
        _place_order_sync, key, token_id, "SELL", size, price
    )
    if success:
        print(f"📨 LIVE SELL order response: {msg}")
    else:
        print(f"❌ LIVE SELL failed: {msg}")
    return success

# Simulated open positions: list of {"side": "YES"|"NO", "entry_price": float, "entry_time": str, "market_id": str}
_sim_positions: list[dict] = []
# Running PnL totals (updated on each SELL)
_sim_total_earn: float = 0.0
_sim_total_lose: float = 0.0
_sim_net_total: float = 0.0
# Previous prices (same market) for "increasing from below" / "decreased from above" logic
_sim_prev_market_id: str | None = None
_sim_prev_yes_price: float | None = None
_sim_prev_no_price: float | None = None


def _sim_log(message: str) -> None:
    """Append one line to the simulation log file."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"{ts} | {message}\n"
    with open(SIM_LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line)
    print(f"[SIM] {message}")


async def _run_sim(prices: Btc5MinPrices) -> None:
    """Apply simulation logic; when BTC_LIVE_TRADING is True, place real buy/sell orders."""
    if prices.yes_price is None or prices.no_price is None or prices.market_id is None:
        return
    if not prices.yes_token_id or not prices.no_token_id:
        return

    market_id = prices.market_id
    # Drop positions from a different market (new 5-min window)
    global _sim_positions, _sim_prev_market_id, _sim_prev_yes_price, _sim_prev_no_price
    if market_id != _sim_prev_market_id:
        _sim_prev_yes_price = None
        _sim_prev_no_price = None
        _sim_prev_market_id = market_id
    _sim_positions = [p for p in _sim_positions if p.get("market_id") == market_id]

    # Check exit for each open position
    global _sim_total_earn, _sim_total_lose, _sim_net_total
    for pos in list(_sim_positions):
        side = pos["side"]
        entry = pos["entry_price"]
        current = prices.yes_price if side == "YES" else prices.no_price
        pnl = current - entry
        token_id = pos.get("token_id")
        size = pos.get("size", BTC_LIVE_POSITION_SIZE)

        if current >= entry + SIM_TAKE_PROFIT_DELTA:
            _sim_net_total += pnl
            _sim_total_earn += pnl
            total_str = f"+{_sim_net_total:.3f}" if _sim_net_total >= 0 else f"{_sim_net_total:.3f}"
            if BTC_LIVE_TRADING and token_id:
                await _execute_sell(token_id, current, size)
            _sim_log(
                f"SELL | {side} | reason=take_profit | entry={entry:.3f} | exit={current:.3f} | pnl=+{pnl:.3f} | total={total_str} | total_earn={_sim_total_earn:.3f} | total_lose={_sim_total_lose:.3f}"
            )
            _sim_positions.remove(pos)
        elif current <= entry - SIM_STOP_LOSS_DELTA:
            _sim_net_total += pnl
            _sim_total_lose += abs(pnl)
            total_str = f"+{_sim_net_total:.3f}" if _sim_net_total >= 0 else f"{_sim_net_total:.3f}"
            if BTC_LIVE_TRADING and token_id:
                await _execute_sell(token_id, current, size)
            _sim_log(
                f"SELL | {side} | reason=stop_loss | entry={entry:.3f} | exit={current:.3f} | pnl={pnl:.3f} | total={total_str} | total_earn={_sim_total_earn:.3f} | total_lose={_sim_total_lose:.3f}"
            )
            _sim_positions.remove(pos)

    # --- Buy: this logic applies when we buy (sim and future live). No buy without passing it. ---
    # Only buy when: price in zone (0.5-0.6) AND increasing from below 0.4 (e.g. prev 0.3, 0.34) AND NOT decreased from 0.56+
    def _ok_to_buy(current: float, prev: float | None) -> bool:
        if prev is None:
            return False
        if prev >= SIM_BUY_NOT_DECREASED_FROM_ABOVE:
            return False  # decreased from 0.56 or 0.76 → do not buy
        if prev >= SIM_BUY_INCREASING_FROM_BELOW:
            return False  # only buy when increasing from *below* 0.4
        return True

    open_sides = {p["side"] for p in _sim_positions}
    # YES: buy only when in zone AND logic passes
    yes_in_zone = SIM_BUY_PRICE_MIN < prices.yes_price < SIM_BUY_PRICE_MAX
    yes_ok = _ok_to_buy(prices.yes_price, _sim_prev_yes_price)
    if "YES" not in open_sides and yes_in_zone and yes_ok:
        pos = {
            "side": "YES",
            "entry_price": prices.yes_price,
            "entry_time": datetime.now(timezone.utc).isoformat(),
            "market_id": market_id,
            "token_id": prices.yes_token_id,
            "size": BTC_LIVE_POSITION_SIZE,
        }
        _sim_positions.append(pos)
        _sim_log(f"BUY | YES | price={prices.yes_price:.3f} | prev={_sim_prev_yes_price:.3f} | market={market_id[:12]}...")
        if BTC_LIVE_TRADING:
            await _execute_buy(prices.yes_token_id, prices.yes_price, BTC_LIVE_POSITION_SIZE)
    # NO: buy only when in zone AND logic passes
    no_in_zone = SIM_BUY_PRICE_MIN < prices.no_price < SIM_BUY_PRICE_MAX
    no_ok = _ok_to_buy(prices.no_price, _sim_prev_no_price)
    if "NO" not in open_sides and no_in_zone and no_ok:
        pos = {
            "side": "NO",
            "entry_price": prices.no_price,
            "entry_time": datetime.now(timezone.utc).isoformat(),
            "market_id": market_id,
            "token_id": prices.no_token_id,
            "size": BTC_LIVE_POSITION_SIZE,
        }
        _sim_positions.append(pos)
        _sim_log(f"BUY | NO | price={prices.no_price:.3f} | prev={_sim_prev_no_price:.3f} | market={market_id[:12]}...")
        if BTC_LIVE_TRADING:
            await _execute_buy(prices.no_token_id, prices.no_price, BTC_LIVE_POSITION_SIZE)

    # Update previous prices for next cycle
    _sim_prev_yes_price = prices.yes_price
    _sim_prev_no_price = prices.no_price


async def run_cycle_btc_5min(client: httpx.AsyncClient) -> None:
    """One cycle: fetch prices, run simulation (buy/sell rules + log), print status."""
    prices = await fetch_btc_5min_yes_no_prices(client)

    btc_str = f"${prices.current_btc_price:,.2f}" if prices.current_btc_price else "N/A"
    # print(f"BTC spot: {btc_str}")

    if prices.yes_price is not None and prices.no_price is not None:
        print(f"Yes token: {prices.yes_price:.3f}  |  No token: {prices.no_price:.3f}")
        if prices.market_question:
            q = prices.market_question[:80] + ("..." if len(prices.market_question) > 80 else "")
            print(f"Market: {q}")
        await _run_sim(prices)
    else:
        print("Yes/No token prices: not found (no 5min BTC market in search or market inactive)")


async def async_main() -> None:
    load_dotenv()
    print(f"BTC 5min bot starting (mode={BOT_MODE}, symbol={SYMBOL}, tf={TIMEFRAME})")
    if BTC_LIVE_TRADING:
        print(f"⚠️ LIVE TRADING ON — real BUY/SELL via order.py (position_size={BTC_LIVE_POSITION_SIZE})")
    else:
        print("Simulation only (BTC_LIVE_TRADING=False)")

    async with httpx.AsyncClient(timeout=15.0) as client:
        while True:
            try:
                await run_cycle_btc_5min(client)
            except Exception as e:
                print(f"Cycle error: {e}")
            await asyncio.sleep(BTC_SNAPSHOT_INTERVAL)


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
