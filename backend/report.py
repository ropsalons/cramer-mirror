"""
End-of-week SPY benchmark report.

Run at end-of-week (e.g. Friday after close, or anytime Saturday/Sunday).
Compares Cramer Mirror paper portfolio against just holding SPY over the
same window. Honest numbers — never flatter the strategy (charter §6).

Usage:
    TZ=America/New_York python -m backend.report --start 2026-05-26 --end 2026-05-30
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

import requests

from . import config
from .alpaca_client import AlpacaPaperClient
from .firebase_client import FirebaseClient

log = logging.getLogger("cramer_mirror.report")
ET = ZoneInfo("America/New_York")


def _fmt_usd(x: float | int) -> str:
    return f"${int(round(x)):,}"


def _spy_return_pct(client: AlpacaPaperClient, start: str, end: str) -> Optional[float]:
    """SPY return % over [start, end] using Alpaca daily bars (data endpoint)."""
    try:
        r = requests.get(
            f"{config.ALPACA_DATA_BASE_URL}/v2/stocks/SPY/bars",
            headers={
                "APCA-API-KEY-ID": config.ALPACA_API_KEY_ID or "",
                "APCA-API-SECRET-KEY": config.ALPACA_API_SECRET_KEY or "",
            },
            params={
                "timeframe": "1Day",
                "start": f"{start}T13:30:00Z",
                "end": f"{end}T21:00:00Z",
                "adjustment": "all",
            },
            timeout=15,
        )
        r.raise_for_status()
        bars = r.json().get("bars", [])
        if len(bars) < 2:
            return None
        open_px = float(bars[0]["o"])
        close_px = float(bars[-1]["c"])
        return (close_px - open_px) / open_px * 100.0
    except Exception as e:
        log.error("SPY return fetch failed: %s", e)
        return None


@dataclass
class TradeRecord:
    symbol: str
    side: str
    qty: int
    at: str
    reason: str = ""


def _load_trade_log() -> list[TradeRecord]:
    fb = FirebaseClient()
    raw = fb.get("trade_log") or {}
    out = []
    for _, t in (raw.items() if isinstance(raw, dict) else []):
        out.append(TradeRecord(
            symbol=t.get("symbol", ""), side=t.get("side", ""),
            qty=int(t.get("qty", 0)), at=t.get("at", ""), reason=t.get("reason", ""),
        ))
    return out


def _classify_trades(trades: list[TradeRecord]) -> dict:
    """
    Round-trip win/loss accounting: pair each buy with the next sell of the same symbol.
    Realized P/L per round-trip uses Alpaca's marketable price snapshots.
    This is approximate — the authoritative number is account.portfolio_value.
    """
    wins, losses, round_trips = 0, 0, []
    open_lots: dict[str, list[TradeRecord]] = {}
    for t in sorted(trades, key=lambda x: x.at):
        if t.side == "buy":
            open_lots.setdefault(t.symbol, []).append(t)
        elif t.side == "sell" and open_lots.get(t.symbol):
            buy = open_lots[t.symbol].pop(0)
            round_trips.append({"symbol": t.symbol, "buy": buy.at, "sell": t.at, "qty": t.qty})
    # We don't have execution prices in the trade_log for v0.1 (added later);
    # so leave win/loss as a count of completed round trips for honesty.
    return {"completed_round_trips": len(round_trips), "details": round_trips}


def generate_report(start: str, end: str) -> dict:
    client = AlpacaPaperClient()
    account = client.get_account()
    positions = client.list_positions()
    trades = _load_trade_log()

    final_value = account.portfolio_value
    baseline = config.STARTING_CAPITAL_USD
    cramer_return_pct = (final_value - baseline) / baseline * 100.0
    spy_return_pct = _spy_return_pct(client, start, end)
    delta = (cramer_return_pct - spy_return_pct) if spy_return_pct is not None else None

    # Best/worst by current unrealized P/L. (Once round-trip prices are tracked,
    # switch to realized P/L per ticker.)
    by_symbol = sorted(positions, key=lambda p: p.unrealized_pl, reverse=True)
    best = by_symbol[0] if by_symbol else None
    worst = by_symbol[-1] if by_symbol else None

    rt = _classify_trades(trades)

    return {
        "window": {"start": start, "end": end},
        "final_value": _fmt_usd(final_value),
        "baseline": _fmt_usd(baseline),
        "return_pct": round(cramer_return_pct, 2),
        "spy_return_pct": round(spy_return_pct, 2) if spy_return_pct is not None else None,
        "vs_spy_pct": round(delta, 2) if delta is not None else None,
        "verdict": _verdict(cramer_return_pct, spy_return_pct),
        "trade_count": len(trades),
        "round_trips": rt["completed_round_trips"],
        "best_position": (
            {"symbol": best.symbol, "unrealized_pl": _fmt_usd(best.unrealized_pl)} if best else None
        ),
        "worst_position": (
            {"symbol": worst.symbol, "unrealized_pl": _fmt_usd(worst.unrealized_pl)} if worst else None
        ),
    }


def _verdict(cramer: float, spy: Optional[float]) -> str:
    if spy is None:
        return "SPY data unavailable — cannot compare honestly."
    if cramer > spy:
        return f"Cramer Mirror beat SPY by {cramer - spy:+.2f}% over this window."
    if cramer < spy:
        return f"Cramer Mirror trailed SPY by {spy - cramer:.2f}% over this window. The strategy underperformed the index."
    return "Cramer Mirror matched SPY exactly. No edge demonstrated."


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--start", required=True, help="YYYY-MM-DD (inclusive)")
    p.add_argument("--end", required=True, help="YYYY-MM-DD (inclusive)")
    p.add_argument("--out", help="Path to write the report JSON (default: stdout)")
    args = p.parse_args(argv)

    rpt = generate_report(args.start, args.end)
    out = json.dumps(rpt, indent=2)
    if args.out:
        with open(args.out, "w") as f:
            f.write(out)
    else:
        print(out)

    # Also stash in Firebase so the dashboard can show it.
    FirebaseClient().put(f"weekly_reports/{args.end}", rpt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
