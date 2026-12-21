"""Trend botu + geriye donuk test.
  python strateji.py         -> gecmis veride test (emir gondermez, anahtar istemez)
  python strateji.py canli   -> Binance DEMO hesapta bot (tek yonlu / one-way mod)
Canli mod icin ortam degiskenleri: BINANCE_API_KEY, BINANCE_API_SECRET
"""
import datetime
import os
import sys
import time

import ccxt
import pandas as pd

SYMBOL = 'BTC/USDT:USDT'
TIMEFRAME = '15m'
RISK_PERCENT = 0.01   # işlem başına hedef risk
LEVERAGE = 5          # pozisyon büyüklüğü tavanı
ATR_MULT = 1.5
BREAKOUT = 1          # kırılım için bakılan mum sayısı (1 = orijinal davranış, 20 = Donchian)
POLL_SECONDS = 30


def log(msg):
    print(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def connect():
    ex = ccxt.binance({
        'apiKey': os.environ['BINANCE_API_KEY'],
        'secret': os.environ['BINANCE_API_SECRET'],
        'enableRateLimit': True,
        'options': {'defaultType': 'future'},
    })
    ex.enable_demo_trading(True)  # sanal para
    ex.load_markets()
    ex.set_leverage(LEVERAGE, SYMBOL)
    return ex


def indicators(df):
    df['EMA50'] = df['close'].ewm(span=50, adjust=False).mean()
    df['EMA200'] = df['close'].ewm(span=200, adjust=False).mean()
    prev = df['close'].shift()
    tr = pd.concat([df['high'] - df['low'], (df['high'] - prev).abs(),
                    (df['low'] - prev).abs()], axis=1).max(axis=1)
    df['ATR'] = tr.rolling(14).mean()
    delta = df['close'].diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    df['RSI'] = 100 - 100 / (1 + gain / loss)
    df['VOL_MA'] = df['volume'].rolling(20).mean()
    df['HH'] = df['high'].shift().rolling(BREAKOUT).max()
    df['LL'] = df['low'].shift().rolling(BREAKOUT).min()
    return df


def signal(c):
    volume_ok = c['volume'] > c['VOL_MA'] * 1.5
    if volume_ok and c['close'] > c['EMA50'] > c['EMA200'] and c['close'] > c['HH'] and c['RSI'] < 70:
        return 'long'
    if volume_ok and c['close'] < c['EMA50'] < c['EMA200'] and c['close'] < c['LL'] and c['RSI'] > 30:
        return 'short'
    return None


def stop_level(c, side):
    offset = ATR_MULT * c['ATR']
    return float(c['EMA50'] - offset if side == 'long' else c['EMA50'] + offset)


def get_position(ex):
    for p in ex.fetch_positions([SYMBOL]):
        if p['symbol'] == SYMBOL and float(p['contracts'] or 0) > 0:
            return p
    return None


def get_stops(ex):
    return ex.fetch_open_orders(SYMBOL, params={'trigger': True})


def cancel_stops(ex, orders):
    for o in orders:
        ex.cancel_order(o['id'], SYMBOL, params={'trigger': True})


def place_stop(ex, side, amount, price):
    exit_side = 'sell' if side == 'long' else 'buy'
    price = float(ex.price_to_precision(SYMBOL, price))
    ex.create_order(SYMBOL, 'market', exit_side, amount, None,
                    {'stopLossPrice': price, 'reduceOnly': True})
    log(f"Stop borsaya girildi: {price}")


def close_position(ex, pos):
    exit_side = 'sell' if pos['side'] == 'long' else 'buy'
    ex.create_order(SYMBOL, 'market', exit_side, float(pos['contracts']), None, {'reduceOnly': True})
    log(f"{pos['side'].upper()} kapatıldı")


def manage(ex, pos, candle, price):
    """Stop yoksa koyar, lehe ilerlediyse taşır. Stop asla geriye çekilmez."""
    side = pos['side']
    old = get_stops(ex)
    levels = [float(o['triggerPrice']) for o in old]
    target = stop_level(candle, side)
    best = max if side == 'long' else min
    target = best(levels + [target])

    crossed = price <= target if side == 'long' else price >= target
    if crossed:
        close_position(ex, pos)
        cancel_stops(ex, old)
        return

    target = float(ex.price_to_precision(SYMBOL, target))
    if levels and target == best(levels):
        return
    place_stop(ex, side, float(pos['contracts']), target)  # önce yenisi
    cancel_stops(ex, old)                                  # sonra eskisi


def enter(ex, side, candle, price):
    stop = stop_level(candle, side)
    distance = price - stop if side == 'long' else stop - price
    if distance <= 0:
        return
    free = float(ex.fetch_balance()['USDT']['free'])
    # %95: komisyon ve fiyat kayması için pay
    size = min(free * RISK_PERCENT / distance, free * LEVERAGE * 0.95 / price)
    try:
        size = float(ex.amount_to_precision(SYMBOL, size))
    except ccxt.InvalidOrder:
        size = 0
    minimum = ex.market(SYMBOL)['limits']
    if size < (minimum['amount']['min'] or 0) or size * price < (minimum['cost']['min'] or 0) or size <= 0:
        log("Bakiye minimum emir için yetersiz, işlem atlandı")
        return

    ex.create_order(SYMBOL, 'market', 'buy' if side == 'long' else 'sell', size)
    log(f"{side.upper()} açıldı, miktar {size}")
    try:
        place_stop(ex, side, size, stop)
    except Exception as e:
        log(f"Stop girilemedi ({e}), pozisyon kapatılıyor")
        close_position(ex, {'side': side, 'contracts': size})


def step(ex, last_candle):
    rows = ex.fetch_ohlcv(SYMBOL, TIMEFRAME, limit=500)
    price = float(rows[-1][4])
    df = indicators(pd.DataFrame(rows[:-1], columns=['time', 'open', 'high', 'low', 'close', 'volume']))
    candle = df.iloc[-1]  # son KAPANMIŞ mum

    pos = get_position(ex)
    if pos:
        manage(ex, pos, candle, price)
        return candle['time']  # aynı mumda tekrar giriş yapma

    cancel_stops(ex, get_stops(ex))  # pozisyonsuz kalan eski stoplar
    if candle['time'] != last_candle:
        side = signal(candle)
        if side:
            enter(ex, side, candle, price)
    return candle['time']


def main():
    ex = connect()
    log(f"Bot başladı: {SYMBOL} {TIMEFRAME}")
    last_candle = None
    while True:
        try:
            last_candle = step(ex, last_candle)
        except Exception as e:
            log(f"HATA: {type(e).__name__}: {e}")
        time.sleep(POLL_SECONDS)


# ---------------- GERIYE DONUK TEST ----------------
DAYS = 180
START_CASH = 1000.0
FEE = 0.0006    # islem yonu basina; kendi oranini yaz
SLIP = 0.0002


def fetch(symbol):
    import ccxt
    ex = ccxt.bitget({"enableRateLimit": True, "options": {"defaultType": "swap"}})
    step = 15 * 60 * 1000
    now = ex.milliseconds()
    since, rows = now - DAYS * 86400000, []
    while since < now:
        end = min(since + 200 * step, now)
        rows += ex.fetch_ohlcv(symbol, "15m", since=since, limit=200, params={"until": end})
        since = end
    df = pd.DataFrame(rows, columns=["t", "open", "high", "low", "close", "volume"])
    df = df.drop_duplicates("t").sort_values("t")
    df.index = pd.to_datetime(df.pop("t"), unit="ms")
    df = df[df.index + pd.Timedelta("15min") <= pd.to_datetime(now, unit="ms")]
    if len(df) < DAYS * 96 * 0.95:
        raise RuntimeError(f"{symbol}: eksik veri ({len(df)} mum)")
    return df


def backtest(d):
    cash, pos, pending, trades, curve = START_CASH, None, None, [], []
    for i, r in enumerate(d.to_dict("records")):
        t = d.index[i]
        if pending:                      # sinyalden sonraki mumun acilisi
            side, stop = pending
            entry = r["open"] * (1 + side * SLIP)
            dist = side * (entry - stop)
            if dist > 0:
                qty = min(cash * RISK_PERCENT / dist, cash * LEVERAGE * 0.95 / entry)
                pos = (side, entry, stop, qty)
            pending = None
        if pos:
            side, entry, stop, qty = pos
            px = None
            if (r["low"] <= stop) if side == 1 else (r["high"] >= stop):
                px = min(r["open"], stop) if side == 1 else max(r["open"], stop)
            else:                        # mum kapandi: stopu yalnizca lehe tasi
                new = stop_level(r, "long" if side == 1 else "short")
                stop = max(stop, new) if side == 1 else min(stop, new)
                if side * (r["close"] - stop) <= 0:
                    px = r["close"]
                pos = (side, entry, stop, qty)
            if px is not None:
                px *= 1 - side * SLIP
                pnl = side * (px - entry) * qty - FEE * qty * (entry + px)
                cash += pnl
                trades.append((t, "long" if side == 1 else "short", entry, px, pnl))
                pos = None
        elif i >= 800:                   # EMA200 isinma suresi
            s = signal(r)
            if s:
                pending = (1 if s == "long" else -1, stop_level(r, s))
        curve.append(cash + (pos[0] * (r["close"] - pos[1]) * pos[3] if pos else 0))
    cols = ["zaman", "yon", "giris", "cikis", "kar"]
    return pd.DataFrame(trades, columns=cols), pd.Series(curve, index=d.index)


def pf(g):
    loss = -g.kar[g.kar < 0].sum()
    return g.kar[g.kar > 0].sum() / loss if loss > 0 else float("nan")


def verdict(t, start, end):
    """Gecme kurali: son %30 PF>1.15, 3 dilimin 2'sinde PF>1, en az 100 islem."""
    last = pf(t[t.zaman >= start + (end - start) * 0.7])
    cut = [start + (end - start) * i / 3 for i in range(3)] + [end + pd.Timedelta("1s")]
    parts = [pf(t[(t.zaman >= a) & (t.zaman < b)]) for a, b in zip(cut, cut[1:])]
    ok = last > 1.15 and sum(x > 1 for x in parts) >= 2 and len(t) >= 100
    print(f"\n== TOPLAM ==\nIslem: {len(t)}  PF: {pf(t):.2f}  Son %30 PF: {last:.2f}")
    print("Dilim PF:", ", ".join(f"{x:.2f}" for x in parts))
    print("SONUC:", "GECTI" if ok else "KALDI")


def run_test():
    d = indicators(fetch(SYMBOL))
    t, eq = backtest(d)
    t.to_csv(f"islemler_{SYMBOL.split('/')[0]}.csv", index=False)
    dd = (eq / eq.cummax() - 1).min() * 100
    wins = 100 * (t.kar > 0).mean() if len(t) else 0
    print(f"== {SYMBOL} {TIMEFRAME}, {DAYS} gun ==")
    print(f"Son bakiye: {eq.iloc[-1]:.2f}  En buyuk dusus: {dd:.1f}%  Kazanma: {wins:.0f}%")
    verdict(t, d.index[800], d.index[-1])


if __name__ == "__main__":
    main() if "canli" in sys.argv[1:] else run_test()
