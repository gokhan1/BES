"""
Salinim (range / ortalamaya donus) stratejisi - Bitget USDT-FUTURES backtest

- Sadece `requests` kullanir. API anahtari GEREKMEZ (halka acik mum verisi).
- Gercek emir GONDERMEZ.

Kullanim:
    python osc_backtest.py                              # 90 gun, 15m, varsayilan semboller
    python osc_backtest.py --days 365 --gran 1H
    python osc_backtest.py --days 365 --gran 1H --htf   # + 4H trend filtresi
    python osc_backtest.py --days 365 --gran 4H
    python osc_backtest.py --symbols SOLUSDT ZECUSDT    # sembol listesini degistir
    python osc_backtest.py --synthetic                  # internet yok / kod testi (sahte veri)

Railway'de (ayri bir servis olarak):
    python osc_backtest.py --telegram --hold

Strateji (kapanmis mumda sinyal, bir sonraki mumun acilisinda giris):
  LONG : kapanis < alt Bollinger bandi VE RSI < rsi_lo VE ADX < adx_max (yatay piyasa)
  SHORT: kapanis > ust Bollinger bandi VE RSI > rsi_hi VE ADX < adx_max
  Hedef (TP) : Bollinger orta bandi (SMA20)
  Stop  (SL) : giris -/+ sl_atr * ATR
  Zaman stopu: max_bars mum icinde hedefe gitmezse kapat
  Filtre     : TP mesafesi min_tp_pct'den kucukse islem yok (komisyon yer)
  --htf      : 4H ADX > htf_adx_max ise (4H'de trend varsa) islem acma.
               Sadece KAPANMIS 4H mumlar kullanilir (gelecek bilgisi yok).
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

HTF_MS = 4 * 60 * 60_000
GRAN_MS = {
    "5m": 5 * 60_000,
    "15m": 15 * 60_000,
    "30m": 30 * 60_000,
    "1H": 60 * 60_000,
    "4H": HTF_MS,
}

PARAMS = dict(
    bb_n=20, bb_k=2.0,
    rsi_n=14, rsi_lo=30, rsi_hi=70,
    adx_n=14, adx_max=22,
    atr_n=14, sl_atr=1.5,
    min_tp_pct=0.004,   # %0.4: komisyon + slipaj sonrasi anlamli olsun
    max_bars=24,
    use_htf=False,      # --htf ile acilir
    htf_adx_max=25,     # 4H ADX bu degerin ustundeyse islem yok (SABIT, sonuca gore ayarlama)
)

FEE = 0.0006    # taker, tek yon (%0.06) - Bitget'te hesabina gore kontrol et
SLIP = 0.0002   # tek yon slipaj tahmini (%0.02)
RISK = 0.005    # islem basina sermayenin %0.5'i riske edilir
MAX_LEV = 3     # pozisyon buyuklugu ust siniri (kaldirac)
START_EQ = 1000.0
WARMUP = 100


# ----------------------------------------------------------------- veri
def fetch_candles(symbol, gran, days):
    """Bitget halka acik mumlar. Doner: [(ts, o, h, l, c, v), ...] eskiden yeniye."""
    end = int(time.time() * 1000)
    stop = end - days * 86_400_000
    out = {}
    while end > stop:
        r = requests.get(
            f"{BASE}/api/v2/mix/market/history-candles",
            params={
                "symbol": symbol,
                "productType": PRODUCT_TYPE,
                "granularity": gran,
                "endTime": str(end),
                "limit": "200",
            },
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
    candles = [out[k] for k in sorted(out) if k >= stop]
    return candles


def synthetic_candles(n=6000, seed=1):
    """Kod testi icin sahte veri: ortalamaya donen + arada trend bolgeleri (15m)."""
    rnd = random.Random(seed)
    price, mean = 100.0, 100.0
    t0 = 1_700_000_000_000
    out = []
    drift = 0.0
    for i in range(n):
        if i % 1500 == 0:
            drift = rnd.choice([0.0, 0.0, 0.04, -0.04])
        mean += drift * 0.01
        price += 0.08 * (mean - price) + rnd.gauss(0, 0.25)
        o = price
        c = price + rnd.gauss(0, 0.15)
        h = max(o, c) + abs(rnd.gauss(0, 0.12))
        l = min(o, c) - abs(rnd.gauss(0, 0.12))
        out.append((t0 + i * 900_000, o, h, l, c, 1.0))
        price = c
    return out


# ------------------------------------------------------------ gostergeler
def sma_std(closes, n):
    m = [None] * len(closes)
    s = [None] * len(closes)
    for i in range(n - 1, len(closes)):
        w = closes[i - n + 1: i + 1]
        mu = sum(w) / n
        m[i] = mu
        s[i] = math.sqrt(sum((x - mu) ** 2 for x in w) / n)
    return m, s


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


def rsi_series(closes, n):
    gains, losses = [0.0], [0.0]
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    ag, al = wilder(gains, n), wilder(losses, n)
    out = [None] * len(closes)
    for i in range(len(closes)):
        if ag[i] is None:
            continue
        out[i] = 100.0 if al[i] == 0 else 100.0 - 100.0 / (1.0 + ag[i] / al[i])
    return out


def atr_adx(candles, atr_n, adx_n):
    n = len(candles)
    tr, pdm, mdm = [candles[0][2] - candles[0][3]], [0.0], [0.0]
    for i in range(1, n):
        _, _, h, l, _, _ = candles[i]
        pc = candles[i - 1][4]
        ph, pl = candles[i - 1][2], candles[i - 1][3]
        tr.append(max(h - l, abs(h - pc), abs(l - pc)))
        up, dn = h - ph, pl - l
        pdm.append(up if (up > dn and up > 0) else 0.0)
        mdm.append(dn if (dn > up and dn > 0) else 0.0)
    atr = wilder(tr, atr_n)
    s_tr, s_p, s_m = wilder(tr, adx_n), wilder(pdm, adx_n), wilder(mdm, adx_n)
    dx = []
    for i in range(n):
        if s_tr[i] in (None, 0) or s_p[i] is None:
            dx.append(0.0)
            continue
        pdi, mdi = 100 * s_p[i] / s_tr[i], 100 * s_m[i] / s_tr[i]
        dx.append(0.0 if pdi + mdi == 0 else 100 * abs(pdi - mdi) / (pdi + mdi))
    return atr, wilder(dx, adx_n)


def htf_adx_series(candles, p):
    """Her temel mum icin: o mum KAPANDIGINDA kapanmis olan son 4H mumun ADX degeri.
    Taban mumlardan 4H mum uretilir (ek veri cekmez). Eksik mumlu 4H dilimleri atlanir.
    Gelecek bilgisi yok: henuz kapanmamis 4H mum hic kullanilmaz."""
    out = [None] * len(candles)
    if len(candles) < 2:
        return out
    step = candles[1][0] - candles[0][0]
    if step <= 0 or HTF_MS % step != 0:
        return out
    per = HTF_MS // step
    buckets = {}
    for c in candles:
        buckets.setdefault(c[0] // HTF_MS, []).append(c)
    agg = []
    for b in sorted(buckets):
        grp = buckets[b]
        if len(grp) < per:
            continue
        agg.append((
            b * HTF_MS, grp[0][1], max(x[2] for x in grp),
            min(x[3] for x in grp), grp[-1][4], sum(x[5] for x in grp),
        ))
    if len(agg) < 3 * p["adx_n"]:
        return out
    _, adx4 = atr_adx(agg, p["atr_n"], p["adx_n"])
    k = -1
    for i, c in enumerate(candles):
        close_t = c[0] + step
        while k + 1 < len(agg) and agg[k + 1][0] + HTF_MS <= close_t:
            k += 1
        out[i] = adx4[k] if k >= 0 else None
    return out


def build_indicators(candles, p):
    closes = [c[4] for c in candles]
    mid, sd = sma_std(closes, p["bb_n"])
    rsi = rsi_series(closes, p["rsi_n"])
    atr, adx = atr_adx(candles, p["atr_n"], p["adx_n"])
    ind = dict(mid=mid, sd=sd, rsi=rsi, atr=atr, adx=adx)
    if p.get("use_htf"):
        ind["htf"] = htf_adx_series(candles, p)
    return ind


# ------------------------------------------------------------------ sinyal
def signal(i, candles, ind, p):
    """i. mum KAPANMIS kabul edilir. Doner: (yon, tp, sl) veya None."""
    mid, sd, rsi, atr, adx = (ind[k][i] for k in ("mid", "sd", "rsi", "atr", "adx"))
    if None in (mid, sd, rsi, atr, adx) or sd == 0:
        return None
    if adx > p["adx_max"]:
        return None  # trend var, salinim stratejisi devre disi
    if p.get("use_htf"):
        h4 = ind["htf"][i]
        if h4 is None or h4 > p["htf_adx_max"]:
            return None  # 4H'de trend var (ya da veri yok): islem acma
    close = candles[i][4]
    upper, lower = mid + p["bb_k"] * sd, mid - p["bb_k"] * sd
    if close < lower and rsi < p["rsi_lo"]:
        side, tp, sl = "long", mid, close - p["sl_atr"] * atr
    elif close > upper and rsi > p["rsi_hi"]:
        side, tp, sl = "short", mid, close + p["sl_atr"] * atr
    else:
        return None
    if abs(tp - close) / close < p["min_tp_pct"]:
        return None
    return side, tp, sl


# --------------------------------------------------------------- backtest
def backtest(symbol, candles, p):
    ind = build_indicators(candles, p)
    n = len(candles)
    trades = []
    i = WARMUP
    while i < n - 2:
        sig = signal(i, candles, ind, p)
        if not sig:
            i += 1
            continue
        side, tp, sl = sig
        o = candles[i + 1][1]
        # gap kontrolu: giris fiyati zaten hedef/stop ustundeyse atla
        if (side == "long" and not (sl < o < tp)) or (side == "short" and not (tp < o < sl)):
            i += 1
            continue
        d = 1 if side == "long" else -1
        entry = o * (1 + SLIP * d)
        j_end = min(i + 1 + p["max_bars"], n - 1)
        exit_px, reason, j = None, None, j_end
        for j in range(i + 1, j_end + 1):
            _, _, h, l, c, _ = candles[j]
            sl_hit = l <= sl if d == 1 else h >= sl
            tp_hit = h >= tp if d == 1 else l <= tp
            if sl_hit:  # ayni mumda ikisi de olduysa SL say (muhafazakar)
                exit_px, reason = sl * (1 - SLIP * d), "SL"
                break
            if tp_hit:
                exit_px, reason = tp, "TP"
                break
        if exit_px is None:
            exit_px, reason = candles[j][4] * (1 - SLIP * d), "TIME"
        net = d * (exit_px - entry) / entry - 2 * FEE
        trades.append(dict(
            symbol=symbol, t0=candles[i + 1][0], t1=candles[j][0], side=side,
            entry=entry, exit=exit_px, reason=reason, net=net,
            sl_pct=abs(entry - sl) / entry,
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
    print(f"  islem: {len(trades)}   kazanma orani: {100 * len(wins) / len(trades):.1f}%")
    print(f"  ort. kazanc: {100 * gp / max(len(wins), 1):.2f}%   ort. kayip: {-100 * gl / max(len(losses), 1):.2f}%  (fiyat hareketi, komisyon dahil)")
    print(f"  profit factor: {pf:.2f}   cikis dagilimi: {reasons}")
    print(f"  sermaye: {START_EQ:.0f} -> {eq:.0f} ({100 * (eq / START_EQ - 1):+.1f}%)   max dusus: {100 * dd:.1f}%")


class Tee:
    """print ciktisini hem ekrana hem bellege yazar (Telegram icin)."""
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
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--gran", default="15m", choices=list(GRAN_MS))
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--symbols", nargs="*", default=SYMBOLS)
    ap.add_argument("--htf", action="store_true", help="4H ADX trend filtresini ac")
    ap.add_argument("--htf-adx", type=float, default=PARAMS["htf_adx_max"],
                    help="4H ADX ust siniri (varsayilan 25)")
    ap.add_argument("--telegram", action="store_true")
    ap.add_argument("--hold", action="store_true")
    a = ap.parse_args()
    tee = Tee(sys.stdout)
    sys.stdout = tee

    params = dict(PARAMS, use_htf=a.htf, htf_adx_max=a.htf_adx)
    print(f"Ayar: gran={a.gran} days={a.days} htf={'ACIK, 4H ADX<=%g' % a.htf_adx if a.htf else 'kapali'}")
    print(f"Semboller: {', '.join(a.symbols)}")
    if a.htf and a.gran == "4H":
        print("Uyari: gran=4H iken --htf ayni mumun ADX'ini tekrar kullanir; anlamli degil.")

    all_trades = []
    for k, sym in enumerate(a.symbols):
        try:
            candles = synthetic_candles(seed=k + 1) if a.synthetic else fetch_candles(sym, a.gran, a.days)
        except Exception as e:
            print(f"{sym}: veri alinamadi: {e}", file=sys.stderr)
            continue
        if len(candles) < WARMUP + 50:
            print(f"{sym}: yetersiz veri ({len(candles)} mum)", file=sys.stderr)
            continue
        tr = backtest(sym, candles, params)
        all_trades += tr
        summarize(f"{sym} ({len(candles)} mum)", tr)

    if not all_trades:
        print("\nHic islem uretilmedi.")
        finish(a, tee)
        return
    # Zaman bolmesi: ilk %70 = gelistirme, son %30 = hic gorulmemis test
    ts = sorted(t["t0"] for t in all_trades)
    split = ts[int(len(ts) * 0.7)]
    summarize("TUMU", all_trades)
    summarize("ILK %70 (gelistirme donemi)", [t for t in all_trades if t["t0"] < split])
    summarize("SON %30 (gorulmemis test)", [t for t in all_trades if t["t0"] >= split])

    # Tutarlilik kontrolu: 3 esit dilim (islem sayisina gore, zaman sirasiyla)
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
        send_telegram("OSC BACKTEST\n" + tee.buf.getvalue())
    if a.hold:
        print("Bitti. --hold: bekleniyor (servisi Railway'den silebilirsin).")
        while True:
            time.sleep(3600)


if __name__ == "__main__":
    main()
