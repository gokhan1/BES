"""Parite trend stratejisi v4: yon-bolge-tetik + Fibonacci.

v3'ten degisiklikler:
1. signal() iki asamaya ayrildi: zone_ok() (bolge) + trigger_ok() (tetik).
2. Fibonacci golden pocket (0.5-0.618 retracement) bolgesi.
3. Swing pivot tespiti (fractal, n=5, lookahead yok).
4. Liquidity sweep (onceki swing'i igneyle delip geri kapanis).
5. BOS (Break of Structure - swing kapanisla kirilimi).
6. Mum tetikleri: pin bar, engulfing.
7. Hacim tetigi 1.5x MA20 (v3: 1.2x).
8. Zone confluence: en az 2 bolge teyidi zorunlu.
9. verdict: DD kontrolu + bootstrap p-degeri.
"""
import sys, time
import numpy as np
import pandas as pd

SYMBOLS = [f"{c}/USDT:USDT" for c in ("SOL", "INJ", "BTC", "ETH", "NEAR", "XRP", "LTC")]
DAYS = 730                       # 2 yil -> istatistiksel guc
START_CASH = 1000.0
RISK = 0.003
MAX_LEV = 3
FEE = 0.0006
SLIP = 0.0002
FUND_H = 0.0000125
DAY_LIMIT = 0.02

CONFIGS = [
    ("v3-temel", dict(sl_atr=2.0, tp_r=0.0, be_r=1.0, tr_start=1.5, tr_atr=2.5,
                      adx=28, slope=True, min_atr=0.0035, tstop=24,
                      use_zone_trigger=False, vol_mult=1.2)),
    ("v4-temel", dict(sl_atr=2.0, tp_r=0.0, be_r=1.0, tr_start=1.5, tr_atr=2.5,
                      adx=25, slope=True, min_atr=0.0030, tstop=24,
                      use_zone_trigger=True, vol_mult=1.5,
                      zone_min=2, fib_tol=0.3, ma_tol=0.5, sw_tol=0.5)),
    ("v4-siki",  dict(sl_atr=2.0, tp_r=0.0, be_r=1.0, tr_start=1.5, tr_atr=2.5,
                      adx=28, slope=True, min_atr=0.0035, tstop=24,
                      use_zone_trigger=True, vol_mult=1.8,
                      zone_min=3, fib_tol=0.25, ma_tol=0.4, sw_tol=0.4)),
]


def fetch(symbol):
    import ccxt
    ex = ccxt.bitget({"enableRateLimit": True, "options": {"defaultType": "swap"}})
    step = 15 * 60 * 1000
    now = ex.milliseconds()
    since, rows = now - DAYS * 86400000, []
    while since < now:
        end = min(since + 200 * step, now)
        for attempt in range(3):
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
    if len(df) < DAYS * 96 * 0.90:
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


def add_structure(d):
    """Swing pivot, Fibonacci retracement, sweep, BOS, mum tetikleri."""
    n = 5                                              # fractal penceresi
    idx = pd.Series(np.arange(len(d)), index=d.index)
    # pivot: i. bar [i-n, i+n] araliginda high/low'un en ucuysa. n bar sonra teyit edilir
    ph = (d.high == d.high.rolling(2 * n + 1, center=True).max()).shift(n).fillna(False).astype(bool)
    pl = (d.low == d.low.rolling(2 * n + 1, center=True).min()).shift(n).fillna(False).astype(bool)
    d["ph"], d["pl"] = ph, pl
    # teyitli swing degerleri ve bar indexleri
    d["sw_high"] = d.high.where(ph).shift(n).ffill()
    d["sw_low"] = d.low.where(pl).shift(n).ffill()
    d["sh_bar"] = idx.where(ph).shift(n).ffill()
    d["sl_bar"] = idx.where(pl).shift(n).ffill()
    # impulse yonu: en son swing high mi (up) yoksa low mu (down)
    imp_up = d.sh_bar > d.sl_bar
    d["imp_up"] = imp_up
    rng = (d.sw_high - d.sw_low).abs()
    d["rng"] = rng
    # Fibonacci retracement seviyeleri (impulse'un bittigi yerden geri cekilme)
    lvl = lambda k: np.where(imp_up, d.sw_high - k * rng, d.sw_low + k * rng)
    d["fib_382"] = lvl(0.382)
    d["fib_500"] = lvl(0.500)
    d["fib_618"] = lvl(0.618)
    d["fib_786"] = lvl(0.786)
    # golden pocket: 0.5-0.618 araligi
    d["gp_lo"] = np.minimum(d.fib_500, d.fib_618)
    d["gp_hi"] = np.maximum(d.fib_500, d.fib_618)

    # mum ozellikleri
    body = (d.close - d.open).abs()
    c_rng = (d.high - d.low).replace(0, np.nan)
    up_wick = d.high - d[["open", "close"]].max(axis=1)
    lo_wick = d[["open", "close"]].min(axis=1) - d.low
    # pin bar: uzun igne + kapanis ust/alt bolgede
    d["pin_bull"] = (lo_wick > 2 * body) & (d.close > d.low + 0.6 * c_rng)
    d["pin_bear"] = (up_wick > 2 * body) & (d.close < d.high - 0.6 * c_rng)
    # engulfing: govde onceki govdeyi yutar
    d["eng_bull"] = ((d.close > d.open) & (d.close.shift(1) < d.open.shift(1))
                     & (d.close > d.open.shift(1)) & (d.open < d.close.shift(1)))
    d["eng_bear"] = ((d.close < d.open) & (d.close.shift(1) > d.open.shift(1))
                     & (d.close < d.open.shift(1)) & (d.open > d.close.shift(1)))
    # liquidity sweep: igne onceki swing'i delip kapanis geri icerde
    d["sweep_bull"] = (d.low < d.sw_low.shift(1)) & (d.close > d.sw_low.shift(1))
    d["sweep_bear"] = (d.high > d.sw_high.shift(1)) & (d.close < d.sw_high.shift(1))
    # BOS: kapanisla swing kirilimi
    d["bos_up"] = d.close > d.sw_high.shift(1)
    d["bos_dn"] = d.close < d.sw_low.shift(1)
    return d


def prepare(d):
    h1, h4 = higher(d, "1h"), higher(d, "4h")
    d = d.copy()
    d.index = d.index + pd.Timedelta("15min")             # kapanis zamanina hizala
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
    d["atr_z"] = (a - mu) / sd.replace(0, np.nan)
    d["rsi"] = rsi(d.close)
    vma = d.volume.rolling(20).mean()
    d["vol_ma20"] = vma
    d["vol_ok"] = d.volume > vma * 1.2
    d = add_structure(d)
    return d


def zone_ok(r, side, cfg):
    """Fiyat giris bolgesinde mi? En az cfg['zone_min'] teyit gerekir."""
    if pd.isna(r.atr) or r.atr <= 0:
        return False
    score = 0
    tol_f = cfg.get("fib_tol", 0.3) * r.atr
    tol_m = cfg.get("ma_tol", 0.5) * r.atr
    tol_s = cfg.get("sw_tol", 0.5) * r.atr

    # 1) Fibonacci golden pocket
    if pd.notna(r.gp_lo) and pd.notna(r.gp_hi):
        if r.gp_lo - tol_f <= r.close <= r.gp_hi + tol_f:
            score += 1
    # 2) MA20 yakinligi (geri cekilme)
    if pd.notna(r.ma20) and abs(r.close - r.ma20) <= tol_m:
        score += 1
    # 3) Liquidity sweep
    if side == 1 and bool(r.sweep_bull):
        score += 1
    if side == -1 and bool(r.sweep_bear):
        score += 1
    # 4) Yapisal swing yakinligi (destek/direnc)
    if side == 1 and pd.notna(r.sw_low) and abs(r.low - r.sw_low) <= tol_s:
        score += 1
    if side == -1 and pd.notna(r.sw_high) and abs(r.high - r.sw_high) <= tol_s:
        score += 1
    return score >= cfg.get("zone_min", 2)


def trigger_ok(r, side, cfg):
    """Tetik mumu mu?"""
    vm = cfg.get("vol_mult", 1.5)
    vol = pd.notna(r.vol_ma20) and r.volume > r.vol_ma20 * vm
    if side == 1:
        pat = bool(r.pin_bull) or bool(r.eng_bull) or bool(r.bos_up)
        return pat and (r.close > r.open) and vol
    else:
        pat = bool(r.pin_bear) or bool(r.eng_bear) or bool(r.bos_dn)
        return pat and (r.close < r.open) and vol


def signal(r, cfg):
    """1=long, -1=short, 0=bekle."""
    if pd.isna(r.dir4) or pd.isna(r.adx1) or pd.isna(r.atr) or pd.isna(r.atr_z):
        return 0
    if r.atr / r.close < cfg["min_atr"]:
        return 0
    if r.atr_z < -0.8:
        return 0
    if abs(r.close - r.ma20) > 1.5 * r.atr:            # kovalama yasagi
        return 0
    if r.adx1 < cfg["adx"]:
        return 0
    if not (35 < r.rsi < 65):
        return 0

    # --- v3 davranisi: dar sinyal, zone/trigger kullanmaz ---
    if not cfg.get("use_zone_trigger", False):
        if (r.dir4 == 1 and r.st1 == 1 and r.st == 1 and r.low <= r.ma20 < r.close
                and r.close > r.open and r.vol_ok
                and (not cfg["slope"] or (r.ma20_up and r.ma4_up))):
            return 1
        if (r.dir4 == -1 and r.st1 == -1 and r.st == -1 and r.high >= r.ma20 > r.close
                and r.close < r.open and r.vol_ok
                and (not cfg["slope"] or (r.ma20_dn and r.ma4_dn))):
            return -1
        return 0

    # --- v4: yon + bolge + tetik ---
    if r.dir4 == 1 and r.st1 == 1 and r.st == 1:
        side = 1
    elif r.dir4 == -1 and r.st1 == -1 and r.st == -1:
        side = -1
    else:
        return 0
    if cfg["slope"]:
        if side == 1 and not (r.ma20_up and r.ma4_up):
            return 0
        if side == -1 and not (r.ma20_dn and r.ma4_dn):
            return 0
    if not zone_ok(r, side, cfg):
        return 0
    if not trigger_ok(r, side, cfg):
        return 0
    return side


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
                be = entry + side * (2 * FEE + 2 * SLIP) * entry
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
                if gain >= cfg["be_r"] * dist:
                    new = max(new, be) if side == 1 else min(new, be)
                if gain >= cfg["tr_start"] * dist:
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


def bootstrap_pf(R, n=5000, seed=42):
    """Islem R'larini bootstrap ile yeniden ornekle; PF dagiliminin 5. persentili."""
    rng = np.random.default_rng(seed)
    Rv = np.asarray(R, dtype=float)
    N = len(Rv)
    if N < 20:
        return float("nan")
    pfs = np.empty(n)
    for i in range(n):
        s = Rv[rng.integers(0, N, N)]
        pos = s[s > 0].sum()
        neg = -s[s < 0].sum()
        pfs[i] = pos / neg if neg > 0 else np.nan
    pfs = pfs[~np.isnan(pfs)]
    return float(np.percentile(pfs, 5)) if len(pfs) else float("nan")


def report(name, t, eq):
    dd = (eq / eq.cummax() - 1).min() * 100
    exp = t.R.mean() if len(t) else float("nan")
    print(f"\n== {name} ==\nSon bakiye: {eq.iloc[-1]:.2f}  DD: {dd:.1f}%  "
          f"Islem: {len(t)}  Beklenen: {exp:.2f}R")


def verdict(t, eqs, start, end):
    """PF>=1.20, son %30 PF>1.10, DD>=-25%, min 100 islem, sembol basi 15, bootstrap p5 > 1.0."""
    if len(t) == 0:
        print("\n== TOPLAM ==\nIslem yok.")
        return False
    eq = sum(eqs)
    dd = (eq / eq.cummax() - 1).min() * 100
    last = pf(t[t.zaman >= start + (end - start) * 0.7])
    p5 = bootstrap_pf(t.R.values)
    min_sym = t.groupby("sem").size().min()
    ok = (pf(t) >= 1.20 and last > 1.10 and dd >= -25.0
          and len(t) >= 100 and min_sym >= 15 and p5 > 1.0)
    print(f"\n== TOPLAM ==\nIslem: {len(t)}  PF: {pf(t):.2f}  Son %30 PF: {last:.2f}  "
          f"DD: {dd:.1f}%  min sem: {min_sym}  PF_p5: {p5:.2f}")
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
        allt, eqs, idx = [], [], []
        for s in SYMBOLS:
            d = data[s]
            t, eq = backtest(d, cfg)
            t["sem"] = s.split("/")[0]
            report(s, t, eq)
            t.to_csv(f"islemler_{name}_{s.split('/')[0]}.csv", index=False)
            allt.append(t)
            eqs.append(eq)
            idx += [d.index[200 * 16], d.index[-1]]
        verdict(pd.concat(allt), eqs, min(idx), max(idx))
