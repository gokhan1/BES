"""Yalnızca Bitget herkese açık mum verisi. Emir/hesap API'si yok."""
import json
import time
from urllib.request import urlopen
from urllib.parse import urlencode
import pandas as pd

BAR = 900_000
URL = "https://api.bitget.com/api/v2/mix/market/history-candles"

def fetch(symbol, days, end):
    start = end - days * 86_400_000
    cursor, rows = end, {}
    while cursor > start:
        params = urlencode(dict(symbol=symbol, productType="USDT-FUTURES",
                                granularity="15m", endTime=cursor, limit=200))
        for attempt in range(4):
            try:
                with urlopen(URL + "?" + params, timeout=30) as r:
                    payload = json.load(r)
                if payload.get("code") != "00000" or not payload.get("data"):
                    raise RuntimeError(f"{symbol}: veri alınamadı: {payload}")
                break
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
        data = payload["data"]
        oldest = min(int(row[0]) for row in data)
        if oldest >= cursor:
            raise RuntimeError(f"{symbol}: sayfalama ilerlemiyor")
        for row in data:
            ts = int(row[0])
            if start <= ts < end and ts + BAR <= end:
                rows[ts] = [float(v) for v in row[1:6]]
        cursor = oldest
        time.sleep(.15)
    idx = pd.to_datetime(sorted(rows), unit="ms", utc=True)
    d = pd.DataFrame([rows[t] for t in sorted(rows)], index=idx,
                     columns=["open", "high", "low", "close", "volume"])
    expected = pd.date_range(pd.to_datetime(start, unit="ms", utc=True),
                             periods=days*96, freq="15min")
    if not d.index.equals(expected):
        raise RuntimeError(f"{symbol}: eksik/bozuk mum: {len(d)}/{len(expected)}")
    if not ((d.low > 0) & (d.high >= d[["open","close","low"]].max(axis=1)) &
            (d.low <= d[["open","close"]].min(axis=1)) & (d.volume >= 0)).all():
        raise RuntimeError(f"{symbol}: OHLCV tutarsız")
    return d
