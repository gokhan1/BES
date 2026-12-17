import unittest

from spot_strategy import analyze_spot


class SpotStrategyTests(unittest.TestCase):
    def test_current_green_candle_is_buy_signal(self):
        candles = [{"open": 100, "high": 102, "close": 101}]
        result = analyze_spot(candles)
        self.assertTrue(result["buy"])
        self.assertEqual(result["price"], 101)
        self.assertEqual(result["high"], 102)

    def test_current_red_candle_is_not_buy_signal(self):
        candles = [{"open": 100, "high": 101, "close": 99}]
        result = analyze_spot(candles)
        self.assertFalse(result["buy"])


if __name__ == "__main__":
    unittest.main()
