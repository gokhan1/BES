import unittest

from spot_bot import (
    account_capital_usd,
    open_position_limit_usd,
    remaining_allocation_usd,
    select_trade_amount,
    symbols_to_monitor,
    tracked_position_value,
    update_trailing_stop,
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

    def test_only_open_symbols_are_monitored_while_a_position_exists(self):
        state = {
            "BTCUSDT": {"qty": 0.001, "cost": 50000},
            "_bot_control": {"paused": False},
        }
        self.assertEqual(
            symbols_to_monitor(state, ["BTCUSDT", "ETHUSDT"]),
            ["BTCUSDT"],
        )

    def test_all_configured_symbols_are_scanned_when_flat(self):
        self.assertEqual(
            symbols_to_monitor({}, ["BTCUSDT", "ETHUSDT"]),
            ["BTCUSDT", "ETHUSDT"],
        )

    def test_trade_sizing_uses_five_usdt_between_five_and_ten(self):
        self.assertEqual(select_trade_amount(7, 7), 5)

    def test_trade_sizing_uses_ten_usdt_when_available(self):
        self.assertEqual(select_trade_amount(10, 10), 10)

    def test_trade_sizing_waits_below_five_usdt(self):
        self.assertIsNone(select_trade_amount(4.99, 20))

    def test_trade_sizing_obeys_remaining_allocation_and_exchange_minimum(self):
        self.assertEqual(select_trade_amount(20, 8), 5)
        self.assertIsNone(select_trade_amount(20, 8, min_order_amount=6))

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

    def test_trailing_stop_starts_one_percent_below_entry(self):
        position = {"cost": 100}
        stop = update_trailing_stop(position, 100, 100, 0.01)
        self.assertAlmostEqual(stop, 99)

    def test_trailing_stop_only_moves_up_with_new_high(self):
        position = {"cost": 100}
        update_trailing_stop(position, 100, 100, 0.01)
        stop = update_trailing_stop(position, 102, 103, 0.01)
        self.assertAlmostEqual(stop, 101.97)
        self.assertEqual(position["highest_price"], 103)

    def test_trailing_stop_does_not_move_down_after_price_reversal(self):
        position = {"cost": 100}
        update_trailing_stop(position, 103, 103, 0.01)
        stop = update_trailing_stop(position, 101.5, 101.5, 0.01)
        self.assertAlmostEqual(stop, 101.97)


if __name__ == "__main__":
    unittest.main()
