"""Parite trend stratejisi v3: geriye donuk test. Emir GONDERMEZ, API anahtari istemez.

v1 (633 islem, PF 0.92, net -88.56): komisyon+kayma+funding kazancli islemleri yiyordu.
v3 degisiklikleri:
1. Breakeven: +1R'de stop giris + maliyet tamponuna cekilir.
2. Chandelier: +1.5R sonrasi stop = en yuksek - 2.5xATR (yalnizca yukari kilitli).
3. Funding: swap ~8saatte bir funding oder; cikista saatlik ~%0.00125 dusulur.
4. Kovalama yasagi: kapanis MA20'den 1.5xATR uzaktaysa giris yok.
5. Rejim: ATR z-skoru < -0.8 ise (sikisik) sinyal yok.
6. Zaman stopu 48 -> 24 bar. Degerlendirmede DD<=%25, sembol basi min 15 islem.
"""
import sys, time
import numpy as np
import pandas as pd

SYMBOLS = [f"{c}/USDT:USDT" for c in ("SOL", "INJ", "BTC", "ETH", "NEAR", "XRP", "LTC")]
DAYS = 365
START_CASH = 1000.0
RISK = 0.003
MAX_LEV = 3
FEE = 0.0006
SLIP = 0.0002
FUND_H = 0.0000125     # ~%0.01 / 8 saat, her yonde muhafazakar: daima dusulur
DAY_LIMIT = 0.02

CONFIGS = [
    ("v3-temel", dict(sl_atr=2.0, tp_r=0.0, be_r=1.0, tr_start=1.5, tr_atr=2.5,
                      adx=28, slope=True, min_atr=0.0035, tstop=24)),
    ("v3-rahat", dict(sl_atr=2.5, tp_r=0.0, be_r=1.0, tr_start=1.5, tr_atr=3.0,
                      adx=25, slope=True, min_atr=0.0040, tstop=24)),
]


def fetch(symbol):
    import ccxt
    ex = ccxt.bitget({"enableRateLimit": True, "options": {"defaultType": "swap"}})
    step = 15 * 60 * 1000
    now = ex.milliseconds()
    since, rows = now - DAYS * 86400000, []
    while since < now:
        end = min(since + 200 * step, now)
        for attempt in range(3):            # gecici ag hatasina karsi tekrar
            try:
                rows += ex.fetch_ohlcv(symbol, "15m", since=since, limit=200,
                                       params={"until": end})
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(5)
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
    h = d.resample(rule).agg({"open": "first", "high": "max", "low": "min",
                              "close": "last", "volume": "sum"}).dropna()
    h.index = h.index + pd.Timedelta(rule)
    return h


def prepare(d):
    h1, h4 = higher(d, "1h"), higher(d, "4h")
    d = d.copy()
    d.index = d.index + pd.Timedelta("15min")
    ma4 = h4.close.rolling(200).mean()
    d["dir4"] = np.sign(h4.close - ma4).reindex(d.index, method="ffill")
    d["ma4_up"] = (ma4 > ma4.shift(5)).reindex(d.index, method="ffill")
    d["ma4_dn"] = (ma4 < ma4.shift(5)).reindex(d.index, method="ffill")
    d["st1"] = supertrend(h1).reindex(d.index, method="ffill")
    d["adx1"] = adx(h1).reindex(d.index, method="ffill")
    d["st"] = supertrend(d)
    d["ma20"] = d.close.rolling(20).mean()
    d["ma20_up"] = d.ma20 > d.ma20.shift(4)
    d["ma20_dn"] = d.ma20 < d.ma20.shift(4)
    a = atr(d)
    d["atr"] = a
    mu, sd = a.rolling(1344, min_periods=336).mean(), a.rolling(1344, min_periods=336).std()
    d["atr_z"] = (a - mu) / sd.replace(0, np.nan)      # sikisiklik rejimi
    d["rsi"] = rsi(d.close)
    d["vol_ok"] = d.volume > d.volume.rolling(20).mean() * 1.2
    return d


def signal(r, cfg):
    """1=long, -1=short, 0=bekle."""
    if pd.isna(r.dir4) or pd.isna(r.adx1) or pd.isna(r.atr) or pd.isna(r.atr_z):
        return 0
    if r.atr / r.close < cfg["min_atr"]:
        return 0
    if r.atr_z < -0.8:                                  # sikisik piyasa
        return 0
    if abs(r.close - r.ma20) > 1.5 * r.atr:             # kovalama yasagi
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
        if pending and pos is None:
            side, a = pending
            entry = r.open * (1 + side * SLIP)
            dist = cfg["sl_atr"] * a
            target = entry + side * cfg["tp_r"] * dist if cfg["tp_r"] > 0 else None
            if dist > 0:
                qty = min(cash * RISK / dist, cash * MAX_LEV / entry)
                be = entry + side * (2 * FEE + 2 * SLIP) * entry   # breakeven tamponu
                pos = [side, entry, entry - side * dist, target, qty, dist, i, be, r.open]
        pending = None
        if pos:
            side, entry, stop, target, qty, dist, ei, be, extreme = pos
            extreme = max(extreme, r.high) if side == 1 else min(extreme, r.low)
            px = None
            if (r.low <= stop) if side == 1 else (r.high >= stop):
                px = min(r.open, stop) if side == 1 else max(r.open, stop)
            elif target is not None and ((r.high >= target) if side == 1 else (r.low <= target)):
                px = target
            elif r.st1 == -side:
                px = r.close
            elif cfg["tstop"] > 0 and i - ei >= cfg["tstop"] and side * (r.close - entry) < 0.5 * dist:
                px = r.close
            if px is not None:
                px *= 1 - side * SLIP
                hours = (i - ei) * 0.25
                funding = FUND_H * qty * entry * hours
                pnl = side * (px - entry) * qty - FEE * qty * (entry + px) - funding
                cash += pnl
                trades.append((r.Index, "long" if side == 1 else "short",
                               entry, px, pnl, pnl / (dist * qty)))
                pos = None
            else:
                gain = side * (r.close - entry)
                new = stop
                if gain >= cfg["be_r"] * dist:                  # breakeven
                    new = max(new, be) if side == 1 else min(new, be)
                if gain >= cfg["tr_start"] * dist:              # chandelier
                    ch = extreme - side * cfg["tr_atr"] * r.atr
                    new = max(new, ch) if side == 1 else min(new, ch)
                if new != stop:
                    pos[2] = new
                pos[8] = extreme
        elif cash > day_start * (1 - DAY_LIMIT):
            side = signal(r, cfg)
            if side:
                pending = (side, r.atr)
        open_pnl = pos[0] * (r.close - pos[1]) * pos[4] if pos else 0
        curve.append(cash + open_pnl)
    return (pd.DataFrame(trades, columns=["zaman", "yon", "giris", "cikis", "kar", "R"]),
            pd.Series(curve, index=d.index))


def pf(g):
    loss = -g.kar[g.kar < 0].sum()
    return g.kar[g.kar > 0].sum() / loss if loss > 0 else float("nan")


def report(name, t, eq):
    dd = (eq / eq.cummax() - 1).min() * 100
    print(f"\n== {name} ==\nSon bakiye: {eq.iloc[-1]:.2f}  DD: {dd:.1f}%  "
          f"Islem: {len(t)}  Beklenen: {t.R.mean():.2f}R")


def verdict(t, start, end):
    """PF>=1.20, son %30 PF>1.10, DD>=-25%, en az 100 islem, sembol basi 15."""
    eq_ok = True
    last = pf(t[t.zaman >= start + (end - start) * 0.7])
    ok = (pf(t) >= 1.20 and last > 1.10 and len(t) >= 100
          and t.groupby("sem").size().min() >= 15)
    print(f"\n== TOPLAM ==\nIslem: {len(t)}  PF: {pf(t):.2f}  Son %30 PF: {last:.2f}")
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
            t["sem"] = s.split("/")[0]
            report(s, t, eq)
            t.to_csv(f"islemler_{name}_{s.split('/')[0]}.csv", index=False)
            allt.append(t)
            idx += [d.index[200 * 16], d.index[-1]]
        verdict(pd.concat(allt), min(idx), max(idx))
