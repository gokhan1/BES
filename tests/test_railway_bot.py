import os
import unittest
from unittest.mock import patch

from railway_bot import interval_seconds


class RailwayBotTests(unittest.TestCase):
    def test_flat_scan_defaults_to_15_minutes(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(interval_seconds(), 900)

    def test_open_position_defaults_to_one_minute_checks(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(interval_seconds(has_open_positions=True), 60)

    def test_scan_interval_is_not_shorter_than_one_minute(self):
        with patch.dict(os.environ, {"BES_RUN_INTERVAL_SECONDS": "10"}, clear=True):
            self.assertEqual(interval_seconds(), 60)

    def test_open_position_interval_is_not_shorter_than_one_minute(self):
        with patch.dict(
            os.environ,
            {"BES_POSITION_CHECK_INTERVAL_SECONDS": "10"},
            clear=True,
        ):
            self.assertEqual(interval_seconds(has_open_positions=True), 60)

    def test_invalid_scan_interval_uses_default(self):
        with patch.dict(os.environ, {"BES_RUN_INTERVAL_SECONDS": "invalid"}, clear=True):
            self.assertEqual(interval_seconds(), 900)


if __name__ == "__main__":
    unittest.main()
