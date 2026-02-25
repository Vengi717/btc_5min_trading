# Weather Fund Engine (Python)

Python port of the Rust Weather Fund Engine: scans Polymarket weather markets, fetches Open-Meteo forecasts, computes edge, and (optionally) places orders via the existing `order.py` CLOB client.

## Setup

From the project root:

```bash
cd python
pip install -r requirements.txt
```

Copy `.env` from the project root (or create one) with `PRIVATE_KEY` and any other keys you use for `order.py`.

## Run

From the `python` directory (so that `config`, `models`, `utils` are on the path):

```bash
cd python
python main.py
```

To run the collector (writes `weather_markets.ndjson`):

```bash
python collect_data.py
```

To run a backtest on a trade journal:

```bash
python backtest.py ../trade_journal.ndjson
```

## Layout

- **config.py** — Constants (BANKROLL, exposure caps, URLs, etc.).
- **models.py** — `TradeSignal`, `Position`, `MarketState` dataclasses.
- **utils.py** — City coordinates, temperature parsing, forecast probability, Open-Meteo fetch.
- **engine.py** — `run_cycle()`, `execute_portfolio()`, trade execution (calls `../src/py/order.py` via subprocess).
- **main.py** — Async loop: every `SNAPSHOT_INTERVAL` runs one cycle.
- **backtest.py** — Reads NDJSON trade log, fetches archive temps, computes PnL.
- **collect_data.py** — Polls Polymarket, appends market snapshots to `weather_markets.ndjson`.

Trading is disabled by default (`LIVE_TRADING = False` in `config.py`). Set it to `True` to place real orders (uses `src/py/order.py` and `PRIVATE_KEY` from `.env`).
