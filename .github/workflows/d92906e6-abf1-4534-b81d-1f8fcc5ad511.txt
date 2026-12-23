import unittest

from paper_backtest import Candle, backtest, ema_series


class PaperBacktestTests(unittest.TestCase):
    def test_ema_keeps_original_indexes(self):
        self.assertEqual(ema_series([1, 2, 3, 4], 3), [None, None, 2.0, 3.0])

    def test_flat_market_has_no_trades(self):
        candles = [
            Candle(
                ts=str(i),
                open=100,
                high=101,
                low=99,
                close=100,
                volume=10,
            )
            for i in range(230)
        ]
        result = backtest(candles)
        self.assertEqual(result["trades"], 0)
        self.assertEqual(result["final_balance"], 10_000)


if __name__ == "__main__":
    unittest.main()
