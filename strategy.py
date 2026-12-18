"""5 dakikalik hizli trend stratejisi: EMA, RSI, MACD, Bollinger ve hacim."""
from statistics import mean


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


def macd(closes, fast=6, slow=13, signal_period=5):
    e12 = ema_series(closes, fast)
    e26 = ema_series(closes, slow)
    line = [a - b for a, b in zip(e12, e26)]
    signal = ema_series(line[-100:], signal_period)[-1]
    hist = line[-1] - signal
    return line[-1], signal, hist


def bollinger(closes, period=20, mult=2):
    window = closes[-period:]
    m = mean(window)
    sd = (sum((x - m) ** 2 for x in window) / period) ** 0.5
    return m + mult * sd, m, m - mult * sd


def atr(candles, period=14):
    trs = []
    for i in range(1, len(candles)):
        h, l, pc = candles[i]["high"], candles[i]["low"], candles[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return mean(trs[-period:])


def completed_candles(candles, interval_ms, now_ms):
    return [
        candle for candle in candles
        if candle["ts"] + interval_ms <= now_ms
    ]


def analyze(symbol, candles):
    closes = [c["close"] for c in candles]
    last = closes[-1]
    price = last
    ema9 = ema(closes, 9)
    ema21 = ema(closes, 21)
    ema50 = ema(closes, 50)
    r = rsi(closes, 7)
    _, _, m_hist = macd(closes)
    _, bb_mid, _ = bollinger(closes)
    a = atr(candles)
    vol_now = candles[-1]["volume"]
    vol_avg = mean([c["volume"] for c in candles[-21:-1]])

    # ---- bilesik skor [-1, +1] ----
    score = 0.0
    notes = []
    # 1) Trend (EMA dizilimi) agirlik 0.35
    if ema9 > ema21 > ema50:
        score += 0.35
        notes.append("EMA dizilimi yukseliş (9>21>50)")
    elif ema9 < ema21 < ema50:
        score -= 0.35
        notes.append("EMA dizilimi düşüş (9<21<50)")
    elif ema9 > ema21:
        score += 0.15
        notes.append("EMA9>EMA21 zayif yukseliş")
    elif ema9 < ema21:
        score -= 0.15
        notes.append("EMA9<EMA21 zayif düşüş")

    # 2) MACD momentum agirlik 0.25
    hist_norm = m_hist / (a * price + 1e-9) * 100
    score += max(-0.25, min(0.25, hist_norm * 0.05))
    notes.append(f"MACD hist {m_hist:.4f}")

    # 3) RSI momentum teyidi agirlik 0.15
    if r >= 55:
        score += 0.15
        notes.append(f"RSI {r:.1f} pozitif momentum")
    elif r <= 45:
        score -= 0.15
        notes.append(f"RSI {r:.1f} negatif momentum")

    # 4) Bollinger orta cizgisi trend teyidi agirlik 0.10
    if price > bb_mid:
        score += 0.10
        notes.append("Fiyat Bollinger orta cizgisinin ustunde")
    elif price < bb_mid:
        score -= 0.10
        notes.append("Fiyat Bollinger orta cizgisinin altinda")

    # 5) Hacim teyidi agirlik 0.10
    if vol_avg > 0 and vol_now > vol_avg * 1.3:
        score += 0.10 if score > 0 else -0.10
        notes.append(f"Hacim ortalamanin {vol_now / vol_avg:.1f} kati")
    score = max(-1.0, min(1.0, score))
    signal = "hold"
    if score >= 0.55:
        signal = "long"
    elif score <= -0.55:
        signal = "short"
    return {
        "symbol": symbol,
        "price": round(price, 6),
        "ema9": round(ema9, 6), "ema21": round(ema21, 6), "ema50": round(ema50, 6),
        "rsi": round(r, 1),
        "macd_hist": round(m_hist, 6),
        "atr": a,
        "signal": signal,
        "score": round(score, 2),
        "notes": "; ".join(notes),
    }
