"""
Alpaca paper-only client.

Hard refuses to talk to the live endpoint unless ALPACA_LIVE_GATE_CLEARED=true
AND a separate `confirm_live=True` is passed at construction. Default is paper.
This is charter §4.1 + §7 enforced in code.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import requests

from . import config

log = logging.getLogger("cramer_mirror.alpaca")


class PaperGateViolation(RuntimeError):
    """Raised if anything tries to point this client at a live endpoint."""


@dataclass
class AlpacaPosition:
    symbol: str
    qty: float
    avg_entry_price: float
    market_value: float
    unrealized_pl: float
    side: str


@dataclass
class AlpacaAccount:
    cash: float
    portfolio_value: float
    equity: float
    buying_power: float
    status: str


class AlpacaPaperClient:
    """
    Thin wrapper over Alpaca's REST API, pinned to the paper endpoint.

    Construction asserts:
      * base_url == ALPACA_PAPER_BASE_URL
      * Keys come from env (not arguments)
      * If anyone tries to flip to live, ALPACA_LIVE_GATE_CLEARED must be true
        AND confirm_live=True must be passed explicitly.
    """

    def __init__(self, confirm_live: bool = False):
        key_id = config.ALPACA_API_KEY_ID
        secret = config.ALPACA_API_SECRET_KEY
        if not key_id or not secret:
            raise RuntimeError(
                "Alpaca keys missing. Set ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY "
                "in the backend env. The system never accepts keys at runtime."
            )

        # Default: paper. Live requires BOTH env flag AND explicit confirm.
        if confirm_live and config.ALPACA_LIVE_GATE_CLEARED:
            # This branch is intentionally unreachable until §7 is cleared.
            # Even then, the operator must pass confirm_live=True and the env
            # var must be flipped. Anything else stays paper.
            self.base_url = "https://api.alpaca.markets"
            log.warning("Alpaca client constructed for LIVE — operator confirmed.")
        else:
            self.base_url = config.ALPACA_PAPER_BASE_URL

        # Belt-and-suspenders: assert we are pointed at paper unless live was
        # *both* env-cleared AND explicitly confirmed.
        if self.base_url != config.ALPACA_PAPER_BASE_URL:
            if not (confirm_live and config.ALPACA_LIVE_GATE_CLEARED):
                raise PaperGateViolation(
                    "Refusing to run: live endpoint requires both "
                    "ALPACA_LIVE_GATE_CLEARED=true AND confirm_live=True."
                )

        assert "paper-api.alpaca.markets" in self.base_url or (
            confirm_live and config.ALPACA_LIVE_GATE_CLEARED
        ), "Paper-first gate violated."

        self._headers = {
            "APCA-API-KEY-ID": key_id,
            "APCA-API-SECRET-KEY": secret,
        }

    # ---- low-level ----

    def _req(self, method: str, path: str, **kwargs):
        url = self.base_url.rstrip("/") + path
        r = requests.request(method, url, headers=self._headers, timeout=15, **kwargs)
        if r.status_code >= 400:
            log.error("Alpaca %s %s -> %s %s", method, path, r.status_code, r.text[:300])
            r.raise_for_status()
        return r.json() if r.text else {}

    # ---- account / positions ----

    def get_account(self) -> AlpacaAccount:
        d = self._req("GET", "/v2/account")
        return AlpacaAccount(
            cash=float(d.get("cash", 0)),
            portfolio_value=float(d.get("portfolio_value", 0)),
            equity=float(d.get("equity", 0)),
            buying_power=float(d.get("buying_power", 0)),
            status=d.get("status", "UNKNOWN"),
        )

    def list_positions(self) -> list[AlpacaPosition]:
        d = self._req("GET", "/v2/positions")
        out = []
        for p in d:
            out.append(AlpacaPosition(
                symbol=p["symbol"],
                qty=float(p["qty"]),
                avg_entry_price=float(p.get("avg_entry_price", 0)),
                market_value=float(p.get("market_value", 0)),
                unrealized_pl=float(p.get("unrealized_pl", 0)),
                side=p.get("side", "long"),
            ))
        return out

    # ---- market data (last trade) ----

    def last_price(self, symbol: str) -> Optional[float]:
        try:
            r = requests.get(
                f"{config.ALPACA_DATA_BASE_URL}/v2/stocks/{symbol}/trades/latest",
                headers=self._headers, timeout=10,
            )
            r.raise_for_status()
            return float(r.json()["trade"]["p"])
        except Exception as e:
            log.warning("last_price(%s) failed: %s", symbol, e)
            return None

    def avg_volume_30d(self, symbol: str) -> Optional[int]:
        """Rough liquidity check via 30-day daily bars."""
        try:
            r = requests.get(
                f"{config.ALPACA_DATA_BASE_URL}/v2/stocks/{symbol}/bars",
                headers=self._headers,
                params={"timeframe": "1Day", "limit": 30},
                timeout=10,
            )
            r.raise_for_status()
            bars = r.json().get("bars", [])
            if not bars:
                return None
            return int(sum(b["v"] for b in bars) / len(bars))
        except Exception as e:
            log.warning("avg_volume_30d(%s) failed: %s", symbol, e)
            return None

    # ---- orders ----

    def submit_market_order(self, symbol: str, qty: int, side: str) -> dict:
        # No leverage / margin / shorting / options (charter §4.6)
        assert side in ("buy", "sell"), f"Invalid side {side}; no shorting."
        assert qty > 0, "qty must be positive"
        payload = {
            "symbol": symbol,
            "qty": qty,
            "side": side,
            "type": "market",
            "time_in_force": "day",
        }
        log.info("Submitting %s %d %s", side, qty, symbol)
        return self._req("POST", "/v2/orders", json=payload)

    def close_position(self, symbol: str) -> dict:
        log.info("Closing position %s", symbol)
        return self._req("DELETE", f"/v2/positions/{symbol}")
