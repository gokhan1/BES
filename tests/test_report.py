import unittest
from unittest.mock import patch

from report import (
    build_report,
    get_telegram_updates,
    parse_spot_avg_costs,
    send_telegram,
    set_telegram_commands,
)


class FakeTelegramResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self.data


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

    def test_report_marks_dry_run_as_non_executing(self):
        report = self.base_report()
        report["dry_run"] = True
        self.assertIn("Futures emir modu: DRY-RUN (emir gönderilmedi)", build_report(report))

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

    @patch("report.requests.get")
    def test_get_telegram_updates_uses_offset_and_message_filter(self, get):
        get.return_value = FakeTelegramResponse({"ok": True, "result": []})
        self.assertEqual(get_telegram_updates("token", offset=42), [])
        args, kwargs = get.call_args
        self.assertTrue(args[0].endswith("/getUpdates"))
        self.assertEqual(kwargs["params"]["offset"], 42)
        self.assertEqual(kwargs["params"]["allowed_updates"], '["message"]')

    @patch("report.requests.post")
    def test_send_telegram_splits_long_reports(self, post):
        post.return_value = FakeTelegramResponse({"ok": True})
        send_telegram("token", "chat", "x" * 4100)
        self.assertEqual(post.call_count, 2)
        chunks = [call.kwargs["data"]["text"] for call in post.call_args_list]
        self.assertEqual([len(chunk) for chunk in chunks], [4000, 100])
        self.assertEqual("".join(chunks), "x" * 4100)

    @patch("report.requests.post")
    def test_set_telegram_commands_registers_private_chat_menu(self, post):
        post.return_value = FakeTelegramResponse({"ok": True})
        set_telegram_commands("token")
        args, kwargs = post.call_args
        self.assertTrue(args[0].endswith("/setMyCommands"))
        self.assertEqual(kwargs["json"]["scope"]["type"], "all_private_chats")
        self.assertEqual(
            [item["command"] for item in kwargs["json"]["commands"]],
            ["help", "status", "balance", "positions", "pause", "resume"],
        )


if __name__ == "__main__":
    unittest.main()
