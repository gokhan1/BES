"""Railway futures servisi: main.py'nin tek seferlik akisini surekli dongude calistirir."""

import os
import threading
import time
import traceback
from datetime import datetime, timezone

from futures_telegram_commands import poll_forever as poll_telegram_commands
from main import main


DEFAULT_RUN_INTERVAL_SECONDS = 5 * 60
DEFAULT_REPORT_INTERVAL_SECONDS = 30 * 60


def interval_seconds(env_name, default):
    try:
        return max(60, int(os.getenv(env_name, default)))
    except (TypeError, ValueError):
        return default


def run_forever():
    run_interval = interval_seconds(
        "BES_FUTURES_RUN_INTERVAL_SECONDS", DEFAULT_RUN_INTERVAL_SECONDS
    )
    report_interval = interval_seconds(
        "BES_FUTURES_REPORT_INTERVAL_SECONDS", DEFAULT_REPORT_INTERVAL_SECONDS
    )
    print(
        f"Railway BES Futures service baslatildi: "
        f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} "
        f"| tur {run_interval}s | rapor {report_interval}s",
        flush=True,
    )
    if os.getenv("BES_FUTURES_COMMANDS", "1") == "1":
        threading.Thread(target=poll_telegram_commands, daemon=True).start()
    last_report_at = 0.0
    while True:
        send_report = time.monotonic() - last_report_at >= report_interval
        try:
            main(send_report=send_report)
            if send_report:
                last_report_at = time.monotonic()
        except Exception:
            traceback.print_exc()
        time.sleep(run_interval)


if __name__ == "__main__":
    run_forever()
