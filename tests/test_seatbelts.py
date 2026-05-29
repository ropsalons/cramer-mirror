"""
Seatbelt tests — verifies the charter §4 guardrails actually trip.
Run from the project root:
    PYTHONPATH=. python -m pytest -q tests/test_seatbelts.py
or as a plain script:
    PYTHONPATH=. python tests/test_seatbelts.py
"""

from __future__ import annotations

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

# Inject the required env BEFORE importing backend modules.
os.environ.setdefault("ALPACA_API_KEY_ID", "TEST_PAPER_ID")
os.environ.setdefault("ALPACA_API_SECRET_KEY", "TEST_PAPER_SECRET")
os.environ.setdefault("ALPACA_LIVE_GATE_CLEARED", "false")

# Make `backend` importable from project root.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend import config
from backend.alpaca_client import AlpacaPaperClient, PaperGateViolation, AlpacaAccount
from backend.strategy import evaluate_seatbelts


class PaperGateTests(unittest.TestCase):
    def test_default_is_paper(self):
        c = AlpacaPaperClient()
        self.assertIn("paper-api.alpaca.markets", c.base_url,
                      "Default endpoint must be the Alpaca paper endpoint.")

    def test_live_gate_blocks_without_env_and_confirm(self):
        # confirm_live=True alone is not enough — env flag must also be set.
        c = AlpacaPaperClient(confirm_live=True)
        self.assertIn("paper-api.alpaca.markets", c.base_url,
                      "Without ALPACA_LIVE_GATE_CLEARED=true, confirm_live must be ignored.")

    def test_missing_keys_raise(self):
        with patch.object(config, "ALPACA_API_KEY_ID", None):
            with self.assertRaises(RuntimeError):
                AlpacaPaperClient()

    def test_live_path_only_when_both_true(self):
        with patch.object(config, "ALPACA_LIVE_GATE_CLEARED", True):
            c = AlpacaPaperClient(confirm_live=True)
            self.assertEqual(c.base_url, "https://api.alpaca.markets")
        # And just env flip alone — still paper:
        with patch.object(config, "ALPACA_LIVE_GATE_CLEARED", True):
            c2 = AlpacaPaperClient(confirm_live=False)
            self.assertIn("paper-api.alpaca.markets", c2.base_url)


class KillSwitchTests(unittest.TestCase):
    def _acct(self, value):
        return AlpacaAccount(cash=value, portfolio_value=value, equity=value,
                             buying_power=value, status="ACTIVE")

    def test_kill_switch_trips_at_15pct_drawdown(self):
        # 15% drawdown from 25,000 → 21,250
        sb = evaluate_seatbelts(self._acct(21_249), trades_today=0, baseline_usd=25_000)
        self.assertTrue(sb.kill_switch_tripped, "Kill switch must trip at -15% drawdown.")
        self.assertIn("KILL SWITCH", sb.reason)

    def test_kill_switch_not_tripped_above_15pct(self):
        sb = evaluate_seatbelts(self._acct(22_000), trades_today=0, baseline_usd=25_000)
        self.assertFalse(sb.kill_switch_tripped)

    def test_trade_cap_enforced(self):
        sb = evaluate_seatbelts(self._acct(25_000), trades_today=5, baseline_usd=25_000)
        self.assertIn("Trade cap", sb.reason)

    def test_daily_loss_trips(self):
        # -5% of 25k = -1,250
        sb = evaluate_seatbelts(self._acct(25_000), trades_today=0,
                                baseline_usd=25_000, open_pnl_today=-1_500)
        self.assertTrue(sb.daily_loss_tripped, "Daily-loss limit must trip at -5%.")


class StrategyBlocksBuysOnKillSwitch(unittest.TestCase):
    def test_buys_skipped_when_kill_switch_up(self):
        from backend.strategy import decide
        from backend.alpaca_client import AlpacaAccount, AlpacaPosition

        client = MagicMock()
        # Account is below the 15% drawdown floor → kill switch trips.
        client.get_account.return_value = AlpacaAccount(
            cash=20_000, portfolio_value=20_000, equity=20_000,
            buying_power=20_000, status="ACTIVE")
        client.list_positions.return_value = []
        client.last_price.return_value = 100.0
        client.avg_volume_30d.return_value = 1_000_000

        aggregated = {
            "AAPL": {"net_score": 0.9, "direction": "BUY", "signals": [
                type("S", (), {"source": "cramer_mentions"})()
            ]}
        }
        trades, skipped, sb = decide(client, aggregated, trades_today=0, baseline_usd=25_000)
        self.assertTrue(sb.kill_switch_tripped)
        self.assertEqual(len(trades), 0, "No buys allowed when kill switch is tripped.")
        self.assertTrue(any(s["ticker"] == "AAPL" for s in skipped))


class LiquidityFloorBlocksSubFiveDollars(unittest.TestCase):
    def test_sub_five_dollar_blocked(self):
        from backend.strategy import decide
        from backend.alpaca_client import AlpacaAccount

        client = MagicMock()
        client.get_account.return_value = AlpacaAccount(
            cash=25_000, portfolio_value=25_000, equity=25_000,
            buying_power=25_000, status="ACTIVE")
        client.list_positions.return_value = []
        client.last_price.return_value = 3.50          # below the $5 floor
        client.avg_volume_30d.return_value = 5_000_000

        aggregated = {
            "PENNY": {"net_score": 0.9, "direction": "BUY", "signals": [
                type("S", (), {"source": "cramer_mentions"})()
            ]}
        }
        trades, skipped, _ = decide(client, aggregated, trades_today=0)
        self.assertEqual(len(trades), 0, "Sub-$5 names must be blocked by the liquidity floor.")
        self.assertTrue(any("below" in s["reason"] for s in skipped))


if __name__ == "__main__":
    unittest.main(verbosity=2)
