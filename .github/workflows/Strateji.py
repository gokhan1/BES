"""Parite trend stratejisi v2: geriye donuk test. Emir GONDERMEZ, API anahtari istemez.

v1 sonucu (633 islem, PF 0.92, net -88.56): komisyon + kayma, kisa 1.5 ATR stoplu ve
dusuk ATR'li mumlerde (ozellikle BTC/ETH 15m) 1R'nin buyuk bolumunu yiyordu.
Yuvarlak maliyet: 2*FEE + 2*SLIP = ~%0.16. Stop %0.3 lukken maliyet R'nin yarisiydi.

v2 degisiklikleri:
1. Maliyet filtresi: stop mesafesi fiyatdan buyuk olmadigi surece sinyal yok
   (min_atr). BTC/ETH 15m dusuk ATR'li oldugu icin dogal olarak elenir,
   sembol listesi elle kurcalamaya gerek kalmaz.
2. Stop 1.5 ATR -> 2.0 ATR: gurultu stoplari azalir; risk sabit, pozisyon boyu kuculur.
3. Egim filtresi (sadece "sik-filtre" varyanti): MA20 ve H4 MA200 egimi yonle ayni olmali.
4. Zaman stopu: trend islemi TSTOP bardir en az 0.5R karda degilse kapatilir
   (trend islemleri hizli calismali; 12 saat = 48 bar).
5. Tek kosuda 4 konfigurasyon ayni veride test edilir; hangisi GECTI ise o sabitlenir.
"""
import sys, time
import numpy as np
import pandas as pd

SYMBOLS = [f"{c}/USDT:USDT" for c in ("SOL", "INJ", "BTC", "ETH", "NEAR", "XRP", "LTC")]
DAYS = 365
START_CASH = 1000.0
RISK = 0.003          # parite basi %0.3
MAX_LEV = 3
FEE = 0.0006
SLIP = 0.0002
DAY_LIMIT = 0.02

# Her varyant: sl_atr = stop (ATR kati), tp_r = sabit hedef (R kati, 0 = hedef yok),
# trail = 1R sonrasi korunacak kar orani, adx = H1 ADX esigi, slope = egim filtresi,
# min_atr = stop mesafesi / fiyat alt siniri (maliyet filtresi), tstop = zaman stopu (bar, 0 = kapali)
CONFIGS = [
    ("mevcut",     dict(sl_atr=1.5, tp_r=3.0, trail=0.50, adx=28, slope=False, min_atr=0.0,     tstop=0)),
    ("maliyet",    dict(sl_atr=2.0, tp_r=3.0, trail=0.50, adx=28, slope=False, min_atr=0.0035, tstop=0)),
    ("takip",      dict(sl_atr=2.0, tp_r=0.0, trail=0.50, adx=28, slope=False, min_atr=0.0035, tstop=48)),
    ("sik-filtre", dict(sl_atr=2.0, tp_r=3.0, trail=0.50, adx=25, slope=True,  min_atr=0.0035, tstop=48)),
]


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


def rma(s, n):
    return s.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def atr(d, n=14):
    pc = d.close.shift()
    tr = pd.concat([d.high - d.low, (d.high - pc).abs(), (d.low - pc).abs()], axis=1).max(axis=1)
    return rma(tr, n)


def rsi(c, n=14):
    x = c.diff()
    up, down = rma(x.clip(lower=0), n), rma(-x.clip(upper=0), n)
    return 100 * up / (up + down)


def adx(d, n=14):
    up, down = d.high.diff(), -d.low.diff()
    plus = up.where((up > down) & (up > 0), 0.0)
    minus = down.where((down > up) & (down > 0), 0.0)
    a = atr(d, n)
    p, m = 100 * rma(plus, n) / a, 100 * rma(minus, n) / a
    return rma(100 * (p - m).abs() / (p + m), n)


def supertrend(d, n=10, k=3):
    a, mid, c = atr(d, n).values, ((d.high + d.low) / 2).values, d.close.values
    out = np.zeros(len(d))
    up = lo = np.nan
    side = 1
    for i in range(len(d)):
        if np.isnan(a[i]):
            continue
        u, l = mid[i] + k * a[i], mid[i] - k * a[i]
        if np.isnan(up):
            up, lo = u, l
        else:
            if c[i] > up:
                side = 1
            elif c[i] < lo:
                side = -1
            up = u if (u < up or c[i - 1] > up) else up
            lo = l if (l > lo or c[i - 1] < lo) else lo
        out[i] = side
    return pd.Series(out, index=d.index)


def higher(d, rule):
    """Ust zaman dilimi; deger ancak mum kapandiktan sonra kullanilir."""
    h = d.resample(rule).agg({"open": "first", "high": "max", "low": "min",
                              "close": "last", "volume": "sum"}).dropna()
    h.index = h.index + pd.Timedelta(rule)
    return h


def prepare(d):
    h1, h4 = higher(d, "1h"), higher(d, "4h")
    d = d.copy()
    d.index = d.index + pd.Timedelta("15min")   # indeks = kapanis ani
    ma4 = h4.close.rolling(200).mean()
    d["dir4"] = np.sign(h4.close - ma4).reindex(d.index, method="ffill")
    d["ma4_up"] = (ma4 > ma4.shift(5)).reindex(d.index, method="ffill")   # H4 MA200 egim
    d["ma4_dn"] = (ma4 < ma4.shift(5)).reindex(d.index, method="ffill")
    d["st1"] = supertrend(h1).reindex(d.index, method="ffill")
    d["adx1"] = adx(h1).reindex(d.index, method="ffill")
    d["st"] = supertrend(d)
    d["ma20"] = d.close.rolling(20).mean()
    d["ma20_up"] = d.ma20 > d.ma20.shift(4)       # 15m MA20 egim (1 saatlik egim)
    d["ma20_dn"] = d.ma20 < d.ma20.shift(4)
    sd = d.close.rolling(20).std(ddof=0)
    d["bbu"], d["bbl"] = d.ma20 + 2 * sd, d.ma20 - 2 * sd
    d["rsi"] = rsi(d.close)
    d["atr"] = atr(d)
    d["vol_ok"] = d.volume > d.volume.rolling(20).mean() * 1.2
    return d


def signal(r, cfg):
    """1=long, -1=short, 0=bekle."""
    if pd.isna(r.dir4) or pd.isna(r.adx1) or pd.isna(r.atr):
        return 0
    if r.atr / r.close < cfg["min_atr"]:            # maliyet filtresi
        return 0
    if r.adx1 < cfg["adx"]:
        return 0
    if (r.dir4 == 1 and r.st1 == 1 and r.st == 1 and r.low <= r.ma20 < r.close
            and r.close > r.open and 35 < r.rsi < 65 and r.vol_ok
            and (not cfg["slope"] or (r.ma20_up and r.ma4_up))):
        return 1
    if (r.dir4 == -1 and r.st1 == -1 and r.st == -1 and r.high >= r.ma20 > r.close
            and r.close < r.open and 35 < r.rsi < 65 and r.vol_ok
            and (not cfg["slope"] or (r.ma20_dn and r.ma4_dn))):
        return -1
    return 0


def backtest(d, cfg):
    cash, pos, pending, trades, curve = START_CASH, None, None, [], []
    day, day_start = None, cash
    for i, r in enumerate(d.itertuples()):
        if r.Index.date() != day:
            day, day_start = r.Index.date(), cash
        if pending and pos is None:              # sinyalden sonraki mumun acilisi
            side, mode, a, mid = pending
            entry = r.open * (1 + side * SLIP)
            dist = cfg["sl_atr"] * a
            target = entry + side * cfg["tp_r"] * dist if cfg["tp_r"] > 0 else None
            if dist > 0:
                qty = min(cash * RISK / dist, cash * MAX_LEV / entry)
                pos = [side, mode, entry, entry - side * dist, target, qty, dist, i]
        pending = None
        if pos:
            side, mode, entry, stop, target, qty, dist, ei = pos
            px = None
            # ayni mumda ikisi de gorulurse kotu senaryo: stop
            if (r.low <= stop) if side == 1 else (r.high >= stop):
                px = min(r.open, stop) if side == 1 else max(r.open, stop)
            elif target is not None and ((r.high >= target) if side == 1 else (r.low <= target)):
                px = target
            elif mode == "trend" and r.st1 == -side:
                px = r.close
            elif cfg["tstop"] > 0 and i - ei >= cfg["tstop"] and side * (r.close - entry) < 0.5 * dist:
                px = r.close                     # zaman stopu: islem calismadi
            if px is not None:
                px *= 1 - side * SLIP
                pnl = side * (px - entry) * qty - FEE * qty * (entry + px)
                cash += pnl
                trades.append((r.Index, mode, "long" if side == 1 else "short", entry, px, pnl))
                pos = None
            else:
                # stop mum kapandiktan SONRA tasinir, sonraki mumda gecerli olur
                gain = side * (r.close - entry)
                if gain >= dist:
                    new = entry + side * gain * cfg["trail"]
                    stop = max(stop, new) if side == 1 else min(stop, new)
                    pos = [side, mode, entry, stop, target, qty, dist, ei]
        elif cash > day_start * (1 - DAY_LIMIT):
            side = signal(r, cfg)
            if side:
                pending = (side, "trend", r.atr, r.ma20)
        open_pnl = pos[0] * (r.close - pos[2]) * pos[5] if pos else 0
        curve.append(cash + open_pnl)
    cols = ["zaman", "mod", "yon", "giris", "cikis", "kar"]
    return pd.DataFrame(trades, columns=cols), pd.Series(curve, index=d.index)


def report(name, t, eq):
    dd = (eq / eq.cummax() - 1).min() * 100
    print(f"\n== {name} ==\nSon bakiye: {eq.iloc[-1]:.2f}  En buyuk dusus: {dd:.1f}%  Islem: {len(t)}")
    for mode, g in t.groupby("mod"):
        print(f"  {mode}: {len(g)} islem, kazanma {100 * (g.kar > 0).mean():.0f}%, toplam {g.kar.sum():.2f}")


def pf(g):
    loss = -g.kar[g.kar < 0].sum()
    return g.kar[g.kar > 0].sum() / loss if loss > 0 else float("nan")


def verdict(t, start, end):
    """Gecme kurali: toplam ve son %30 PF 1.15, 3 dilimin 2'sinde PF>1, en az 100 islem."""
    last = pf(t[t.zaman >= start + (end - start) * 0.7])
    cut = [start + (end - start) * i / 3 for i in range(3)] + [end + pd.Timedelta("1s")]
    parts = [pf(t[(t.zaman >= a) & (t.zaman < b)]) for a, b in zip(cut, cut[1:])]
    ok = pf(t) >= 1.15 and last > 1.15 and sum(x > 1 for x in parts) >= 2 and len(t) >= 100
    print(f"\n== TOPLAM ==\nIslem: {len(t)}  PF: {pf(t):.2f}  Son %30 PF: {last:.2f}")
    print("Dilim PF:", ", ".join(f"{x:.2f}" for x in parts))
    print("SONUC:", "GECTI" if ok else "KALDI")
    return ok


if __name__ == "__main__":
    data = {}
    for s in SYMBOLS:
        t0 = time.time()
        data[s] = prepare(fetch(s))
        print(f"{s}: {len(data[s])} mum ({time.time() - t0:.0f} sn)", flush=True)
    for name, cfg in CONFIGS:
        print(f"\n{'#' * 20} VARYANT: {name} {cfg}", flush=True)
        allt, idx = [], []
        for s in SYMBOLS:
            d = data[s]
            t, eq = backtest(d, cfg)
            report(s, t, eq)
            t.to_csv(f"islemler_{name}_{s.split('/')[0]}.csv", index=False)
            allt.append(t)
            idx += [d.index[200 * 16], d.index[-1]]   # H4 MA200 isinma suresi haric
        verdict(pd.concat(allt), min(idx), max(idx))