import os
import unittest
from unittest.mock import patch

from railway_bot import interval_seconds


class RailwayBotTests(unittest.TestCase):
    def test_interval_defaults_to_15_minutes(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(interval_seconds(), 900)

    def test_interval_is_not_shorter_than_one_minute(self):
        with patch.dict(os.environ, {"BES_RUN_INTERVAL_SECONDS": "10"}, clear=True):
            self.assertEqual(interval_seconds(), 60)

    def test_invalid_interval_uses_default(self):
        with patch.dict(os.environ, {"BES_RUN_INTERVAL_SECONDS": "invalid"}, clear=True):
            self.assertEqual(interval_seconds(), 900)


if __name__ == "__main__":
    unittest.main()
