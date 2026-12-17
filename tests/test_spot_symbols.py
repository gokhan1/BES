import unittest

from spot_symbols import DEFAULT_SPOT_SYMBOLS


class SpotSymbolsTests(unittest.TestCase):
    def test_default_list_has_50_unique_usdt_markets(self):
        self.assertEqual(len(DEFAULT_SPOT_SYMBOLS), 50)
        self.assertEqual(len(set(DEFAULT_SPOT_SYMBOLS)), 50)
        self.assertTrue(all(symbol.endswith("USDT") for symbol in DEFAULT_SPOT_SYMBOLS))
        self.assertTrue({"BTCUSDT", "ETHUSDT", "SOLUSDT"} <= set(DEFAULT_SPOT_SYMBOLS))


if __name__ == "__main__":
    unittest.main()
