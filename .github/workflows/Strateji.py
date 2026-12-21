"""Parite trend stratejisi v5: 1h + maker + funding/BTC + ablation."""
import sys, time
import numpy as np
import pandas as pd

SYMBOLS = [f"{c}/USDT:USDT" for c in ("SOL", "INJ", "BTC", "ETH", "NEAR", "XRP", "LTC")]
DAYS = 1095              # 3 yil; 1h'de istatistiksel guc icin
TF = "1h"
STEP_MS = 60 * 60 * 1000
WARMUP_BARS = 900
START_CASH = 1000.0
RISK = 0.003
MAX_LEV = 3
MAKER_FEE = 0.0002
TAKER_FEE = 0.0006
SLIP = 0.0002
FUND_H = 0.0000125
DAY_LIMIT = 0.02

BASE = dict(
    sl_atr=2.0, tp_r=0.0, be_r=1.0, tr_start=1.5, tr_atr=2.5,
    adx=22, slope=True, min_atr=0.005, tstop=24,
    use_zone_trigger=False, vol_mult=1.5,
    mode="taker", pull_atr=0.25, fill_bars=6,
    funding_filter=False, btc_filter=False,
    zone_min=2, fib_tol=0.3, ma_tol=0.5, sw_tol=0.5,
)

CONFIGS = [
    ("v5-taker",          {**BASE, "mode": "taker"}),
    ("v5-maker",          {**BASE, "mode": "maker"}),
    ("v5-maker+funding",  {**BASE, "mode": "maker", "funding_filter": True}),
    ("v5-maker+btc",      {**BASE, "mode": "maker", "btc_filter": True}),
    ("v5-hepsi",          {**BASE, "mode": "maker", "funding_filter": True,
                           "btc_filter": True, "use_zone_trigger": True}),
]


def fetch(symbol, timeframe=TF, days=DAYS):
    import ccxt
    ex = ccxt.bitget({"enableRateLimit": True,
                      "options": {"defaultType": "swap"}})
    step = STEP_MS
    now = ex.milliseconds()
    since, rows = now - days * 86400000, []
    while since < now:
        end = min(since + 200 * step, now)
        for attempt in range(3):
            try:
                params = {"until": end}
                # Bitget: 31 gunden eski veri icin history endpoint
                if since < now - 31 * 86400000:
                    params["useHistoryEndpoint"] = True
                rows += ex.fetch_ohlcv(symbol, timeframe, since=since,
                                       limit=200, params=params)
                break
            except Exception as e:
                if attempt == 2:
                    raise RuntimeError(f"{symbol} fetch hatasi: {e}") from e
                time.sleep(5)
        since = end
    df = pd.DataFrame(rows, columns=["t", "open", "high", "low", "close", "volume"])
    df = df.drop_duplicates("t").sort_values("t")
    df.index = pd.to_datetime(df.pop("t"), unit="ms")
    df = df[df.index + pd.Timedelta(TF) <= pd.to_datetime(now, unit="ms")]
    if len(df) < days * (24 * 365 / int(TF.replace("h", ""))) * 0.85:
        raise RuntimeError(f"{symbol}: eksik veri ({len(df)} mum)")
    return df


def fetch_funding(symbol, days=DAYS):
    """8 saatlik funding gecmisi (ccxt). Hata olursa bos DataFrame."""
    import ccxt
    ex = ccxt.bitget({"enableRateLimit": True,
                      "options": {"defaultType": "swap"}})
    now = ex.milliseconds()
    since, rows = now - days * 86400000, []
    while since < now:
        try:
            batch = ex.fetch_funding_rate_history(symbol, since=since, limit=1000)
        except Exception:
            break
        if not batch:
            break
        rows += batch
        since = batch[-1]["timestamp"] + 8 * 3600 * 1000
        if len(batch) < 1000:
            break
    if not rows:
        return pd.DataFrame()
    f = pd.DataFrame([{"t": r["timestamp"],
                       "funding": r.get("fundingRate", 0.0)} for r in rows])
    f["t"] = pd.to_datetime(f["t"], unit="ms")
    f = f.drop_duplicates("t").set_index("t").sort_index()
    return f


def rma(s, n):
    return s.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def atr(d, n=14):
    pc = d.close.shift()
    tr = pd.concat([d.high - d.low, (d.high - pc).abs(),
                    (d.low - pc).abs()], axis=1).max(axis=1)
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
    a = atr(d, n).values
    mid = ((d.high + d.low) / 2).values
    c = d.close.values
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
    n = 5
    idx = pd.Series(np.arange(len(d)), index=d.index)
    ph = (d.high == d.high.rolling(2 * n + 1, center=True).max()) \
        .shift(n).fillna(False).astype(bool)
    pl = (d.low == d.low.rolling(2 * n + 1, center=True).min()) \
        .shift(n).fillna(False).astype(bool)
    d["ph"], d["pl"] = ph, pl
    d["sw_high"] = d.high.where(ph).shift(n).ffill()
    d["sw_low"] = d.low.where(pl).shift(n).ffill()
    d["sh_bar"] = idx.where(ph).shift(n).ffill()
    d["sl_bar"] = idx.where(pl).shift(n).ffill()
    imp_up = d.sh_bar > d.sl_bar
    d["imp_up"] = imp_up
    rng = (d.sw_high - d.sw_low).abs()
    d["rng"] = rng
    lvl = lambda k: np.where(imp_up, d.sw_high - k * rng, d.sw_low + k * rng)
    d["fib_382"] = lvl(0.382)
    d["fib_500"] = lvl(0.500)
    d["fib_618"] = lvl(0.618)
    d["fib_786"] = lvl(0.786)
    d["gp_lo"] = np.minimum(d.fib_500, d.fib_618)
    d["gp_hi"] = np.maximum(d.fib_500, d.fib_618)

    body = (d.close - d.open).abs()
    c_rng = (d.high - d.low).replace(0, np.nan)
    up_wick = d.high - d[["open", "close"]].max(axis=1)
    lo_wick = d[["open", "close"]].min(axis=1) - d.low
    d["pin_bull"] = (lo_wick > 2 * body) & (d.close > d.low + 0.6 * c_rng)
    d["pin_bear"] = (up_wick > 2 * body) & (d.close < d.high - 0.6 * c_rng)
    d["eng_bull"] = ((d.close > d.open) & (d.close.shift(1) < d.open.shift(1))
                     & (d.close > d.open.shift(1)) & (d.open < d.close.shift(1)))
    d["eng_bear"] = ((d.close < d.open) & (d.close.shift(1) > d.open.shift(1))
                     & (d.close < d.open.shift(1)) & (d.open > d.close.shift(1)))
    d["sweep_bull"] = (d.low < d.sw_low.shift(1)) & (d.close > d.sw_low.shift(1))
    d["sweep_bear"] = (d.high > d.sw_high.shift(1)) & (d.close < d.sw_high.shift(1))
    d["bos_up"] = d.close > d.sw_high.shift(1)
    d["bos_dn"] = d.close < d.sw_low.shift(1)
    return d


def prepare(d, funding=None, btc_regime=None):
    h4, h1d = higher(d, "4h"), higher(d, "1d")
    d = d.copy()
    d.index = d.index + pd.Timedelta(TF)
    ma4 = h4.close.rolling(200).mean()
    d["dir4"] = np.sign(h4.close - ma4).reindex(d.index, method="ffill")
    d["ma4_up"] = (ma4 > ma4.shift(5)).reindex(d.index, method="ffill")
    d["ma4_dn"] = (ma4 < ma4.shift(5)).reindex(d.index, method="ffill")
    d["st4"] = supertrend(h4).reindex(d.index, method="ffill")
    d["adx4"] = adx(h4).reindex(d.index, method="ffill")
    d["st"] = supertrend(d)
    d["ma20"] = d.close.rolling(20).mean()
    d["ma20_up"] = d.ma20 > d.ma20.shift(4)
    d["ma20_dn"] = d.ma20 < d.ma20.shift(4)
    a = atr(d)
    d["atr"] = a
    mu = a.rolling(336, min_periods=100).mean()
    sd = a.rolling(336, min_periods=100).std()
    d["atr_z"] = (a - mu) / sd.replace(0, np.nan)
    d["rsi"] = rsi(d.close)
    vma = d.volume.rolling(20).mean()
    d["vol_ma20"] = vma
    d["vol_ok"] = d.volume > vma * 1.2
    d = add_structure(d)

    # Funding: 8h -> 1h reindex, son degeri ileri tasi
    if funding is not None and len(funding) > 0:
        f = funding.reindex(d.index, method="ffill")
        d["funding"] = f["funding"].fillna(0.0)
    else:
        d["funding"] = 0.0
    # Funding z-score (son 90 gun)
    if d["funding"].abs().sum() > 0:
        fmu = d.funding.rolling(2160, min_periods=200).mean()
        fsd = d.funding.rolling(2160, min_periods=200).std()
        d["funding_z"] = (d.funding - fmu) / fsd.replace(0, np.nan)
    else:
        d["funding_z"] = 0.0

    # BTC rejim: 4h MA200 alti mi? (sadece altcoinler icin kullanilir)
    if btc_regime is not None:
        d["btc_below"] = btc_regime.reindex(d.index, method="ffill").fillna(False)
    else:
        d["btc_below"] = False
    return d


def zone_ok(r, side, cfg):
    if pd.isna(r.atr) or r.atr <= 0:
        return False
    score = 0
    tol_f = cfg.get("fib_tol", 0.3) * r.atr
    tol_m = cfg.get("ma_tol", 0.5) * r.atr
    tol_s = cfg.get("sw_tol", 0.5) * r.atr
    if pd.notna(r.gp_lo) and pd.notna(r.gp_hi):
        if r.gp_lo - tol_f <= r.close <= r.gp_hi + tol_f:
            score += 1
    if pd.notna(r.ma20) and abs(r.close - r.ma20) <= tol_m:
        score += 1
    if side == 1 and bool(r.sweep_bull):
        score += 1
    if side == -1 and bool(r.sweep_bear):
        score += 1
    if side == 1 and pd.notna(r.sw_low) and abs(r.low - r.sw_low) <= tol_s:
        score += 1
    if side == -1 and pd.notna(r.sw_high) and abs(r.high - r.sw_high) <= tol_s:
        score += 1
    return score >= cfg.get("zone_min", 2)


def trigger_ok(r, side, cfg):
    vm = cfg.get("vol_mult", 1.5)
    vol = pd.notna(r.vol_ma20) and r.volume > r.vol_ma20 * vm
    if side == 1:
        pat = bool(r.pin_bull) or bool(r.eng_bull) or bool(r.bos_up)
        return pat and (r.close > r.open) and vol
    pat = bool(r.pin_bear) or bool(r.eng_bear) or bool(r.bos_dn)
    return pat and (r.close < r.open) and vol


def signal(r, cfg):
    if pd.isna(r.dir4) or pd.isna(r.adx4) or pd.isna(r.atr) or pd.isna(r.atr_z):
        return 0
    if r.atr / r.close < cfg["min_atr"]:
        return 0
    if r.atr_z < -0.8:
        return 0
    if abs(r.close - r.ma20) > 1.5 * r.atr:
        return 0
    if r.adx4 < cfg["adx"]:
        return 0
    if not (35 < r.rsi < 65):
        return 0

    # BTC rejim filtresi: BTC 4h MA200 altindaysa altcoin long yok
    if cfg.get("btc_filter") and r.btc_below and r.dir4 == 1:
        return 0

    if not cfg.get("use_zone_trigger", False):
        if (r.dir4 == 1 and r.st4 == 1 and r.st == 1
                and r.low <= r.ma20 < r.close and r.close > r.open
                and r.vol_ok and (not cfg["slope"] or (r.ma20_up and r.ma4_up))):
            return 1
        if (r.dir4 == -1 and r.st4 == -1 and r.st == -1
                and r.high >= r.ma20 > r.close and r.close < r.open
                and r.vol_ok and (not cfg["slope"] or (r.ma20_dn and r.ma4_dn))):
            return -1
        return 0

    if r.dir4 == 1 and r.st4 == 1 and r.st == 1:
        side = 1
    elif r.dir4 == -1 and r.st4 == -1 and r.st == -1:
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
            side, a, pull = pending
            if cfg["mode"] == "maker":
                limit = r.open - side * pull * a
                filled = (r.low <= limit) if side == 1 else (r.high >= limit)
                entry = limit if filled else None
            else:
                entry = r.open * (1 + side * SLIP)
            if entry is not None and a > 0:
                dist = cfg["sl_atr"] * a
                target = entry + side * cfg["tp_r"] * dist if cfg["tp_r"] > 0 else None
                qty = min(cash * RISK / dist, cash * MAX_LEV / entry)
                fee_rate = MAKER_FEE if cfg["mode"] == "maker" else TAKER_FEE
                be = entry + side * (2 * fee_rate + 2 * SLIP) * entry
                pos = [side, entry, entry - side * dist, target, qty, dist, i, be,
                       r.open, fee_rate]
        pending = None
        if pos:
            side, entry, stop, target, qty, dist, ei, be, extreme, fee_rate = pos
            extreme = max(extreme, r.high) if side == 1 else min(extreme, r.low)
            px = None
            if (r.low <= stop) if side == 1 else (r.high >= stop):
                px = min(r.open, stop) if side == 1 else max(r.open, stop)
            elif target is not None and ((r.high >= target) if side == 1 else (r.low <= target)):
                px = target
            elif r.st4 == -side:
                px = r.close
            elif cfg["tstop"] > 0 and i - ei >= cfg["tstop"] \
                    and side * (r.close - entry) < 0.5 * dist:
                px = r.close
            if px is not None:
                px *= 1 - side * SLIP
                hours = (i - ei) * BAR_HOURS
                funding_cost = r.funding * qty * entry * (hours / 8.0) if r.funding != 0 else \
                    FUND_H * qty * entry * hours
                pnl = side * (px - entry) * qty - fee_rate * qty * (entry + px) - funding_cost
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
                # funding filtresi: asiri kalabalik yone girme
                if cfg.get("funding_filter") and pd.notna(r.funding_z):
                    if (side == 1 and r.funding_z > 2) or (side == -1 and r.funding_z < -2):
                        side = 0
            if side:
                if cfg["mode"] == "maker":
                    pending = (side, r.atr, cfg["pull_atr"])
                else:
                    pending = (side, r.atr, 0.0)
        open_pnl = pos[0] * (r.close - pos[1]) * pos[4] if pos else 0
        curve.append(cash + open_pnl)
    return (pd.DataFrame(trades, columns=["zaman", "yon", "giris", "cikis", "kar", "R"]),
            pd.Series(curve, index=d.index))


def pf(g):
    if len(g) == 0:
        return float("nan")
    loss = -g.kar[g.kar < 0].sum()
    return g.kar[g.kar > 0].sum() / loss if loss > 0 else float("nan")


def bootstrap_pf(R, n=5000, seed=42):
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
    if len(t) == 0:
        print("\n== TOPLAM ==\nIslem yok.")
        return False
    eq = sum(eqs)
    dd = (eq / eq.cummax() - 1).min() * 100
    last = pf(t[t.zaman >= start + (end - start) * 0.7])
    p5 = bootstrap_pf(t.R.values)
    sizes = t.groupby("sem").size()
    min_sym = sizes.min() if len(sizes) == len(SYMBOLS) else 0
    ok = (pf(t) >= 1.20 and last > 1.10 and dd >= -25.0
          and len(t) >= 100 and min_sym >= 10 and p5 > 1.0)
    print(f"\n== TOPLAM ==\nIslem: {len(t)}  PF: {pf(t):.2f}  Son %30 PF: {last:.2f}  "
          f"DD: {dd:.1f}%  min sem: {min_sym}  PF_p5: {p5:.2f}")
    print("SONUC:", "GECTI" if ok else "KALDI")
    return ok


if __name__ == "__main__":
    raw, fund, btc_reg = {}, {}, None
    for s in SYMBOLS:
        t0 = time.time()
        raw[s] = fetch(s)
        print(f"{s}: {len(raw[s])} mum ({time.time() - t0:.0f} sn)", flush=True)
        fund[s] = fetch_funding(s)
        print(f"  funding: {len(fund[s])} kayit", flush=True)
    # BTC rejim: BTC 4h MA200 alti mi?
    btc_h4 = higher(raw["BTC/USDT:USDT"], "4h")
    btc_reg = (btc_h4.close < btc_h4.close.rolling(200).mean())
    btc_reg.index = btc_reg.index + pd.Timedelta("4h")

    data = {}
    for s in SYMBOLS:
        f = fund[s] if len(fund[s]) else None
        data[s] = prepare(raw[s], funding=f,
                          btc_regime=btc_reg if s != "BTC/USDT:USDT" else None)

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
            idx += [d.index[WARMUP_BARS], d.index[-1]]
        verdict(pd.concat(allt), eqs, min(idx), max(idx))
