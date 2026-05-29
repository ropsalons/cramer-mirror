"""
Decision engine + seatbelts.

Eats aggregated signals + Alpaca account state, emits a list of intended trades.
All seatbelts from CHARTER_v0.1.md §4 are enforced here in code.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from . import config
from .alpaca_client import AlpacaPaperClient, AlpacaAccount, AlpacaPosition

log = logging.getLogger("cramer_mirror.strategy")


@dataclass
class Trade:
    symbol: str
    side: str               # "buy" | "sell"
    qty: int
    reason: str             # short text — which signal(s) drove this
    horizon: str = "SWING"


@dataclass
class SeatbeltStatus:
    kill_switch_tripped: bool
    daily_loss_tripped: bool
    trades_today: int
    drawdown_pct: float
    reason: str = ""


def evaluate_seatbelts(
    account: AlpacaAccount,
    trades_today: int,
    baseline_usd: int = config.STARTING_CAPITAL_USD,
    open_pnl_today: float = 0.0,
) -> SeatbeltStatus:
    drawdown_pct = (baseline_usd - account.portfolio_value) / baseline_usd
    kill = drawdown_pct >= config.MAX_DRAWDOWN_KILL_PCT
    daily_loss = (open_pnl_today / baseline_usd) <= -config.DAILY_LOSS_LIMIT_PCT
    reason = ""
    if kill:
        reason = f"KILL SWITCH: drawdown {drawdown_pct*100:.1f}% >= {config.MAX_DRAWDOWN_KILL_PCT*100:.0f}%"
    elif daily_loss:
        reason = f"Daily loss limit: today P/L {open_pnl_today:+.0f} >= {config.DAILY_LOSS_LIMIT_PCT*100:.0f}% of baseline"
    elif trades_today >= config.MAX_TRADES_PER_DAY:
        reason = f"Trade cap reached: {trades_today}/{config.MAX_TRADES_PER_DAY} today"
    return SeatbeltStatus(
        kill_switch_tripped=kill,
        daily_loss_tripped=daily_loss,
        trades_today=trades_today,
        drawdown_pct=round(drawdown_pct, 4),
        reason=reason,
    )


def _passes_liquidity(client: AlpacaPaperClient, symbol: str) -> tuple[bool, str]:
    px = client.last_price(symbol)
    if px is None:
        return False, f"{symbol}: no quote"
    if px < config.LIQUIDITY_PRICE_FLOOR_USD:
        return False, f"{symbol}: price ${px:.2f} below ${config.LIQUIDITY_PRICE_FLOOR_USD:.0f} floor"
    vol = client.avg_volume_30d(symbol)
    if vol is not None and vol < config.LIQUIDITY_AVG_VOLUME_FLOOR:
        return False, f"{symbol}: avg vol {vol:,} below {config.LIQUIDITY_AVG_VOLUME_FLOOR:,} floor"
    return True, ""


def decide(
    client: AlpacaPaperClient,
    aggregated: dict[str, dict],
    trades_today: int,
    baseline_usd: int = config.STARTING_CAPITAL_USD,
) -> tuple[list[Trade], list[dict], SeatbeltStatus]:
    """
    Returns (trades_to_execute, skipped_signals_with_reasons, seatbelt_status).

    `aggregated` is the output of signals.aggregate_by_ticker().
    `trades_today` is how many trades we've already done in today's session.
    """
    account = client.get_account()
    positions = client.list_positions()
    held: dict[str, AlpacaPosition] = {p.symbol.upper(): p for p in positions}

    seatbelts = evaluate_seatbelts(account, trades_today, baseline_usd)
    trades: list[Trade] = []
    skipped: list[dict] = []

    # If kill switch is up, only SELLS are allowed (closing risk is fine).
    block_buys = seatbelts.kill_switch_tripped or seatbelts.daily_loss_tripped or (
        trades_today >= config.MAX_TRADES_PER_DAY
    )

    # Pull SELLs first — closing on negative signal is always allowed if we hold it.
    for ticker, agg in sorted(aggregated.items(), key=lambda kv: kv[1]["net_score"]):
        if agg["direction"] != "SELL":
            continue
        if ticker in held:
            qty = int(abs(held[ticker].qty))
            if qty <= 0:
                continue
            reason_signals = ", ".join(sorted({s.source for s in agg["signals"]}))
            trades.append(Trade(symbol=ticker, side="sell", qty=qty,
                                reason=f"net_score={agg['net_score']} from [{reason_signals}]"))

    remaining_slots = max(0, config.MAX_TRADES_PER_DAY - trades_today - len(trades))

    # Then BUYs — strongest net_score first.
    if not block_buys:
        ranked = sorted(aggregated.items(), key=lambda kv: -kv[1]["net_score"])
        for ticker, agg in ranked:
            if remaining_slots <= 0:
                break
            if agg["direction"] != "BUY":
                continue
            if ticker in held:
                skipped.append({"ticker": ticker, "reason": "already held"})
                continue
            if len(held) + sum(1 for t in trades if t.side == "buy") >= config.MAX_OPEN_POSITIONS:
                skipped.append({"ticker": ticker, "reason": f"max open positions ({config.MAX_OPEN_POSITIONS})"})
                continue
            ok, why = _passes_liquidity(client, ticker)
            if not ok:
                skipped.append({"ticker": ticker, "reason": why})
                continue

            px = client.last_price(ticker)
            if not px:
                skipped.append({"ticker": ticker, "reason": "no quote"})
                continue
            target_usd = min(config.TARGET_POSITION_USD, int(account.cash))
            if target_usd < px:
                skipped.append({"ticker": ticker, "reason": f"cash ${int(account.cash)} below 1 share ${px:.2f}"})
                continue
            # Cap per-position at 10% of portfolio value
            max_position_usd = int(account.portfolio_value * config.MAX_POSITION_PCT)
            target_usd = min(target_usd, max_position_usd)
            qty = max(1, int(target_usd // px))
            reason_signals = ", ".join(sorted({s.source for s in agg["signals"]}))
            trades.append(Trade(
                symbol=ticker, side="buy", qty=qty,
                reason=f"net_score={agg['net_score']} from [{reason_signals}]",
                horizon="SWING",
            ))
            remaining_slots -= 1
    else:
        for ticker, agg in aggregated.items():
            if agg["direction"] == "BUY":
                skipped.append({"ticker": ticker, "reason": seatbelts.reason or "buys blocked"})

    return trades, skipped, seatbelts
