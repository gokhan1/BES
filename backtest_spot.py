"""
BES Spot Bot backtest: yesil 15m girisi ve iz suren stopu simule eder.
"""

import os

from bitget_client import BitgetClient
from spot_symbols import DEFAULT_SPOT_SYMBOLS_CSV


client = BitgetClient("", "", "", dry_run=False)
SYMBOLS = [
    s.strip().upper()
    for s in os.getenv("BES_BT_SYMBOLS", DEFAULT_SPOT_SYMBOLS_CSV).split(",")
    if s.strip()
]
LIMIT = int(os.getenv("BES_BT_CANDLES", "2000"))
TRAILING_STOP_PCT = float(os.getenv("BES_BT_TRAILING_STOP_PCT", "0.01"))
FEE = 0.001


def fetch_candles(symbol, limit):
    out = []
    end_ms = None
    while len(out) < limit:
        params = {
            "category": "SPOT",
            "symbol": symbol,
            "interval": "15m",
            "limit": str(min(1000, limit - len(out))),
        }
        if end_ms:
            params["endTime"] = str(end_ms)
        try:
            rows = client._request("GET", "/api/v3/market/candles", params)
        except Exception:
            break
        if not isinstance(rows, list) or not rows:
            break
        batch = [
            {
                "ts": int(r[0]),
                "open": float(r[1]),
                "high": float(r[2]),
                "low": float(r[3]),
                "close": float(r[4]),
                "volume": float(r[5]),
            }
            for r in rows
        ]
        fresh = [c for c in batch if not out or c["ts"] < out[0]["ts"]]
        out = sorted(fresh + out, key=lambda c: c["ts"])
        if len(fresh) < 2:
            break
        end_ms = out[0]["ts"] - 1
    return out[-limit:]


def run_backtest(candles, trailing_stop_pct):
    closes = [c["close"] for c in candles]
    n = len(candles)
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    trades = []
    pos = None

    for i in range(1, n):
        c = candles[i]
        if pos:
            mark_equity = equity * c["close"] / pos["entry"]
            peak = max(peak, mark_equity)
            max_dd = max(max_dd, 1 - mark_equity / peak)
            exit_price = None
            if c["low"] <= pos["stop"]:
                exit_price = min(c["open"], pos["stop"])
            if exit_price is not None:
                net = (exit_price / pos["entry"] - 1) - 2 * FEE
                equity *= 1 + net
                trades.append(net)
                pos = None
                continue
            pos["highest"] = max(pos["highest"], c["high"])
            pos["stop"] = max(
                pos["stop"], pos["highest"] * (1 - trailing_stop_pct)
            )

        if pos is None and c["close"] > c["open"]:
            entry = c["close"]
            pos = {
                "entry": entry,
                "highest": entry,
                "stop": entry * (1 - trailing_stop_pct),
            }

        peak = max(peak, equity)
        max_dd = max(max_dd, 1 - equity / peak)

    bh = closes[-1] / closes[0] - 1 if n > 1 else 0.0
    return {
        "trades": trades,
        "equity": equity,
        "max_dd": max_dd,
        "buy_hold": bh,
    }


def summarize(symbol, result):
    trades = result["trades"]
    wins = [t for t in trades if t > 0]
    winrate = (len(wins) / len(trades) * 100) if trades else 0.0
    avg = sum(trades) / len(trades) if trades else 0.0
    print(
        f"{symbol} | "
        f"islem: {len(trades)} | kazanma: {winrate:.0f}% | "
        f"islem basi ort: {avg * 100:+.2f}% | "
        f"toplam: {(result['equity'] - 1) * 100:+.2f}% | "
        f"maxDD: {result['max_dd'] * 100:.2f}% | "
        f"buy&hold: {result['buy_hold'] * 100:+.2f}%"
    )


def main():
    print(
        f"Backtest: son {LIMIT} adet 15m mum | "
        f"iz suren stop %{TRAILING_STOP_PCT * 100:.1f} | "
        f"ucret gidis-donus %{FEE * 200:.1f}"
    )
    for symbol in SYMBOLS:
        try:
            candles = fetch_candles(symbol, LIMIT)
            if len(candles) < 300:
                raise RuntimeError(f"yetersiz veri ({len(candles)} mum)")
            result = run_backtest(candles, TRAILING_STOP_PCT)
            summarize(symbol, result)
        except Exception as e:
            print(f"{symbol}: HATA - {e}")


if __name__ == "__main__":
    main()
