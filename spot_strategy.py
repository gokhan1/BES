"""BES Spot stratejisi: 15m kapanmis mumlarda bilesik momentum skoru [0, 1]."""

import os
from statistics import mean


BUY_SCORE_THRESHOLD = float(os.getenv("BES_SPOT_BUY_SCORE", "0.50"))
RSI_CEILING = float(os.getenv("BES_SPOT_RSI_CEILING", "75"))
if not 0 < BUY_SCORE_THRESHOLD <= 1:
    raise ValueError("BES_SPOT_BUY_SCORE must be between 0 and 1.")
if not 50 <= RSI_CEILING <= 100:
    raise ValueError("BES_SPOT_RSI_CEILING must be between 50 and 100.")


def ema(values, period):
    k = 2 / (period + 1)
    e = mean(values[:period])
    for v in values[period:]:
        e = v * k + e * (1 - k)
    return e


def ema_series(values, period):
    out = []
    k = 2 / (period + 1)
    e = mean(values[:period])
    for i, v in enumerate(values):
        if i >= period:
            e = v * k + e * (1 - k)
        out.append(e)
    return out


def rsi(closes, period=14):
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0))
        losses.append(max(-d, 0))
    ag = mean(gains[:period])
    al = mean(losses[:period])
    for g, l in zip(gains[period:], losses[period:]):
        ag = (ag * (period - 1) + g) / period
        al = (al * (period - 1) + l) / period
    if al == 0:
        return 100.0
    return 100 - 100 / (1 + ag / al)


def macd_hist(closes, fast=12, slow=26, signal_period=9):
    e_fast = ema_series(closes, fast)
    e_slow = ema_series(closes, slow)
    line = [a - b for a, b in zip(e_fast, e_slow)]
    signal = ema(line[-100:], signal_period)
    return line[-1] - signal


def bollinger_mid(closes, period=20):
    return mean(closes[-period:])


def atr(candles, period=14):
    trs = []
    for i in range(1, len(candles)):
        h, l, pc = candles[i]["high"], candles[i]["low"], candles[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if not trs:
        return 0.0
    return mean(trs[-period:])


def analyze_spot(candles):
    """Kapanmis 15m mumlardan bilesik skor uretir.

    Son mum (henuz kapanmamis olabilir) sinyal hesabina katilmaz; yalnizca
    islem icin guncel fiyat olarak kullanilir. Donen sozluk spot_bot.py'nin
    bekledigi alanlari (ts, price, open, high, buy) korur.
    """
    if len(candles) < 60:
        raise ValueError("yetersiz kapanmis mum verisi")
    completed = candles[:-1]
    closes = [c["close"] for c in completed]
    last_completed = completed[-1]
    price = float(candles[-1]["close"])

    ema9 = ema(closes, 9)
    ema21 = ema(closes, 21)
    ema50 = ema(closes, 50)
    r = rsi(closes, 14)
    hist = macd_hist(closes)
    bb_mid = bollinger_mid(closes)
    a = atr(completed)
    vol_now = last_completed["volume"]
    vol_avg = mean([c["volume"] for c in completed[-21:-1]])

    score = 0.0
    notes = []

    # 1) Trend: EMA dizilimi, agirlik 0.35
    if ema9 > ema21 > ema50:
        score += 0.35
        notes.append("EMA dizilimi yukselis (9>21>50)")
    elif ema9 > ema21:
        score += 0.15
        notes.append("EMA9>EMA21 zayif yukselis")
    else:
        notes.append("EMA dizilimi yatay/dusus")

    # 2) MACD histogram momentumu, agirlik 0.25 (ATR ile normalize)
    hist_norm = hist / (a * price + 1e-9) * 100
    score += max(-0.25, min(0.25, hist_norm * 0.05))
    notes.append(f"MACD hist {hist:.6g}")

    # 3) RSI momentum bandi, agirlik 0.15
    if 50 <= r <= RSI_CEILING:
        score += 0.15
        notes.append(f"RSI {r:.1f} momentum bandinda")
    elif r < 50:
        notes.append(f"RSI {r:.1f} zayif momentum")
    else:
        notes.append(f"RSI {r:.1f} asiri yuklu")

    # 4) Bollinger orta cizgisi, agirlik 0.10
    if price > bb_mid:
        score += 0.10
        notes.append("Fiyat Bollinger orta cizgisinin ustunde")

    # 5) Hacim teyidi, agirlik 0.10
    if vol_avg > 0 and vol_now > vol_avg * 1.3 and score > 0:
        score += 0.10
        notes.append(f"Hacim ortalamanin {vol_now / vol_avg:.1f} kati")

    score = max(0.0, min(1.0, score))
    buy = score >= BUY_SCORE_THRESHOLD and r <= RSI_CEILING
    return {
        "ts": int(last_completed["ts"]),
        "price": price,
        "open": float(last_completed["open"]),
        "high": float(last_completed["high"]),
        "buy": buy,
        "score": round(score, 2),
        "rsi": round(r, 1),
        "notes": "; ".join(notes),
    }
