import unittest

from report import build_report, parse_spot_avg_costs


class ReportTests(unittest.TestCase):
    def base_report(self):
        return {
            "time": "2026-12-15 02:00 UTC",
            "account": {
                "equity": 100.0,
                "available": 0.0,
                "effective_equity_usd": 0.0,
                "unrealized_pnl": 8.0,
                "assets": [
                    {"coin": "BTC", "balance": 0.02, "usd_value": 1200.0, "available": 0.02},
                    {"coin": "ETH", "balance": 0.5, "usd_value": 1500.0, "available": 0.5},
                ],
            },
            "symbols": [{
                "symbol": "BTCUSDT", "signal": "hold", "score": 0,
                "price": 60000, "rsi": 50, "notes": "test", "actions": [],
            }],
        }

    def test_report_includes_open_pnl_daily_realized_and_spot_cost_pnl(self):
        report = self.base_report()
        report.update({
            "positions": [
                {
                    "symbol": "BTCUSDT", "side": "long", "size": 0.01,
                    "entry": 60000.0, "mark_price": 61000.0,
                    "unrealized_pnl": 10.0, "profit_rate": 0.02,
                },
                {
                    "symbol": "ETHUSDT", "side": "short", "size": 0.2,
                    "entry": 3000.0, "mark_price": 2990.0,
                    "unrealized_pnl": -2.0, "profit_rate": -0.01,
                },
            ],
            "realized_pnl_today": {"net_pnl": -4.25, "closed_positions": 2},
            "spot_avg_costs": {"BTC": 50000.0},
        })

        text = build_report(report)

        self.assertIn("Açık futures PnL toplamı: +8.00 USDT", text)
        self.assertIn("BTCUSDT LONG 0.01 @ 60000 | mark 61000 | PnL +10.00 USDT", text)
        self.assertIn("ETHUSDT SHORT 0.2 @ 3000 | mark 2990 | PnL -2.00 USDT", text)
        self.assertIn("Bugün kapanan futures net PnL: -4.25 USDT (2 pozisyon; ücret/funding dahil)", text)
        self.assertIn("Spot/UTA coin varlıkları: yaklaşık 2700.00 USD", text)
        self.assertIn("BTC: 0.02 ≈ 1200.00 USD | Spot PnL +200.00 USD", text)
        self.assertIn("ETH: 0.5 ≈ 1500.00 USD | Spot PnL için maliyet girilmedi", text)

    def test_empty_positions_show_zero_total_and_no_open_positions(self):
        report = self.base_report()
        report["positions"] = []
        text = build_report(report)
        self.assertIn("Açık futures PnL toplamı: +0.00 USDT", text)
        self.assertIn("Açık futures pozisyonu yok.", text)

    def test_position_snapshot_failure_does_not_claim_zero_open_pnl(self):
        report = self.base_report()
        report["positions_error"] = "API timeout"
        text = build_report(report)
        self.assertIn("Açık futures PnL toplamı: alınamadı", text)
        self.assertIn("Açık futures pozisyonları alınamadı: API timeout", text)
        self.assertNotIn("Açık futures PnL toplamı: +0.00", text)

    def test_cost_parser_normalizes_symbols_and_rejects_invalid_json(self):
        self.assertEqual(parse_spot_avg_costs('{"btc": 50000, "ETH": "2500"}'), {
            "BTC": 50000.0, "ETH": 2500.0,
        })
        self.assertEqual(parse_spot_avg_costs(""), {})
        with self.assertRaisesRegex(ValueError, "JSON"):
            parse_spot_avg_costs("not-json")
        with self.assertRaisesRegex(ValueError, "nesne"):
            parse_spot_avg_costs("[1, 2]")


if __name__ == "__main__":
    unittest.main()
