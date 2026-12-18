import unittest
from strategy import analyze, completed_candles


class FuturesStrategyTests(unittest.TestCase):
    def test_incomplete_five_minute_candle_is_excluded(self):
        candles = [
            {"ts": 0},
            {"ts": 300_000},
            {"ts": 600_000},
        ]
        self.assertEqual(completed_candles(candles, 300_000, 899_999), candles[:2])

    def test_fast_strategy_detects_confirmed_uptrend(self):
        candles = [
            {
                "ts": index * 300_000,
                "open": 100 + index,
                "high": 101 + index,
                "low": 99 + index,
                "close": 100 + index,
                "volume": 100,
            }
            for index in range(60)
        ]
        result = analyze("BTCUSDT", candles)
        self.assertEqual(result["signal"], "long")
        self.assertIn("ema9", result)
        self.assertNotIn("ema200", result)


if __name__ == "__main__":
    unittest.main()
