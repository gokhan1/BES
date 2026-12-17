import unittest

from backtest_spot import run_backtest


class SpotBacktestTests(unittest.TestCase):
    def test_initial_one_percent_stop_exits_a_losing_position(self):
        candles = [
            {"open": 100, "high": 100, "low": 100, "close": 100},
            {"open": 100, "high": 101, "low": 100, "close": 100.5},
            {"open": 100.5, "high": 101, "low": 98, "close": 99},
        ]
        result = run_backtest(candles, 0.01)
        self.assertEqual(len(result["trades"]), 1)
        self.assertLess(result["trades"][0], -0.01)

    def test_trailing_stop_exits_after_price_reverses_from_a_new_high(self):
        candles = [
            {"open": 100, "high": 100, "low": 100, "close": 100},
            {"open": 100, "high": 101, "low": 100, "close": 101},
            {"open": 101, "high": 110, "low": 100.5, "close": 108},
            {"open": 109, "high": 109, "low": 108.5, "close": 109},
        ]
        result = run_backtest(candles, 0.01)
        self.assertEqual(len(result["trades"]), 1)
        self.assertGreater(result["trades"][0], 0)


if __name__ == "__main__":
    unittest.main()
