"""
Signal pullers — public sources only.

Each puller returns a normalized list[Signal]. The strategy engine consumes
normalized signals and is agnostic to where they came from. Adding a new
advisor means wiring a new puller and registering it in config.SIGNAL_SOURCES.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Iterable

import requests

from . import config

log = logging.getLogger("cramer_mirror.signals")


@dataclass
class Signal:
    """Normalized signal emitted by any source."""
    source: str                 # e.g. "cramer_mentions"
    ticker: str                 # symbol, uppercased
    direction: str              # "BUY" | "SELL" | "NEUTRAL"
    confidence: float           # 0..1
    timestamp: datetime         # tz-aware America/New_York preferred
    horizon: str = "SWING"      # "SWING" | "HOLD"
    raw: dict = field(default_factory=dict)


# ----- HTTP helper -----

def _get(url: str, params: dict, timeout: int = 10) -> dict | list:
    log.debug("GET %s params=%s", url, {k: v for k, v in params.items() if "token" not in k})
    r = requests.get(url, params=params, timeout=timeout)
    r.raise_for_status()
    return r.json()


# ----- Cramer mentions (StockNewsAPI public endpoint) -----

def pull_cramer_mentions(source: config.SignalSource) -> list[Signal]:
    """
    Cramer public mentions w/ sentiment. The endpoint is public.
    We do NOT scrape CNBC Investing Club or any paywalled source (charter §4.2).
    """
    if not source.api_key:
        log.warning("cramer_mentions: STOCKNEWS_API_KEY missing, returning no signals.")
        return []

    params = {
        "people": source.filter_params.get("people", "Jim Cramer"),
        "items": source.filter_params.get("items", 50),
        "token": source.api_key,
    }
    try:
        body = _get(source.base_url + "/category", params=params)
    except Exception as e:
        log.error("cramer_mentions pull failed: %s", e)
        return []

    out: list[Signal] = []
    for item in (body.get("data", []) if isinstance(body, dict) else []):
        sentiment = (item.get("sentiment") or "").lower()
        tickers = item.get("tickers", []) or []
        published = item.get("date") or item.get("published")
        try:
            ts = datetime.fromisoformat(published.replace("Z", "+00:00")) if published else datetime.now(timezone.utc)
        except Exception:
            ts = datetime.now(timezone.utc)

        if sentiment in ("positive", "bullish"):
            direction = "BUY"
            confidence = 0.7
        elif sentiment in ("negative", "bearish"):
            direction = "SELL"
            confidence = 0.7
        else:
            continue        # skip neutral mentions — too noisy

        for t in tickers:
            out.append(Signal(
                source=source.name,
                ticker=t.upper(),
                direction=direction,
                confidence=confidence * source.weight,
                timestamp=ts,
                horizon="SWING",
                raw={"headline": item.get("title"), "url": item.get("news_url")},
            ))
    log.info("cramer_mentions: %d normalized signals", len(out))
    return out


# ----- Analyst up/downgrades (Finnhub public endpoint) -----

def pull_analyst_ratings(source: config.SignalSource) -> list[Signal]:
    if not source.api_key:
        log.info("analyst_ratings: FINNHUB_API_KEY missing, skipping.")
        return []

    lookback = source.filter_params.get("lookback_days", 2)
    frm = (datetime.now(timezone.utc) - timedelta(days=lookback)).strftime("%Y-%m-%d")
    to = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    out: list[Signal] = []
    # Finnhub upgrade-downgrade endpoint requires symbol; without a watchlist
    # we hold a small core list. For paper experiment we sweep SPY/QQQ holdings
    # plus any tickers we currently own, leaving this stub for expansion.
    for symbol in source.filter_params.get("symbols", []):
        try:
            body = _get(
                f"{source.base_url}/stock/upgrade-downgrade",
                params={"symbol": symbol, "from": frm, "to": to, "token": source.api_key},
            )
        except Exception as e:
            log.error("analyst_ratings pull failed for %s: %s", symbol, e)
            continue
        for item in (body if isinstance(body, list) else []):
            action = (item.get("action") or "").lower()
            if action == "up":
                direction, confidence = "BUY", 0.5
            elif action == "down":
                direction, confidence = "SELL", 0.5
            else:
                continue
            try:
                ts = datetime.fromtimestamp(item.get("gradeTime", time.time()), tz=timezone.utc)
            except Exception:
                ts = datetime.now(timezone.utc)
            out.append(Signal(
                source=source.name,
                ticker=symbol.upper(),
                direction=direction,
                confidence=confidence * source.weight,
                timestamp=ts,
                horizon="SWING",
                raw=item,
            ))
    return out


# ----- Congressional trades (Quiver public mirror) — disabled by default -----

def pull_congress_trades(source: config.SignalSource) -> list[Signal]:
    if not source.api_key:
        log.info("congress_trades: QUIVER_API_KEY missing, skipping.")
        return []
    try:
        body = _get(
            source.base_url,
            params={},
            timeout=15,
        )
    except Exception as e:
        log.error("congress_trades pull failed: %s", e)
        return []

    lookback = source.filter_params.get("lookback_days", 7)
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback)
    out: list[Signal] = []
    for row in (body if isinstance(body, list) else []):
        ticker = (row.get("Ticker") or "").upper()
        txn = (row.get("Transaction") or "").lower()
        try:
            ts = datetime.fromisoformat(row.get("TransactionDate"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
        except Exception:
            ts = datetime.now(timezone.utc)
        if ts < cutoff or not ticker:
            continue
        if "purchase" in txn:
            direction, confidence = "BUY", 0.4
        elif "sale" in txn:
            direction, confidence = "SELL", 0.4
        else:
            continue
        out.append(Signal(
            source=source.name, ticker=ticker, direction=direction,
            confidence=confidence * source.weight, timestamp=ts,
            horizon="HOLD", raw=row,
        ))
    return out


# ----- Form 13F (SEC EDGAR) — disabled by default; quarterly lag is severe -----

def pull_form_13f(source: config.SignalSource) -> list[Signal]:
    # Stub: 13F is quarterly and lagged. We expose the puller so it can be
    # enabled in config, but it will never drive a fast trading loop on its own.
    log.info("form_13f: stub puller, returning no signals.")
    return []


# ----- Router -----

PULLERS = {
    "news_sentiment": pull_cramer_mentions,
    "analyst_rating": pull_analyst_ratings,
    "congress_trades": pull_congress_trades,
    "form_13f": pull_form_13f,
}


def pull_all() -> list[Signal]:
    """Pull every enabled source and return the merged signal list."""
    out: list[Signal] = []
    for source in config.enabled_sources():
        puller = PULLERS.get(source.kind)
        if not puller:
            log.warning("No puller registered for kind=%s (source=%s)", source.kind, source.name)
            continue
        try:
            out.extend(puller(source))
        except Exception as e:
            log.exception("Puller failed for source=%s: %s", source.name, e)
    return out


def aggregate_by_ticker(signals: Iterable[Signal]) -> dict[str, dict]:
    """
    Reduce many signals to a per-ticker net intent.
    Returns: { ticker: {"net_score": float, "direction": "BUY"|"SELL", "signals": [...]} }
    Positive net_score => BUY pressure; negative => SELL.
    """
    by_ticker: dict[str, list[Signal]] = {}
    for s in signals:
        by_ticker.setdefault(s.ticker, []).append(s)

    out: dict[str, dict] = {}
    for ticker, sigs in by_ticker.items():
        score = sum(
            (s.confidence if s.direction == "BUY" else -s.confidence if s.direction == "SELL" else 0.0)
            for s in sigs
        )
        out[ticker] = {
            "net_score": round(score, 4),
            "direction": "BUY" if score > 0 else ("SELL" if score < 0 else "NEUTRAL"),
            "signals": sigs,
        }
    return out
