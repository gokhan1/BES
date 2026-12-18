import unittest

from trader import manage_symbol


class DryRunClient:
    dry_run = True

    def __init__(self):
        self.orders = []
        self.trailing_orders = []
        self.trailing_placements = []
        self.cancelled_trailing_orders = []

    def get_positions(self, category):
        return []

    def get_contracts(self, symbol, category):
        return {
            "size_multiplier": 0.001,
            "min_trade_num": 0.001,
            "min_order_amount": 5.0,
            "volume_place": 3,
            "price_place": 1,
            "price_multiplier": 0.2,
        }

    def account_summary(self, category):
        return {"equity": 1000.0, "available": 1000.0}

    def place_order(self, symbol, category, side, trade_side, size, sl=None, tp=None):
        self.orders.append({"side": side, "trade_side": trade_side, "size": size, "sl": sl, "tp": tp})

    def get_trailing_orders(self, symbol, category):
        return self.trailing_orders

    def place_trailing_stop(self, symbol, category, side, size, activation_price, trailing_ratio):
        self.trailing_placements.append({
            "side": side,
            "size": size,
            "activation_price": activation_price,
            "trailing_ratio": trailing_ratio,
        })

    def cancel_strategy_order(self, order_id):
        self.cancelled_trailing_orders.append(order_id)


class TraderV3PriceStepTests(unittest.TestCase):
    def test_long_stop_rounds_down_and_target_rounds_up_to_tick(self):
        client = DryRunClient()
        manage_symbol(client, "BTCUSDT", "USDT-FUTURES", {
            "price": 100.0, "atr": 1.0, "signal": "long", "score": 2,
        })
        self.assertEqual(client.orders[0]["sl"], 98.4)
        self.assertEqual(client.orders[0]["tp"], 102.6)

    def test_short_stop_rounds_up_and_target_rounds_down_to_tick(self):
        client = DryRunClient()
        manage_symbol(client, "BTCUSDT", "USDT-FUTURES", {
            "price": 100.0, "atr": 1.0, "signal": "short", "score": -2,
        })
        self.assertEqual(client.orders[0]["sl"], 101.6)
        self.assertEqual(client.orders[0]["tp"], 97.4)

    def test_position_uses_five_usdt_margin_at_twenty_five_x(self):
        client = DryRunClient()
        actions = manage_symbol(client, "BTCUSDT", "USDT-FUTURES", {
            "price": 100.0, "atr": 1.0, "signal": "long", "score": 2,
        })
        self.assertEqual(client.orders[0]["size"], 1.25)
        self.assertIn("teminat 5.00 USDT", actions[0])

    def test_skips_opening_without_five_usdt_available_margin(self):
        client = DryRunClient()
        client.account_summary = lambda category: {"equity": 1000.0, "available": 4.99}
        actions = manage_symbol(client, "BTCUSDT", "USDT-FUTURES", {
            "price": 100.0, "atr": 1.0, "signal": "long", "score": 2,
        })
        self.assertEqual(client.orders, [])
        self.assertIn("teminat icin yetersiz", actions[0])

    def test_skips_new_position_when_total_margin_limit_is_exceeded(self):
        client = DryRunClient()
        positions = [
            {
                "symbol": "ETHUSDT",
                "side": "long",
                "size": 0.11,
                "mark_price": 1000.0,
                "entry": 1000.0,
                "leverage": "10",
            }
        ]
        actions = manage_symbol(client, "BTCUSDT", "USDT-FUTURES", {
            "price": 100.0, "atr": 1.0, "signal": "long", "score": 2,
        }, positions=positions)
        self.assertEqual(client.orders, [])
        self.assertIn("teminat limiti dolu", actions[0])

    def test_opening_places_one_percent_native_trailing_stop(self):
        client = DryRunClient()
        manage_symbol(client, "BTCUSDT", "USDT-FUTURES", {
            "price": 100.0, "atr": 1.0, "signal": "long", "score": 2,
        })
        self.assertEqual(client.trailing_placements, [{
            "side": "sell",
            "size": 1.25,
            "activation_price": 100.0,
            "trailing_ratio": 0.01,
        }])

    def test_existing_position_is_protected_when_trailing_order_is_missing(self):
        client = DryRunClient()
        position = {
            "symbol": "BTCUSDT",
            "side": "short",
            "size": 0.01,
            "entry": 100.0,
            "mark_price": 100.0,
            "available": 0.01,
            "unrealized_pnl": 0.0,
            "leverage": "25",
        }
        actions = manage_symbol(client, "BTCUSDT", "USDT-FUTURES", {
            "price": 100.0, "atr": 1.0, "signal": "hold", "score": 0,
        }, positions=[position])

        self.assertEqual(client.trailing_placements[0]["side"], "buy")
        self.assertEqual(client.trailing_placements[0]["activation_price"], 100.0)
        self.assertIn("iz suren stop etkinlestirildi", actions[0])

    def test_existing_matching_trailing_stop_is_not_duplicated(self):
        client = DryRunClient()
        client.trailing_orders = [{
            "orderId": "trail-1",
            "type": "trailing_stop",
            "side": "sell",
            "posSide": "long",
            "qty": "0.01",
            "trailingStopParams": {
                "activationPrice": "100",
                "trailType": "ratio",
                "trailVariance": "0.01",
            },
        }]
        position = {
            "symbol": "BTCUSDT",
            "side": "long",
            "size": 0.01,
            "entry": 100.0,
            "mark_price": 100.0,
            "available": 0.01,
            "unrealized_pnl": 0.0,
            "leverage": "25",
        }
        manage_symbol(client, "BTCUSDT", "USDT-FUTURES", {
            "price": 100.0, "atr": 1.0, "signal": "hold", "score": 0,
        }, positions=[position])
        self.assertEqual(client.trailing_placements, [])

    def test_failed_trailing_stop_replacement_keeps_existing_protection(self):
        client = DryRunClient()
        client.trailing_orders = [{
            "orderId": "trail-old",
            "type": "trailing_stop",
            "side": "sell",
            "posSide": "long",
            "qty": "0.02",
        }]

        def reject_replacement(*args, **kwargs):
            raise RuntimeError("exchange rejected replacement")

        client.place_trailing_stop = reject_replacement
        position = {
            "symbol": "BTCUSDT",
            "side": "long",
            "size": 0.01,
            "entry": 100.0,
            "mark_price": 100.0,
            "available": 0.01,
            "unrealized_pnl": 0.0,
            "leverage": "25",
        }

        with self.assertRaisesRegex(RuntimeError, "exchange rejected replacement"):
            manage_symbol(client, "BTCUSDT", "USDT-FUTURES", {
                "price": 100.0, "atr": 1.0, "signal": "hold", "score": 0,
            }, positions=[position])
        self.assertEqual(client.cancelled_trailing_orders, [])

    def test_reversal_cancels_trailing_order_and_closes_position(self):
        client = DryRunClient()
        client.trailing_orders = [{
            "orderId": "trail-1",
            "type": "trailing_stop",
            "side": "sell",
            "posSide": "long",
            "qty": "0.01",
        }]
        position = {
            "symbol": "BTCUSDT",
            "side": "long",
            "size": 0.01,
            "entry": 100.0,
            "mark_price": 100.0,
            "available": 0.01,
            "unrealized_pnl": 0.0,
            "leverage": "25",
        }

        manage_symbol(client, "BTCUSDT", "USDT-FUTURES", {
            "price": 100.0, "atr": 1.0, "signal": "short", "score": -2,
        }, positions=[position])

        self.assertEqual(client.cancelled_trailing_orders, ["trail-1"])
        self.assertEqual(client.orders[0]["trade_side"], "close")

    def test_failed_trailing_stop_placement_closes_new_position(self):
        client = DryRunClient()

        def fail_trailing_stop(*args, **kwargs):
            raise RuntimeError("exchange rejected trailing stop")

        client.place_trailing_stop = fail_trailing_stop
        with self.assertRaisesRegex(RuntimeError, "newly opened position was closed"):
            manage_symbol(client, "BTCUSDT", "USDT-FUTURES", {
                "price": 100.0, "atr": 1.0, "signal": "long", "score": 2,
            })
        self.assertEqual(
            [order["trade_side"] for order in client.orders],
            ["open", "close"],
        )


if __name__ == "__main__":
    unittest.main()
