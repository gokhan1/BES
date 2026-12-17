import unittest

from spot_strategy import analyze_spot


class SpotStrategyTests(unittest.TestCase):
    def test_oversold_below_bollinger_lower_band_is_buy(self):
        candles = [
            {"close": 100}
            for _ in range(30)
        ]
        candles.extend({"close": 80} for _ in range(9))
        candles.append({"close": 60})
        result = analyze_spot(candles)
        self.assertLess(result["rsi"], 30)
        self.assertLess(result["price"], result["bb_lower"])
        self.assertTrue(result["buy"])

    def test_trend_filter_requires_enough_candles(self):
        candles = [{"close": 100 - i * 0.1} for i in range(40)]
        result = analyze_spot(candles, trend_filter=True)
        self.assertFalse(result["buy"])


if __name__ == "__main__":
    unittest.main()
