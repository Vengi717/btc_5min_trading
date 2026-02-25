"""Configuration constants for the Weather Fund Engine and BTC 5min bot."""

# --- BTC 5min bot ---
BOT_MODE = "btc_5min"  # "btc_5min" | "weather"
SYMBOL = "BTC"
TIMEFRAME = "5min"
BTC_SNAPSHOT_INTERVAL = 5  # seconds between cycles (once per 5 sec)
BTC_BANKROLL = 10.0
BTC_LIVE_TRADING = False
# Number of shares per live order (used when BTC_LIVE_TRADING is True)
BTC_LIVE_POSITION_SIZE = 5.0
# Current BTC spot price (no auth)
BTC_SPOT_PRICE_URL = "https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT"
# Polymarket: 5min market query is built from ET time → "Bitcoin Up or Down - February 23, 11:50AM-11:55AM"
BTC_5MIN_MARKET_QUERY_PREFIX = "Bitcoin Up or Down"
# Optional: specific market slug to use instead of search
BTC_5MIN_MARKET_SLUG = None
# CLOB API for order-book yes/no prices (optional; gamma outcomePrices used if not set)
CLOB_BASE_URL = "https://clob.polymarket.com"

# --- Simulation (paper trading) ---
# Buy YES or NO when price is in (BUY_PRICE_MIN, BUY_PRICE_MAX)
SIM_BUY_PRICE_MIN = 0.5
SIM_BUY_PRICE_MAX = 0.6
# Buy only when price is *increasing from below* this (e.g. was 0.3 or 0.34, now in zone → buy)
SIM_BUY_INCREASING_FROM_BELOW = 0.5
# Do NOT buy when price *decreased from* this or above (e.g. was 0.56 or 0.76, now in zone → no buy)
SIM_BUY_NOT_DECREASED_FROM_ABOVE = 0.6
# Sell when price increased by TAKE_PROFIT_DELTA or decreased by STOP_LOSS_DELTA from entry
SIM_TAKE_PROFIT_DELTA = 0.03
SIM_STOP_LOSS_DELTA = 0.02
SIM_LOG_FILE = "btc_5min_sim.log"

# --- Weather Fund Engine (Polymarket) ---
BASE_URL = "https://gamma-api.polymarket.com/public-search"
SNAPSHOT_INTERVAL = 120  # seconds
BANKROLL = 20.0
MAX_TOTAL_EXPOSURE = 0.20  # 20% portfolio cap
MAX_CITY_EXPOSURE = 0.10   # 10% per city cap
MIN_LIQUIDITY = 20.0
MAX_SPREAD = 0.05
LIVE_TRADING = True
MAX_TRADES_PER_CYCLE = 10
MAX_ALLOWED_DISTANCE = 1.5
# Skip trade if any sibling bucket (same event) has implied prob >= this (0.6–1). 0.85 = skip when sibling > 85%.
MAX_SIBLING_PROB = 0.85
OPEN_POSITIONS_FILE = "open_positions.json"

WEATHER_QUERIES = [
    "highest temperature",
    "lowest temperature",
    "temperature",
    # "rain",
    # "snow",
    # "precipitation",
    # "wind",
    # "humidity",
    # "storm",
    # "hurricane",
]

OPEN_METEO_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude={lat}&longitude={lon}&daily=temperature_2m_max&timezone=auto"
)
