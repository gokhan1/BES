"""
Trend takibi (Donchian kirilim + iz suren stop) - Bitget USDT-FUTURES backtest

- Sadece `requests` kullanir. API anahtari GEREKMEZ (halka acik mum verisi).
- Gercek emir GONDERMEZ.

Fikir: Salinim stratejisinde fiyat bandin disina cikinca cogu zaman geri donmuyor,
devam ediyordu (islemlerin %62'si SL). Burada tersi: kirilimi TAKIP et.
Dusuk kazanma orani (%35-40) normal; kazananlar buyuk, kaybedenler kucuk olmali.

Kullanim:
    python trend_backtest.py --days 365 --gran 1H
    python trend_backtest.py --days 365 --gran 4H
    python trend_backtest.py --days 365 --offset-days 365 --gran 1H   # onceki yil (hic gorulmemis)
    python trend_backtest.py --synthetic                              # kod testi (sahte veri)
    python trend_backtest.py --symbols SOLUSDT SUIUSDT DOGEUSDT

Kurallar (kapanmis mumda sinyal, bir sonraki mumun acilisinda giris):
  LONG : kapanis, onceki N mumun en yuksegini asarsa
  SHORT: kapanis, onceki N mumun en dusugunu asarsa
  Stop : baslangic = sinyal kapanisi -/+ trail_atr * ATR
         sonra Chandelier: (girisden beri en yuksek) - trail_atr * ATR, sadece lehe doner
  Hedef: YOK. Kazanani stop vurana kadar tasi.
  Ayni mumda stop kontrolu, o mumun guncellemesinden ONCE yapilir (gelecek bilgisi yok).
"""
import argparse
import io
import math
import os
import random
import sys
import time

import requests

BASE = "https://api.bitget.com"
PRODUCT_TYPE = "USDT-FUTURES"
SYMBOLS = ["SOLUSDT", "XRPUSDT", "NEARUSDT", "TAOUSDT", "LTCUSDT", "ZECUSDT"]

GRAN_MS = {"5m": 5 * 60_000, "15m": 15 * 60_000, "30m": 30 * 60_000,
           "1H": 60 * 60_000, "4H": 4 * 60 * 60_000}

PARAMS = dict(
    donch_n=55,     # kirilim penceresi (mum sayisi) - SABIT, sonuca gore ayarlama
    atr_n=14,
    trail_atr=3.0,  # baslangic stop ve iz suren stop mesafesi (ATR cinsinden)
)

FEE = 0.0006    # taker, tek yon (%0.06) - Bitget'te hesabina gore kontrol et
SLIP = 0.0002   # tek yon slipaj tahmini (%0.02)
RISK = 0.005    # islem basina sermayenin %0.5'i riske edilir
MAX_LEV = 3
START_EQ = 1000.0
WARMUP = 100


# ----------------------------------------------------------------- veri
def fetch_candles(symbol, gran, days, offset_days=0):
    """Bitget halka acik mumlar. Doner: [(ts, o, h, l, c, v), ...] eskiden yeniye.
    offset_days: pencereyi bugunden bu kadar gun geriye kaydir."""
    end = int(time.time() * 1000) - offset_days * 86_400_000
    stop = end - days * 86_400_000
    out = {}
    while end > stop:
        r = requests.get(
            f"{BASE}/api/v2/mix/market/history-candles",
            params={"symbol": symbol, "productType": PRODUCT_TYPE,
                    "granularity": gran, "endTime": str(end), "limit": "200"},
            timeout=20,
        )
        r.raise_for_status()
        j = r.json()
        if j.get("code") != "00000":
            raise RuntimeError(f"{symbol}: {j}")
        rows = j.get("data") or []
        if not rows:
            break
        for x in rows:
            ts = int(x[0])
            out[ts] = (ts, float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[5]))
        oldest = min(int(x[0]) for x in rows)
        if oldest >= end:
            break
        end = oldest - 1
        time.sleep(0.12)
    return [out[k] for k in sorted(out) if stop <= k]


def synthetic_candles(n=6000, seed=1):
    """Kod testi icin sahte veri: rejim degistiren surukleme (trend) + gurultu."""
    rnd = random.Random(seed)
    price = 100.0
    t0 = 1_700_000_000_000
    out = []
    drift = 0.0
    for i in range(n):
        if i % 400 == 0:
            drift = rnd.choice([0.0, 0.0, 0.03, -0.03, 0.06, -0.06])
        o = price
        c = price + drift + rnd.gauss(0, 0.35)
        h = max(o, c) + abs(rnd.gauss(0, 0.15))
        l = min(o, c) - abs(rnd.gauss(0, 0.15))
        out.append((t0 + i * 3_600_000, o, h, l, c, 1.0))
        price = c
    return out


# ------------------------------------------------------------ gostergeler
def wilder(values, n):
    out = [None] * len(values)
    if len(values) < n:
        return out
    avg = sum(values[:n]) / n
    out[n - 1] = avg
    for i in range(n, len(values)):
        avg = (avg * (n - 1) + values[i]) / n
        out[i] = avg
    return out


def atr_series(candles, n):
    tr = [candles[0][2] - candles[0][3]]
    for i in range(1, len(candles)):
        _, _, h, l, _, _ = candles[i]
        pc = candles[i - 1][4]
        tr.append(max(h - l, abs(h - pc), abs(l - pc)))
    return wilder(tr, n)


# --------------------------------------------------------------- backtest
def backtest(symbol, candles, p):
    n = len(candles)
    atr = atr_series(candles, p["atr_n"])
    N, K = p["donch_n"], p["trail_atr"]
    trades = []
    i = max(WARMUP, N + 1)
    while i < n - 2:
        a = atr[i]
        if a is None or a <= 0:
            i += 1
            continue
        close = candles[i][4]
        hh = max(c[2] for c in candles[i - N:i])   # onceki N mumun en yuksegi (i dahil degil)
        ll = min(c[3] for c in candles[i - N:i])
        if close > hh:
            d = 1
        elif close < ll:
            d = -1
        else:
            i += 1
            continue
        o = candles[i + 1][1]
        stop = close - d * K * a
        # gap kontrolu: acilis zaten stopun ardindaysa atla
        if (d == 1 and o <= stop) or (d == -1 and o >= stop):
            i += 1
            continue
        entry = o * (1 + SLIP * d)
        init_stop = stop
        extreme = o   # girisden beri en yuksek (long) / en dusuk (short)
        exit_px, reason, j = None, None, n - 1
        for j in range(i + 1, n):
            _, o_j, h_j, l_j, c_j, _ = candles[j]
            # 1) stop kontrolu (onceki mumlarin guncel stopu ile)
            if d == 1 and l_j <= stop:
                exit_px = min(stop, o_j) * (1 - SLIP)
                reason = "SL" if stop == init_stop else "TRAIL"
                break
            if d == -1 and h_j >= stop:
                exit_px = max(stop, o_j) * (1 + SLIP)
                reason = "SL" if stop == init_stop else "TRAIL"
                break
            # 2) mum kapandiktan sonra iz suren stopu guncelle (sonraki mum icin)
            if d == 1:
                extreme = max(extreme, h_j)
            else:
                extreme = min(extreme, l_j)
            aj = atr[j]
            if aj:
                new_stop = extreme - d * K * aj
                stop = max(stop, new_stop) if d == 1 else min(stop, new_stop)
        if exit_px is None:
            exit_px, reason = candles[n - 1][4] * (1 - SLIP * d), "END"
            j = n - 1
        net = d * (exit_px - entry) / entry - 2 * FEE
        trades.append(dict(
            symbol=symbol, t0=candles[i + 1][0], t1=candles[j][0],
            side="long" if d == 1 else "short",
            entry=entry, exit=exit_px, reason=reason, net=net,
            sl_pct=abs(entry - init_stop) / entry, bars=j - i,
        ))
        i = j + 1
    return trades


# ----------------------------------------------------------------- rapor
def equity_stats(trades):
    eq, peak, max_dd = START_EQ, START_EQ, 0.0
    for t in sorted(trades, key=lambda x: x["t1"]):
        notional = min(eq * RISK / max(t["sl_pct"], 1e-6), eq * MAX_LEV)
        eq += notional * t["net"]
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak)
    return eq, max_dd


def summarize(title, trades):
    print(f"\n== {title} ==")
    if not trades:
        print("  islem yok")
        return
    wins = [t for t in trades if t["net"] > 0]
    losses = [t for t in trades if t["net"] <= 0]
    gp = sum(t["net"] for t in wins)
    gl = -sum(t["net"] for t in losses)
    pf = gp / gl if gl > 0 else float("inf")
    eq, dd = equity_stats(trades)
    reasons = {}
    for t in trades:
        reasons[t["reason"]] = reasons.get(t["reason"], 0) + 1
    avg_bars = sum(t["bars"] for t in trades) / len(trades)
    print(f"  islem: {len(trades)}   kazanma orani: {100 * len(wins) / len(trades):.1f}%   ort. sure: {avg_bars:.0f} mum")
    print(f"  ort. kazanc: {100 * gp / max(len(wins), 1):.2f}%   ort. kayip: {-100 * gl / max(len(losses), 1):.2f}%  (fiyat hareketi, komisyon dahil)")
    print(f"  profit factor: {pf:.2f}   cikis dagilimi: {reasons}")
    print(f"  sermaye: {START_EQ:.0f} -> {eq:.0f} ({100 * (eq / START_EQ - 1):+.1f}%)   max dusus: {100 * dd:.1f}%")


class Tee:
    def __init__(self, stream):
        self.stream, self.buf = stream, io.StringIO()

    def write(self, x):
        self.stream.write(x)
        self.buf.write(x)

    def flush(self):
        self.stream.flush()


def send_telegram(text):
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (token and chat):
        print("Telegram degiskenleri yok, gonderilmedi.", file=sys.stderr)
        return
    for k in range(0, len(text), 3800):
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": text[k:k + 3800]},
            timeout=20,
        )
        if not r.ok:
            print(f"Telegram hatasi: {r.status_code}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--offset-days", type=int, default=0,
                    help="pencereyi bugunden bu kadar gun geriye kaydir (onceki donem testi)")
    ap.add_argument("--gran", default="1H", choices=list(GRAN_MS))
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--symbols", nargs="*", default=SYMBOLS)
    ap.add_argument("--telegram", action="store_true")
    ap.add_argument("--hold", action="store_true")
    a = ap.parse_args()
    tee = Tee(sys.stdout)
    sys.stdout = tee

    print(f"TREND (Donchian {PARAMS['donch_n']}, iz suren stop {PARAMS['trail_atr']}xATR)  "
          f"gran={a.gran} days={a.days} offset={a.offset_days}")
    print(f"Semboller: {', '.join(a.symbols)}")

    all_trades = []
    for k, sym in enumerate(a.symbols):
        try:
            candles = (synthetic_candles(seed=k + 1) if a.synthetic
                       else fetch_candles(sym, a.gran, a.days, a.offset_days))
        except Exception as e:
            print(f"{sym}: veri alinamadi: {e}", file=sys.stderr)
            continue
        if len(candles) < WARMUP + 50:
            print(f"{sym}: yetersiz veri ({len(candles)} mum)", file=sys.stderr)
            continue
        tr = backtest(sym, candles, PARAMS)
        all_trades += tr
        summarize(f"{sym} ({len(candles)} mum)", tr)

    if not all_trades:
        print("\nHic islem uretilmedi.")
        finish(a, tee)
        return
    ts = sorted(t["t0"] for t in all_trades)
    split = ts[int(len(ts) * 0.7)]
    summarize("TUMU", all_trades)
    summarize("ILK %70 (gelistirme donemi)", [t for t in all_trades if t["t0"] < split])
    summarize("SON %30 (gorulmemis test)", [t for t in all_trades if t["t0"] >= split])

    srt = sorted(all_trades, key=lambda t: t["t0"])
    for k in range(3):
        part = srt[k * len(srt) // 3:(k + 1) * len(srt) // 3]
        summarize(f"DILIM {k + 1}/3", part)

    print("\nNot: Semboller ayni anda acik pozisyon tutabilir; sermaye simulasyonu bunu ayri modellemez.")
    print("Not: Parametreleri sonuca gore tekrar tekrar ayarlama (overfitting). Karar son %30'a gore verilmeli.")
    print("Not: Gecer notu: son %30 PF>1.15 VE 3 dilimin en az 2'sinde PF>1 VE >=100 islem.")
    finish(a, tee)


def finish(a, tee):
    sys.stdout = tee.stream
    if a.telegram:
        send_telegram("TREND BACKTEST\n" + tee.buf.getvalue())
    if a.hold:
        print("Bitti. --hold: bekleniyor (servisi Railway'den silebilirsin).")
        while True:
            time.sleep(3600)


if __name__ == "__main__":
    main()
