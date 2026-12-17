"""BES Spot stratejisi: RSI + Bollinger dip alma (long-only)."""

from strategy import bollinger, ema, rsi


def analyze_spot(candles, trend_filter=False):
    closes = [c["close"] for c in candles]
    price = closes[-1]
    r = rsi(closes)
    upper, mid, lower = bollinger(closes)
    buy = r < 30 and price < lower
    if trend_filter:
        buy = buy and len(closes) >= 200 and ema(closes, 50) > ema(closes, 200)
    return {
        "price": price,
        "rsi": r,
        "bb_lower": lower,
        "bb_upper": upper,
        "buy": buy,
    }
