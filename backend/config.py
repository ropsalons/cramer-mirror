"""
Cramer Mirror — central config.

Everything tunable lives here. All secrets come from env (never hardcoded).
Signal sources are defined in a single SIGNAL_SOURCES dict so advisors/feeds
can be added or removed without code changes (§5 of CHARTER_v0.1.md).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

# ----- Environment + timezone -----
os.environ.setdefault("TZ", "America/New_York")

# ----- Capital + strategy parameters -----
STARTING_CAPITAL_USD: int = 25_000              # $25k baseline
MAX_POSITION_PCT: float = 0.10                  # 10% per position cap (§4.4)
TARGET_POSITION_USD: int = 2_500                # equal-weight target
MAX_OPEN_POSITIONS: int = 12                    # ~12 names max
MAX_TRADES_PER_DAY: int = 5                     # §4.4
DAILY_LOSS_LIMIT_PCT: float = 0.05              # halt buys if -5% on the day
MAX_DRAWDOWN_KILL_PCT: float = 0.15             # kill switch at -15% from baseline
LIQUIDITY_PRICE_FLOOR_USD: float = 5.0          # no sub-$5 names (§4.5)
LIQUIDITY_AVG_VOLUME_FLOOR: int = 500_000       # 500k avg daily vol floor
SECTOR_CONCENTRATION_CEILING: float = 0.35      # no sector >35% of book

# Polling cadence: max 4x/hour = every 900_000 ms (charter §2)
POLL_INTERVAL_MS: int = 900_000

# Holding tag heuristic
SWING_HORIZON_DAYS: int = 5
HOLD_HORIZON_DAYS: int = 21

# ----- Firebase -----
FIREBASE_ROOT_PATH: str = "cramerMirror"        # own top-level path; rules MERGED not replaced
FIREBASE_CREDENTIALS_PATH: Optional[str] = os.environ.get("FIREBASE_CREDENTIALS_PATH")
FIREBASE_DATABASE_URL: Optional[str] = os.environ.get("FIREBASE_DATABASE_URL")

# ----- Alpaca (paper only until live gate cleared — charter §4.1, §7) -----
ALPACA_PAPER_BASE_URL: str = "https://paper-api.alpaca.markets"
ALPACA_DATA_BASE_URL: str = "https://data.alpaca.markets"
ALPACA_API_KEY_ID: Optional[str] = os.environ.get("ALPACA_API_KEY_ID")
ALPACA_API_SECRET_KEY: Optional[str] = os.environ.get("ALPACA_API_SECRET_KEY")
# Operator must explicitly flip this AFTER the live gate is cleared. Default stays paper.
ALPACA_LIVE_GATE_CLEARED: bool = os.environ.get("ALPACA_LIVE_GATE_CLEARED", "false").lower() == "true"

# ----- Operator alerts -----
OPERATOR_EMAIL: Optional[str] = os.environ.get("OPERATOR_EMAIL")
ALERT_WEBHOOK_URL: Optional[str] = os.environ.get("ALERT_WEBHOOK_URL")


@dataclass
class SignalSource:
    """One advisor/feed. Add a new advisor by adding one of these to SIGNAL_SOURCES."""
    name: str                                # human label, e.g. "cramer_mentions"
    kind: str                                # "news_sentiment" | "analyst_rating" | "congress_trades" | "form_13f"
    base_url: str                            # public endpoint base (no scraping paywalled sources)
    api_key_env: Optional[str] = None        # env var name holding the key (or None for fully public)
    weight: float = 1.0                      # signal weight (tuned by evidence over time)
    enabled: bool = True
    filter_params: dict = field(default_factory=dict)   # e.g. {"person": "Jim Cramer"}
    notes: str = ""

    @property
    def api_key(self) -> Optional[str]:
        return os.environ.get(self.api_key_env) if self.api_key_env else None


# Public-only sources (charter §4.2, §5). Each can be enabled/disabled or re-weighted.
SIGNAL_SOURCES: dict[str, SignalSource] = {
    "cramer_mentions": SignalSource(
        name="cramer_mentions",
        kind="news_sentiment",
        # StockNewsAPI provides a `people` filter that includes "Jim Cramer"
        # and a sentiment field. Public API, no paywalled scraping.
        base_url="https://stocknewsapi.com/api/v1",
        api_key_env="STOCKNEWS_API_KEY",
        weight=1.0,
        filter_params={"people": "Jim Cramer", "sentiment_required": True, "items": 50},
        notes="Cramer public mentions w/ sentiment. Primary signal for v0.1.",
    ),
    "analyst_ratings": SignalSource(
        name="analyst_ratings",
        kind="analyst_rating",
        # Finnhub publishes upgrade/downgrade events on a free public tier.
        base_url="https://finnhub.io/api/v1",
        api_key_env="FINNHUB_API_KEY",
        weight=0.5,
        filter_params={"lookback_days": 2},
        notes="Sell-side up/downgrades. Confirmatory, not primary.",
    ),
    "congress_trades": SignalSource(
        name="congress_trades",
        kind="congress_trades",
        # House/Senate periodic transaction reports are public; many free mirrors exist.
        base_url="https://api.quiverquant.com/beta/live/congresstrading",
        api_key_env="QUIVER_API_KEY",
        weight=0.25,
        filter_params={"lookback_days": 7},
        enabled=False,        # default off until operator activates
        notes="Congressional disclosures. Public PTRs. Off by default.",
    ),
    "form_13f": SignalSource(
        name="form_13f",
        kind="form_13f",
        # SEC EDGAR 13F filings are public domain.
        base_url="https://data.sec.gov/submissions",
        api_key_env=None,
        weight=0.15,
        filter_params={"lookback_days": 90},
        enabled=False,        # default off; 13F lag makes this confirmatory only
        notes="13F institutional holdings. Quarterly, lagged. Off by default.",
    ),
}


def enabled_sources() -> list[SignalSource]:
    return [s for s in SIGNAL_SOURCES.values() if s.enabled]
