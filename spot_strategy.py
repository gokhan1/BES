"""BES Spot stratejisi: guncel 15m mum yesilken long giris."""


def analyze_spot(candles):
    candle = candles[-1]
    opening = float(candle["open"])
    price = float(candle["close"])
    return {
        "ts": int(candle["ts"]) if "ts" in candle else None,
        "price": price,
        "open": opening,
        "high": float(candle.get("high", price)),
        "buy": price > opening,
    }
