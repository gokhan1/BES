import unittest

from spot_bot import (
    account_capital_usd,
    open_position_limit_usd,
    reconcile_position_quantity,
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

    def test_all_configured_symbols_are_scanned_while_positions_are_open(self):
        state = {
            "BTCUSDT": {"qty": 0.001, "cost": 50000},
            "_bot_control": {"paused": False},
        }
        self.assertEqual(
            symbols_to_monitor(state, ["BTCUSDT", "ETHUSDT"]),
            ["BTCUSDT", "ETHUSDT"],
        )

    def test_all_configured_symbols_are_scanned_when_flat(self):
        self.assertEqual(
            symbols_to_monitor({}, ["BTCUSDT", "ETHUSDT"]),
            ["BTCUSDT", "ETHUSDT"],
        )

    def test_manual_full_sale_clears_legacy_position_with_zero_balance(self):
        position = {"qty": 0.001, "cost": 50000}
        self.assertEqual(reconcile_position_quantity(position, 0, 8), 0)

    def test_manual_full_sale_preserves_unrelated_preexisting_coin_balance(self):
        position = {
            "qty": 0.001,
            "cost": 50000,
            "base_balance_baseline": 0.02,
        }
        self.assertEqual(reconcile_position_quantity(position, 0.02, 8), 0)

    def test_partial_manual_sale_reconciles_tracked_quantity_to_exchange_balance(self):
        position = {
            "qty": 0.001,
            "cost": 50000,
            "base_balance_baseline": 0.02,
        }
        self.assertEqual(
            reconcile_position_quantity(position, 0.0204, 8),
            0.0004,
        )

    def test_exchange_balance_reconciliation_does_not_inflate_bot_position(self):
        position = {
            "qty": 0.001,
            "cost": 50000,
            "base_balance_baseline": 0.02,
        }
        self.assertEqual(
            reconcile_position_quantity(position, 0.03, 8),
            0.001,
        )

    def test_low_capital_uses_five_usdt_when_coin_quantity_is_at_least_point_zero_five(self):
        self.assertEqual(
            select_trade_amount(40, 10, 40, price=50, symbol="SOLUSDT"),
            5,
        )

    def test_low_capital_skips_coin_below_point_zero_five_quantity(self):
        self.assertIsNone(
            select_trade_amount(40, 10, 40, price=101, symbol="BTCUSDT")
        )

    def test_btc_and_eth_are_only_excluded_above_fifty_usdt(self):
        self.assertEqual(
            select_trade_amount(50, 5, 50, price=100, symbol="BTCUSDT"),
            5,
        )
        self.assertIsNone(
            select_trade_amount(50.01, 50.01, 12.5025, price=10, symbol="ETHUSDT")
        )

    def test_high_capital_uses_five_usdt_per_trade_and_skips_btc_eth(self):
        self.assertEqual(
            select_trade_amount(100, 100, 25, price=10, symbol="SOLUSDT"),
            5,
        )
        self.assertIsNone(
            select_trade_amount(100, 100, 25, price=50000, symbol="BTCUSDT")
        )
        self.assertIsNone(
            select_trade_amount(100, 100, 25, price=2000, symbol="ETHUSDT")
        )

    def test_high_capital_still_requires_point_zero_five_coin_below_500(self):
        self.assertIsNone(
            select_trade_amount(200, 200, 50, price=101, symbol="SOLUSDT")
        )
        self.assertEqual(
            select_trade_amount(200, 200, 50, price=100, symbol="SOLUSDT"),
            5,
        )

    def test_500_capital_removes_coin_quantity_floor(self):
        self.assertEqual(
            select_trade_amount(500, 125, 125, price=5000, symbol="SOLUSDT"),
            5,
        )

    def test_each_five_usdt_order_obeys_available_funds_and_position_limit(self):
        self.assertEqual(
            select_trade_amount(100, 20, 8, price=10, symbol="SOLUSDT"),
            5,
        )
        self.assertIsNone(
            select_trade_amount(100, 4.99, 25, price=10, symbol="SOLUSDT")
        )

    def test_multiple_five_usdt_positions_stop_at_twenty_five_percent_budget(self):
        available = 100
        allocation_remaining = 25
        order_amounts = []
        while amount := select_trade_amount(
            100, available, allocation_remaining, price=50, symbol="SOLUSDT"
        ):
            order_amounts.append(amount)
            available -= amount
            allocation_remaining -= amount
        self.assertEqual(order_amounts, [5, 5, 5, 5, 5])
        self.assertEqual(sum(order_amounts), 25)

    def test_exchange_minimum_can_raise_order_above_five_usdt(self):
        self.assertEqual(
            select_trade_amount(
                40, 10, 40, min_order_amount=6, price=50, symbol="SOLUSDT"
            ),
            6,
        )
        self.assertIsNone(
            select_trade_amount(
                40, 10, 40, min_order_amount=11, price=50, symbol="SOLUSDT"
            )
        )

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
