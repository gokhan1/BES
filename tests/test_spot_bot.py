import unittest

from spot_bot import (
    account_capital_usd,
    open_position_limit_usd,
    remaining_allocation_usd,
    tracked_position_value,
)


class SpotBotRiskLimitTests(unittest.TestCase):
    def test_account_capital_uses_highest_total_equity_measure(self):
        account = {
            "equity": 40,
            "effective_equity_usd": 45,
            "assets": [{"usd_value": 50}, {"usd_value": 3}],
        }
        self.assertEqual(account_capital_usd(account), 53)

    def test_tracked_position_value_sums_open_cost_basis(self):
        state = {
            "BTCUSDT": {"qty": 0.0001, "cost": 50000},
            "ETHUSDT": {"qty": 0.01, "cost": 2000},
        }
        self.assertEqual(tracked_position_value(state), 25)

    def test_empty_state_has_no_allocated_position_value(self):
        self.assertEqual(tracked_position_value({}), 0)

    def test_remaining_open_position_budget_is_full_capital_at_50_usd_or_less(self):
        account = {"equity": 100, "effective_equity_usd": 100, "assets": []}
        state = {"BTCUSDT": {"qty": 0.0002, "cost": 50000}}
        self.assertEqual(open_position_limit_usd({"equity": 50, "assets": []}), 50)
        self.assertEqual(open_position_limit_usd({"equity": 20, "assets": []}), 20)
        self.assertEqual(open_position_limit_usd({"equity": 49, "assets": []}), 49)

    def test_remaining_open_position_budget_is_25_percent_above_50_usd(self):
        account = {"equity": 100, "effective_equity_usd": 100, "assets": []}
        state = {"BTCUSDT": {"qty": 0.0002, "cost": 50000}}
        self.assertEqual(open_position_limit_usd(account), 25)
        self.assertEqual(remaining_allocation_usd(account, state), 15)


if __name__ == "__main__":
    unittest.main()
