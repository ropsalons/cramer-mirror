"""
FastAPI app — exposes dashboard endpoints + drives the autonomous loop.

The scheduled loop runs every POLL_INTERVAL_MS (max 4x/hour per charter §2).
It pulls signals, decides trades, executes against the paper endpoint, logs
everything to Firebase, and writes an EOD digest at market close.
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .alpaca_client import AlpacaPaperClient
from .digest import build_digest, email_digest, write_digest
from .firebase_client import FirebaseClient
from .signals import aggregate_by_ticker, pull_all
from .strategy import decide, evaluate_seatbelts

os.environ.setdefault("TZ", "America/New_York")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s")
log = logging.getLogger("cramer_mirror.main")

ET = ZoneInfo("America/New_York")
MARKET_OPEN = dtime(9, 30)
MARKET_CLOSE = dtime(16, 0)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(_run_loop())
    log.info("Cramer Mirror loop started — poll interval %d ms", config.POLL_INTERVAL_MS)
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="Cramer Mirror", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


# ---- state ----
_state = {
    "trades_today": 0,
    "last_run_date": "",
    "last_run_iso": "",
    "last_seatbelts": None,
    "last_trades": [],
    "last_skipped": [],
}


def _new_day() -> str:
    return datetime.now(ET).strftime("%Y-%m-%d")


def _market_open_now() -> bool:
    now = datetime.now(ET)
    if now.weekday() >= 5:
        return False
    t = now.time()
    return MARKET_OPEN <= t <= MARKET_CLOSE


# ---- core loop tick ----

def _tick() -> dict:
    """One pass of the loop. Pure function over current state — easy to unit test."""
    client = AlpacaPaperClient()
    fb = FirebaseClient()

    today = _new_day()
    if today != _state["last_run_date"]:
        _state["trades_today"] = 0
        _state["last_run_date"] = today

    signals = pull_all()
    aggregated = aggregate_by_ticker(signals)

    trades, skipped, seatbelts = decide(
        client,
        aggregated,
        trades_today=_state["trades_today"],
        baseline_usd=config.STARTING_CAPITAL_USD,
    )

    executed = []
    if _market_open_now():
        for t in trades:
            try:
                if t.side == "sell":
                    client.close_position(t.symbol)
                else:
                    client.submit_market_order(t.symbol, t.qty, t.side)
                _state["trades_today"] += 1
                executed.append({
                    "symbol": t.symbol, "side": t.side, "qty": t.qty,
                    "reason": t.reason, "horizon": t.horizon,
                    "at": datetime.now(ET).isoformat(),
                })
                fb.push("trade_log", executed[-1])
            except Exception as e:
                log.exception("Trade execution failed for %s: %s", t.symbol, e)
                fb.push("errors", {"at": datetime.now(ET).isoformat(),
                                   "symbol": t.symbol, "error": str(e)})
    else:
        log.info("Market closed — not executing %d intended trades.", len(trades))

    # Always log signals + seatbelts even when closed.
    fb.put("seatbelts", {
        "kill_switch": seatbelts.kill_switch_tripped,
        "daily_loss": seatbelts.daily_loss_tripped,
        "trades_today": seatbelts.trades_today,
        "drawdown_pct": seatbelts.drawdown_pct,
        "reason": seatbelts.reason,
        "as_of": datetime.now(ET).isoformat(),
    })

    account = client.get_account()
    positions = client.list_positions()
    fb.put("account", {
        "value": int(round(account.portfolio_value)),
        "cash": int(round(account.cash)),
        "baseline": config.STARTING_CAPITAL_USD,
        "return_pct": round((account.portfolio_value - config.STARTING_CAPITAL_USD)
                            / config.STARTING_CAPITAL_USD * 100, 2),
        "as_of": datetime.now(ET).isoformat(),
    })
    fb.put("positions", [
        {"symbol": p.symbol, "qty": int(p.qty),
         "avg_entry": int(round(p.avg_entry_price)),
         "market_value": int(round(p.market_value)),
         "unrealized_pl": int(round(p.unrealized_pl))}
        for p in positions
    ])
    fb.put("signal_feed", [
        {"source": s.source, "ticker": s.ticker, "direction": s.direction,
         "confidence": round(s.confidence, 3), "at": s.timestamp.isoformat()}
        for s in signals[:50]
    ])

    _state["last_run_iso"] = datetime.now(ET).isoformat()
    _state["last_seatbelts"] = seatbelts
    _state["last_trades"] = executed
    _state["last_skipped"] = skipped

    return {"executed": executed, "skipped": skipped, "seatbelts": seatbelts.__dict__,
            "account": account.__dict__, "positions_count": len(positions)}


async def _run_loop():
    interval_s = config.POLL_INTERVAL_MS / 1000.0
    while True:
        try:
            _tick()
            # Write EOD digest at/after market close once per day
            now = datetime.now(ET)
            if now.weekday() < 5 and now.time() >= dtime(16, 5):
                today = now.strftime("%Y-%m-%d")
                marker = FirebaseClient().get(f"digest_marker/{today}")
                if not marker:
                    _write_eod_digest()
                    FirebaseClient().put(f"digest_marker/{today}", {"written_at": now.isoformat()})
        except Exception as e:
            log.exception("Tick failed: %s", e)
        await asyncio.sleep(interval_s)


def _write_eod_digest():
    client = AlpacaPaperClient()
    account = client.get_account()
    positions = client.list_positions()
    seatbelts = evaluate_seatbelts(account, _state["trades_today"], config.STARTING_CAPITAL_USD)
    digest = build_digest(
        account_value=account.portfolio_value,
        cash=account.cash,
        today_pl=sum(p.unrealized_pl for p in positions),
        cumulative_pl=account.portfolio_value - config.STARTING_CAPITAL_USD,
        positions=positions,
        trades_today=[],   # already pushed to trade_log individually; include only summary here
        skipped_today=_state["last_skipped"],
        kill_switch=seatbelts.kill_switch_tripped,
        reason=seatbelts.reason,
    )
    write_digest(digest)
    email_digest(digest)


# ---- HTTP endpoints (read-only — dashboard) ----

@app.get("/health")
def health():
    return {"ok": True, "now_et": datetime.now(ET).isoformat()}


@app.get("/status")
def status():
    """Snapshot for dashboard. Pulls live from Alpaca; lightweight."""
    client = AlpacaPaperClient()
    account = client.get_account()
    positions = client.list_positions()
    return {
        "as_of": datetime.now(ET).isoformat(),
        "account": {
            "value": int(round(account.portfolio_value)),
            "cash": int(round(account.cash)),
            "baseline": config.STARTING_CAPITAL_USD,
            "return_pct": round((account.portfolio_value - config.STARTING_CAPITAL_USD)
                                / config.STARTING_CAPITAL_USD * 100, 2),
        },
        "positions": [
            {"symbol": p.symbol, "qty": int(p.qty),
             "avg_entry": int(round(p.avg_entry_price)),
             "market_value": int(round(p.market_value)),
             "unrealized_pl": int(round(p.unrealized_pl))}
            for p in positions
        ],
        "seatbelts": (_state["last_seatbelts"].__dict__ if _state["last_seatbelts"] else None),
        "last_run": _state["last_run_iso"],
        "trades_today": _state["trades_today"],
        "last_trades": _state["last_trades"],
        "last_skipped": _state["last_skipped"],
    }


@app.post("/run-now")
def run_now():
    """Operator-triggered tick (still respects all seatbelts, paper-only)."""
    return _tick()
