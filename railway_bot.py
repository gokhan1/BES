import os
import time
import traceback
from datetime import datetime, timezone

from spot_bot import main


DEFAULT_INTERVAL_SECONDS = 15 * 60


def interval_seconds():
    try:
        return max(60, int(os.getenv("BES_RUN_INTERVAL_SECONDS", DEFAULT_INTERVAL_SECONDS)))
    except ValueError:
        return DEFAULT_INTERVAL_SECONDS


def run_forever():
    interval = interval_seconds()
    print(
        f"Railway BES Spot service baslatildi: "
        f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} "
        f"| interval {interval}s",
        flush=True,
    )
    while True:
        try:
            main()
        except Exception:
            traceback.print_exc()
        time.sleep(interval)


if __name__ == "__main__":
    run_forever()
