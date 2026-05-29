"""
Daily digest writer + optional email.

Writes a short EOD summary to Firebase under cramerMirror/digests/{YYYY-MM-DD}.
If OPERATOR_EMAIL + SMTP_* env vars are set, also emails the digest.
"""

from __future__ import annotations

import logging
import os
import smtplib
from datetime import datetime
from email.mime.text import MIMEText
from zoneinfo import ZoneInfo

from . import config
from .firebase_client import FirebaseClient

log = logging.getLogger("cramer_mirror.digest")

ET = ZoneInfo("America/New_York")


def _fmt_usd(x: float | int) -> str:
    # Charter §2: no cents.
    return f"${int(round(x)):,}"


def build_digest(
    account_value: float,
    cash: float,
    today_pl: float,
    cumulative_pl: float,
    positions: list,
    trades_today: list,
    skipped_today: list,
    kill_switch: bool,
    reason: str = "",
) -> dict:
    now = datetime.now(ET)
    return {
        "as_of": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "account": {
            "value": _fmt_usd(account_value),
            "cash": _fmt_usd(cash),
            "baseline": _fmt_usd(config.STARTING_CAPITAL_USD),
            "today_pl": _fmt_usd(today_pl),
            "cumulative_pl": _fmt_usd(cumulative_pl),
            "return_pct": round((account_value - config.STARTING_CAPITAL_USD)
                                / config.STARTING_CAPITAL_USD * 100, 2),
        },
        "positions": [
            {
                "symbol": p.symbol,
                "qty": int(p.qty),
                "avg_entry": _fmt_usd(p.avg_entry_price),
                "market_value": _fmt_usd(p.market_value),
                "unrealized_pl": _fmt_usd(p.unrealized_pl),
            } for p in positions
        ],
        "trades_today": [
            {"symbol": t.symbol, "side": t.side, "qty": t.qty, "reason": t.reason}
            for t in trades_today
        ],
        "skipped_today": skipped_today,
        "kill_switch": kill_switch,
        "seatbelt_reason": reason,
    }


def write_digest(digest: dict) -> None:
    fb = FirebaseClient()
    fb.put(f"digests/{digest['date']}", digest)
    fb.put("latest_digest", digest)
    log.info("Wrote digest for %s (value=%s, today_pl=%s)",
             digest["date"], digest["account"]["value"], digest["account"]["today_pl"])


def email_digest(digest: dict) -> None:
    host = os.environ.get("SMTP_HOST")
    user = os.environ.get("SMTP_USER")
    pw = os.environ.get("SMTP_PASSWORD")
    port = int(os.environ.get("SMTP_PORT", "587"))
    to = config.OPERATOR_EMAIL
    if not (host and user and pw and to):
        log.info("Email skipped — SMTP env or OPERATOR_EMAIL missing.")
        return

    body_lines = [
        f"Cramer Mirror — {digest['date']}",
        "",
        f"Account value: {digest['account']['value']} (baseline {digest['account']['baseline']})",
        f"Today P/L:     {digest['account']['today_pl']}",
        f"Cumulative:    {digest['account']['cumulative_pl']}  ({digest['account']['return_pct']:+.2f}%)",
        f"Kill switch:   {'TRIPPED — ' + digest['seatbelt_reason'] if digest['kill_switch'] else 'armed'}",
        "",
        f"Trades today ({len(digest['trades_today'])}):",
        *[f"  {t['side'].upper()} {t['qty']} {t['symbol']} — {t['reason']}" for t in digest["trades_today"]],
        "",
        f"Skipped today ({len(digest['skipped_today'])}):",
        *[f"  {s.get('ticker','?')} — {s.get('reason','?')}" for s in digest["skipped_today"]],
        "",
        f"Positions ({len(digest['positions'])}):",
        *[f"  {p['symbol']:5s}  qty {p['qty']:>5d}  mv {p['market_value']:>8s}  unrealized {p['unrealized_pl']:>8s}"
          for p in digest["positions"]],
    ]
    msg = MIMEText("\n".join(body_lines))
    msg["Subject"] = f"Cramer Mirror — {digest['date']} — {digest['account']['value']} ({digest['account']['return_pct']:+.2f}%)"
    msg["From"] = user
    msg["To"] = to
    try:
        with smtplib.SMTP(host, port) as s:
            s.starttls()
            s.login(user, pw)
            s.sendmail(user, [to], msg.as_string())
        log.info("Emailed digest to %s", to)
    except Exception as e:
        log.error("Email send failed: %s", e)
