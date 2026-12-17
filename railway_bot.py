import os
import time
import traceback
from datetime import datetime, timezone

from spot_bot import main


DEFAULT_SCAN_INTERVAL_SECONDS = 15 * 60
DEFAULT_POSITION_CHECK_INTERVAL_SECONDS = 60
REPORT_INTERVAL_SECONDS = 15 * 60


def interval_seconds(has_open_positions=False):
    env_name = (
        "BES_POSITION_CHECK_INTERVAL_SECONDS"
        if has_open_positions
        else "BES_RUN_INTERVAL_SECONDS"
    )
    default = (
        DEFAULT_POSITION_CHECK_INTERVAL_SECONDS
        if has_open_positions
        else DEFAULT_SCAN_INTERVAL_SECONDS
    )
    try:
        return max(60, int(os.getenv(env_name, default)))
    except ValueError:
        return default


def run_forever():
    print(
        f"Railway BES Spot service baslatildi: "
        f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} "
        f"| tarama {interval_seconds()}s "
        f"| pozisyon takibi {interval_seconds(True)}s",
        flush=True,
    )
    last_report_at = 0.0
    while True:
        send_report = time.monotonic() - last_report_at >= REPORT_INTERVAL_SECONDS
        try:
            has_open_positions = main(send_report=send_report)
            if send_report:
                last_report_at = time.monotonic()
        except Exception:
            traceback.print_exc()
            has_open_positions = True
        time.sleep(interval_seconds(has_open_positions))


if __name__ == "__main__":
    run_forever()
