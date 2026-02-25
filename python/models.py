"""Data models for the Weather Fund Engine."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class TradeSignal:
    market_id: str
    token_id: str
    event: str
    city: str
    bucket_temp: float  # center of bucket [low, high] in °C (for display/logging)
    forecast_temp: float
    forecast_prob: float
    market_prob: float
    edge: float
    kelly_fraction: float
    position_size: float


@dataclass
class Position:
    market_id: str
    token_id: str
    event: str
    city: str
    bucket_temp: float
    entry_price: float
    entry_edge: float
    forecast_temp: float
    size: float
    timestamp: int


@dataclass
class MarketState:
    market_id: str
    best_yes: float
    best_no: float
    yes_liquidity: float
    no_liquidity: float
