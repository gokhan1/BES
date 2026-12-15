"""Kapsamli teknik analiz: EMA, RSI, MACD, Bollinger, ATR, hacim -> skor."""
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


def macd(closes):
    e12 = ema_series(closes, 12)
    e26 = ema_series(closes, 26)
    line = [a - b for a, b in zip(e12, e26)]
    signal = ema_series(line[-100:], 9)[-1]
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


def analyze(symbol, candles):
    closes = [c["close"] for c in candles]
    last = closes[-1]
    price = last
    ema20 = ema(closes, 20)
    ema50 = ema(closes, 50)
    ema200 = ema(closes, 200)
    r = rsi(closes)
    m_line, m_signal, m_hist = macd(closes)
    bb_up, bb_mid, bb_dn = bollinger(closes)
    a = atr(candles)
    vol_now = candles[-1]["volume"]
    vol_avg = mean([c["volume"] for c in candles[-21:-1]])

    # ---- bilesik skor [-1, +1] ----
    score = 0.0
    notes = []
    # 1) Trend (EMA dizilimi) agirlik 0.35
    if ema20 > ema50 > ema200:
        score += 0.35
        notes.append("EMA dizilimi yukseliş (20>50>200)")
    elif ema20 < ema50 < ema200:
        score -= 0.35
        notes.append("EMA dizilimi düşüş (20<50<200)")
    elif ema20 > ema50:
        score += 0.15
        notes.append("EMA20>EMA50 zayif yukseliş")
    elif ema20 < ema50:
        score -= 0.15
        notes.append("EMA20<EMA50 zayif düşüş")

    # 2) MACD momentum agirlik 0.25
    hist_norm = m_hist / (a * price + 1e-9) * 100
    score += max(-0.25, min(0.25, hist_norm * 0.05))
    notes.append(f"MACD hist {m_hist:.4f}")

    # 3) RSI agirlik 0.20
    if r < 30:
        score += 0.20
        notes.append(f"RSI {r:.1f} asiri satim")
    elif r > 70:
        score -= 0.20
        notes.append(f"RSI {r:.1f} asiri alim")
    elif 45 <= r <= 65:
        score += 0.08
        notes.append(f"RSI {r:.1f} momentum guclu")
    elif 35 <= r < 55:
        score -= 0.08
        notes.append(f"RSI {r:.1f} momentum zayif")

    # 4) Bollinger konumu agirlik 0.10
    bb_width = bb_up - bb_dn
    pos = (price - bb_dn) / (bb_width + 1e-9)
    if pos < 0.1:
        score += 0.10
        notes.append("Bollinger alt banda yakin")
    elif pos > 0.9:
        score -= 0.10
        notes.append("Bollinger ust banda yakin")

    # 5) Hacim teyidi agirlik 0.10
    if vol_now > vol_avg * 1.3:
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
        "ema20": round(ema20, 6), "ema50": round(ema50, 6), "ema200": round(ema200, 6),
        "rsi": round(r, 1),
        "macd_hist": round(m_hist, 6),
        "atr": a,
        "signal": signal,
        "score": round(score, 2),
        "notes": "; ".join(notes),
    }
