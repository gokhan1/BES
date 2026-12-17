import unittest
from unittest.mock import patch

from spot_bot import (
    build_command_reply,
    normalize_chat_id,
    poll_telegram_commands,
    tracked_position_value,
    trading_paused,
)


class SpotTelegramCommandTests(unittest.TestCase):
    def test_chat_id_normalizes_whitespace(self):
        self.assertEqual(normalize_chat_id(" 12345 "), "12345")

    @patch("spot_bot.get_telegram_updates")
    def test_commands_require_configured_private_chat_and_advance_offset(self, get_updates):
        get_updates.return_value = [
            {
                "update_id": 41,
                "message": {
                    "chat": {"id": 123, "type": "private"},
                    "from": {"id": 123},
                    "text": "/pause",
                },
            },
            {
                "update_id": 42,
                "message": {
                    "chat": {"id": 999, "type": "private"},
                    "from": {"id": 999},
                    "text": "/resume",
                },
            },
            {
                "update_id": 43,
                "message": {
                    "chat": {"id": 123, "type": "group"},
                    "from": {"id": 123},
                    "text": "/resume",
                },
            },
        ]
        state = {}

        commands = poll_telegram_commands("token", "123", state)

        self.assertEqual(commands, ["/pause"])
        self.assertTrue(trading_paused(state))
        self.assertEqual(state["_telegram_update_id"], 43)
        get_updates.assert_called_once_with("token", offset=None)

    @patch("spot_bot.get_telegram_updates")
    def test_saved_update_id_is_used_as_next_offset(self, get_updates):
        get_updates.return_value = []
        poll_telegram_commands("token", "123", {"_telegram_update_id": 50})
        get_updates.assert_called_once_with("token", offset=51)

    def test_status_and_positions_replies_include_bot_state_only(self):
        state = {
            "_bot_control": {"paused": True},
            "_telegram_update_id": 2,
            "BTCUSDT": {"qty": 0.001, "cost": 50000},
        }
        account = {
            "equity": 100,
            "effective_equity_usd": 100,
            "available": 40,
            "assets": [],
        }

        status = build_command_reply("/status", state, False, account=account)
        positions = build_command_reply("/positions", state, False, account=account)

        self.assertIn("CANLI", status)
        self.assertIn("duraklatildi", status)
        self.assertIn("BTCUSDT", positions)
        self.assertNotIn("_telegram_update_id", positions)
        self.assertEqual(tracked_position_value(state), 50)

    def test_resume_message_does_not_claim_an_order_was_submitted(self):
        reply = build_command_reply("/resume", {}, False)
        self.assertIn("yeniden etkin", reply)
        self.assertIn("yalnizca sinyal", reply)


if __name__ == "__main__":
    unittest.main()
