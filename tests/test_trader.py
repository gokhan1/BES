import unittest

from trader import manage_symbol


class DryRunClient:
    dry_run = True

    def __init__(self):
        self.orders = []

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
        return {"equity": 1000.0}

    def place_order(self, symbol, category, side, trade_side, size, sl=None, tp=None):
        self.orders.append({"side": side, "trade_side": trade_side, "size": size, "sl": sl, "tp": tp})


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


if __name__ == "__main__":
    unittest.main()
