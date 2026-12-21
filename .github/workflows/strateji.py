"""SOL/INJ geriye donuk test. Emir GONDERMEZ, API anahtari istemez."""
import sys, time
import numpy as np
import pandas as pd

SYMBOLS = [f"{c}/USDT:USDT" for c in ("SOL", "INJ", "BTC", "ETH", "NEAR", "XRP", "LTC")]
DAYS = 365
START_CASH = 1000.0
RISK = 0.003          # parite basi %0.3 (7 parite birlikte yaklasik %2)
MAX_LEV = 3
FEE = 0.0006
SLIP = 0.0002
ADX_TREND = 28
DAY_LIMIT = 0.02
TRAIL_PCT = 0.50      # 1R kardan sonra en iyi kapanisin yarisini koru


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
    ma200 = h4.close.rolling(200).mean()
    d["dir4"] = np.sign(h4.close - ma200).reindex(d.index, method="ffill")
    d["st1"] = supertrend(h1).reindex(d.index, method="ffill")
    d["adx1"] = adx(h1).reindex(d.index, method="ffill")
    d["st"] = supertrend(d)
    d["ma20"] = d.close.rolling(20).mean()
    sd = d.close.rolling(20).std(ddof=0)
    d["bbu"], d["bbl"] = d.ma20 + 2 * sd, d.ma20 - 2 * sd
    d["rsi"] = rsi(d.close)
    d["atr"] = atr(d)
    d["vol_ok"] = d.volume > d.volume.rolling(20).mean() * 1.2
    return d


def signal(r):
    """(yon, mod): yon 1=long, -1=short, 0=bekle."""
    if pd.isna(r.dir4) or pd.isna(r.adx1):
        return 0, None
    if r.adx1 >= ADX_TREND:
        if (r.dir4 == 1 and r.st1 == 1 and r.st == 1 and r.low <= r.ma20 < r.close
                and r.close > r.open and 35 < r.rsi < 65 and r.vol_ok):
            return 1, "trend"
        if (r.dir4 == -1 and r.st1 == -1 and r.st == -1 and r.high >= r.ma20 > r.close
                and r.close < r.open and 35 < r.rsi < 65 and r.vol_ok):
            return -1, "trend"
    return 0, None


def backtest(d):
    cash, pos, pending, trades, curve = START_CASH, None, None, [], []
    day, day_start = None, cash
    for r in d.itertuples():
        if r.Index.date() != day:
            day, day_start = r.Index.date(), cash
        if pending and pos is None:              # sinyalden sonraki mumun acilisi
            side, mode, a, mid = pending
            entry = r.open * (1 + side * SLIP)
            dist = 1.5 * a
            target = entry + side * 2 * dist if mode == "trend" else mid
            if side * (target - entry) > 0:
                qty = min(cash * RISK / dist, cash * MAX_LEV / entry)
                pos = (side, mode, entry, entry - side * dist, target, qty, dist)
        pending = None
        if pos:
            side, mode, entry, stop, target, qty, dist = pos
            px = None
            # ayni mumda ikisi de gorulurse kotu senaryo: stop
            if (r.low <= stop) if side == 1 else (r.high >= stop):
                px = min(r.open, stop) if side == 1 else max(r.open, stop)
            elif (r.high >= target) if side == 1 else (r.low <= target):
                px = target
            elif mode == "trend" and r.st1 == -side:
                px = r.close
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
                    new = entry + side * gain * TRAIL_PCT
                    stop = max(stop, new) if side == 1 else min(stop, new)
                    pos = (side, mode, entry, stop, target, qty, dist)
        elif cash > day_start * (1 - DAY_LIMIT):
            side, mode = signal(r)
            if side:
                pending = (side, mode, r.atr, r.ma20)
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
    for mode, g in t.groupby("mod"):
        print(f"  {mode}: {len(g)} islem, PF {pf(g):.2f}")
    print("SONUC:", "GECTI" if ok else "KALDI")


if __name__ == "__main__":
    allt, idx = [], []
    for s in SYMBOLS:
        d = prepare(fetch(s))
        t, eq = backtest(d)
        report(s, t, eq)
        t.to_csv(f"islemler_{s.split('/')[0]}.csv", index=False)
        allt.append(t)
        idx += [d.index[200 * 16], d.index[-1]]   # 4s MA200 isinma suresi haric
    verdict(pd.concat(allt), min(idx), max(idx))
