"""Utility functions: coordinates, temperature parsing, forecast probability, HTTP."""

import re
from datetime import datetime
from typing import Optional, Tuple

import httpx
from scipy.stats import norm

from config import OPEN_METEO_URL

# ---------------------------------------------------------------------------
# City coordinates (same mapping as Rust)
# ---------------------------------------------------------------------------

CITY_COORDINATES = {
    "nyc": (40.7128, -74.0060),
    "new-york": (40.7128, -74.0060),
    "chicago": (41.8781, -87.6298),
    "dallas": (32.7767, -96.7970),
    "los-angeles": (34.0522, -118.2437),
    "miami": (25.7617, -80.1918),
    "seattle": (47.6062, -122.3321),
    "denver": (39.7392, -104.9903),
    "boston": (42.3601, -71.0589),
    "london": (51.5074, -0.1278),
    "paris": (48.8566, 2.3522),
    "berlin": (52.5200, 13.4050),
    "madrid": (40.4168, -3.7038),
    "rome": (41.9028, 12.4964),
    "seoul": (37.5665, 126.9780),
    "tokyo": (35.6762, 139.6503),
    "beijing": (39.9042, 116.4074),
    "shanghai": (31.2304, 121.4737),
    "hong-kong": (22.3193, 114.1694),
    "ankara": (39.9334, 32.8597),
    "istanbul": (41.0082, 28.9784),
    "dubai": (25.2048, 55.2708),
    "sydney": (-33.8688, 151.2093),
    "melbourne": (-37.8136, 144.9631),
}


def city_coordinates(city: str) -> Optional[Tuple[float, float]]:
    return CITY_COORDINATES.get(city)


def extract_city_from_slug(slug: str) -> Optional[str]:
    parts = slug.split("-")
    for i, part in enumerate(parts):
        if part == "in" and i + 1 < len(parts):
            return parts[i + 1]
    return None


# ---------------------------------------------------------------------------
# Temperature parsing: exact Celsius ranges for strategy (no rounding).
# 36-37°F → (2.222..., 2.777...)°C. Only parses if ° present (skip e.g. "3-4\"" inches).
# ---------------------------------------------------------------------------

def fahrenheit_to_celsius_exact(fahrenheit: float) -> float:
    """Exact conversion: (°F - 32) / 1.8. No rounding. 36°F → 2.222..., 37°F → 2.777..."""
    return (fahrenheit - 32) / 1.8


def _is_temperature_title(q: str) -> bool:
    """Only treat as temperature if it has degree symbol (skip e.g. 3-4\" inches)."""
    return "°" in q or "°F" in q or "°C" in q


def _strip_unit(s: str) -> str:
    """Remove trailing F/C so we can float() the number."""
    return re.sub(r"[cCfF]\s*$", "", s.strip()).strip()


# Use a large finite bound for "or below" / "or higher" so CDF is stable (avoid inf in norm)
_BELOW_LOW = -50.0   # °C (effectively -inf for weather)
_ABOVE_HIGH = 60.0  # °C (effectively +inf for weather)


def extract_temperature_range(q: str) -> Optional[Tuple[float, float]]:
    """
    Parse groupItemTitle to exact Celsius range (low_c, high_c) for strategy.
    - "36-37°F" → (2.222..., 2.777...)  [exact, no rounding]
    - "7°C" → (6.5, 7.5)  [1°C bucket centered at 7]
    - "37°F or below" → (_BELOW_LOW, 2.778...)
    - "52°F or higher" → (11.111..., _ABOVE_HIGH)
    Returns None if not a temperature bucket (e.g. precipitation "3-4\"").
    """
    if not q or not q.strip():
        return None
    if not _is_temperature_title(q):
        return None

    temp_str = q.replace("°C", "C").replace("°F", "F").strip()
    is_fahrenheit = "F" in q or "f" in q

    # "37°F or below" → (-inf, 37°F in C]
    if "or below" in temp_str.lower():
        s = temp_str.lower().replace("or below", "").strip()
        s = _strip_unit(s)
        try:
            val = float(s)
            high_c = fahrenheit_to_celsius_exact(val) if is_fahrenheit else val
            return (_BELOW_LOW, high_c)
        except ValueError:
            return None

    # "52°F or higher" → [52°F in C, +inf)
    if "or higher" in temp_str.lower():
        s = temp_str.lower().replace("or higher", "").strip()
        s = _strip_unit(s)
        try:
            val = float(s)
            low_c = fahrenheit_to_celsius_exact(val) if is_fahrenheit else val
            return (low_c, _ABOVE_HIGH)
        except ValueError:
            return None

    # "36-37°F" or "40-41°F" — exact range in Celsius
    if "-" in temp_str:
        left, _, right = temp_str.partition("-")
        left = _strip_unit(left.strip())
        right = _strip_unit(right.strip())
        try:
            left_val = float(left)
            right_val = float(right)
            if is_fahrenheit:
                low_c = fahrenheit_to_celsius_exact(left_val)
                high_c = fahrenheit_to_celsius_exact(right_val)
            else:
                low_c, high_c = left_val, right_val
            if low_c > high_c:
                low_c, high_c = high_c, low_c
            return (low_c, high_c)
        except ValueError:
            return None

    # Single value: "7°C" or "44°F" — treat as 1°C bucket centered at value
    temp_str = _strip_unit(temp_str)
    try:
        val = float(temp_str)
        if is_fahrenheit:
            center_c = fahrenheit_to_celsius_exact(val)
        else:
            center_c = val
        return (center_c - 0.5, center_c + 0.5)
    except ValueError:
        return None


def bucket_center(low_c: float, high_c: float) -> float:
    """Center of bucket for display/logging. Handles semi-infinite buckets."""
    if low_c <= _BELOW_LOW + 10:
        return high_c - 0.5
    if high_c >= _ABOVE_HIGH - 10:
        return low_c + 0.5
    return (low_c + high_c) / 2


def distance_to_bucket(forecast_temp: float, bucket_low: float, bucket_high: float) -> float:
    """
    Distance from forecast_temp to the bucket [bucket_low, bucket_high].
    Zero if forecast is inside the bucket, else distance to nearest endpoint.
    """
    if bucket_low <= forecast_temp <= bucket_high:
        return 0.0
    if forecast_temp < bucket_low:
        return bucket_low - forecast_temp
    return forecast_temp - bucket_high


# ---------------------------------------------------------------------------
# Forecast probability: P(bucket_low <= T <= bucket_high), T ~ Normal(forecast_temp, sigma)
# ---------------------------------------------------------------------------

def forecast_probability(bucket_low: float, bucket_high: float, forecast_temp: float, sigma: float) -> float:
    """Probability that outcome falls in [bucket_low, bucket_high] given forecast_temp and sigma."""
    if sigma <= 0:
        return 0.0
    cdf_low = 0.0 if bucket_low <= _BELOW_LOW + 10 else norm.cdf(bucket_low, forecast_temp, sigma)
    cdf_high = 1.0 if bucket_high >= _ABOVE_HIGH - 10 else norm.cdf(bucket_high, forecast_temp, sigma)
    prob = cdf_high - cdf_low
    prob = max(0.02, min(0.85, prob))
    return max(0.0, min(1.0, prob))


def adaptive_sigma(days_out: int) -> float:
    if days_out <= 1:
        return 1.8
    if days_out == 2:
        return 2.2
    if days_out <= 4:
        return 2.8
    if days_out <= 7:
        return 3.5
    return 4.5


def days_until_event(end_date_iso: str) -> Optional[int]:
    """Days from today (UTC date) to the event date. 0 = today, 1 = tomorrow, etc."""
    if not end_date_iso:
        return None
    try:
        parsed = datetime.fromisoformat(end_date_iso.replace("Z", "+00:00"))
        event_date = parsed.date()
        today = datetime.utcnow().date()
        delta_days = (event_date - today).days
        return max(0, delta_days)
    except (ValueError, TypeError, AttributeError):
        return None


# ---------------------------------------------------------------------------
# Date helpers
# ---------------------------------------------------------------------------

def get_day_of_year_and_month(year: int, month: int, day: int) -> Tuple[int, int]:
    d = datetime(year, month, day)
    day_of_year = d.timetuple().tm_yday
    return day_of_year, month


# ---------------------------------------------------------------------------
# HTTP: fetch forecast temperature for a specific day
# day_index: 0 = today, 1 = tomorrow, 2 = in 2 days (matches Open-Meteo daily array)
# ---------------------------------------------------------------------------

async def fetch_forecast_temperature(
    client: httpx.AsyncClient,
    lat: float,
    lon: float,
    day_index: int = 0,
) -> Optional[float]:
    """
    Fetch daily max temperature from Open-Meteo.
    day_index 0 = today, 1 = tomorrow, etc. Use this for the market's event date.
    """
    url = OPEN_METEO_URL.format(lat=lat, lon=lon)
    try:
        resp = await client.get(url)
        if resp.status_code == 429:
            print("🚨 RATE LIMITED (429) from Open-Meteo")
            return None
        if not resp.is_success:
            print(f"⚠️ Open-Meteo error: {resp.status_code}")
            return None
        data = resp.json()
        temps = data.get("daily", {}).get("temperature_2m_max") or []
        if not temps or day_index < 0 or day_index >= len(temps):
            return None
        return temps[day_index]
    except Exception as e:
        print(f"❌ Request failed: {e}")
        return None
