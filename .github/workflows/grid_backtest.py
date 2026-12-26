"""BES nötr grid backtest (Bitget USDT-FUTURES, 15m mum, 4H filtre)."""
import argparse, time
from collections import defaultdict
import requests

FEE_MAKER, FEE_TAKER, SLIP = 0.0002, 0.0006, 0.0005
FUNDING_8H = 0.0001          # sabit, hep maliyet sayılır (varsayım)
LEV, LEVELS = 2, 5           # 2x, her yönde 5 basamak
ADX_IN, ADX_OUT, ATR_K = 20, 25, 2.0
COOLDOWN = 24 * 3600 * 1000
BAR, H4 = 900_000, 14_400_000

def fetch(symbol, days):
    url = "https://api.bitget.com/api/v2/mix/market/history-candles"
    end = int(time.time() * 1000) // BAR * BAR
    start, rows = end - days * 86_400_000, {}
    while end > start:
        r = requests.get(url, params={"symbol": symbol, "productType": "USDT-FUTURES",
                         "granularity": "15m", "endTime": end, "limit": 200}, timeout=20)
        r.raise_for_status()
        data = r.json().get("data") or []
        if not data:
            break
        for d in data:
            rows[int(d[0])] = tuple(float(x) for x in d[1:5])
        oldest = min(int(d[0]) for d in data)
        if oldest >= end:
            break
        end = oldest
        time.sleep(0.12)
    return [(t, *rows[t]) for t in sorted(rows) if t >= start]

def indicators(c15, n=14):
    """4H ATR ve ADX. Anahtar: değerin kullanılabileceği an (mum kapanışı)."""
    bars = {}
    for t, o, h, l, c in c15:
        k = t // H4 * H4
        if k not in bars:
            bars[k] = [h, l, c]
        else:
            b = bars[k]
            bars[k] = [max(b[0], h), min(b[1], l), c]
    out, prev = {}, None
    atr = pdm = mdm = adx = 0.0
    for i, k in enumerate(sorted(bars)):
        h, l, c = bars[k]
        if prev:
            ph, pl, pc = prev
            tr = max(h - l, abs(h - pc), abs(l - pc))
            up, dn = h - ph, pl - l
            atr += (tr - atr) / n
            pdm += ((up if up > dn and up > 0 else 0) - pdm) / n
            mdm += ((dn if dn > up and dn > 0 else 0) - mdm) / n
            s = pdm + mdm
            adx += ((100 * abs(pdm - mdm) / s if s else 0) - adx) / n
            if i > 4 * n:
                out[k + H4] = (atr, adx)
        prev = (h, l, c)
    return out

def run(c15, capital):
    ind = indicators(c15)
    cash, trades, curve = capital, [], {}
    grid, lots, ind_now, last, pause = None, {}, None, None, 0

    def close(key, price, t, fee):
        nonlocal cash
        side, entry, qty, cost = lots.pop(key)
        gross = (price - entry) * qty * side
        out_fee = price * qty * fee
        cash += gross - out_fee
        trades.append((t, gross - out_fee - cost))

    def flatten(price, t):
        nonlocal grid
        for key in list(lots):
            close(key, price * (1 - SLIP * lots[key][0]), t, FEE_TAKER)
        grid = None

    def move(a, b, t):
        nonlocal cash, pause
        if not grid or a == b:
            return
        mid, step, size = grid
        stop_lo, stop_hi = mid - (LEVELS + 1) * step, mid + (LEVELS + 1) * step
        down = b < a
        # önce bekleyen kâr al emirleri
        for key in list(lots):
            side, entry, _, _ = lots[key]
            tp = entry + side * step
            if (side == 1 and not down and a < tp <= b) or (side == -1 and down and a > tp >= b):
                close(key, tp, t, FEE_MAKER)
        # sonra yeni giriş emirleri
        side = 1 if down else -1
        for i in range(1, LEVELS + 1):
            p = mid - side * i * step
            if (side, i) not in lots and ((down and a > p >= b) or (not down and a < p <= b)):
                qty = size / p
                fee = size * FEE_MAKER
                cash -= fee
                lots[(side, i)] = [side, p, qty, fee]
        if (down and b <= stop_lo) or (not down and b >= stop_hi):
            flatten(stop_lo if down else stop_hi, t)
            pause = t + COOLDOWN

    for t, o, h, l, c in c15:
        ind_now = ind.get(t, ind_now)
        if grid and ind_now[1] > ADX_OUT:
            flatten(o, t)
        if grid and last:
            move(last, o, t)
        if not grid and ind_now and ind_now[1] < ADX_IN and t >= pause and cash > 0:
            step = ATR_K * ind_now[0] / LEVELS
            if step / o > 4 * FEE_TAKER:   # basamak komisyonu karşılamalı
                grid = (o, step, cash * LEV / LEVELS)
        path = (o, l, h, c) if c >= o else (o, h, l, c)
        for a, b in zip(path, path[1:]):
            move(a, b, t)
        for lot in lots.values():
            f = c * lot[2] * FUNDING_8H * BAR / (8 * 3600 * 1000)
            cash -= f
            lot[3] += f
        curve[t] = cash + sum((c - e) * q * s for s, e, q, _ in lots.values())
        last = c
    if lots:
        flatten(last, c15[-1][0])
        curve[c15[-1][0]] = cash
    return trades, curve

def pf(trades):
    win = sum(p for _, p in trades if p > 0)
    loss = -sum(p for _, p in trades if p < 0)
    return win / loss if loss else (float("inf") if win else 0.0)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--symbols", default="TAOUSDT,INJUSDT,SOLUSDT")
    args = ap.parse_args()
    symbols = args.symbols.split(",")
    capital = 1000 / len(symbols)
    all_trades, curves = [], []
    for s in symbols:
        c15 = fetch(s, args.days)
        if len(c15) < 2000:
            raise SystemExit(f"{s}: yetersiz veri ({len(c15)} mum)")
        tr, cu = run(c15, capital)
        all_trades += tr
        curves.append(cu)
        print(f"{s}: mum {len(c15)} | işlem {len(tr)} | PF {pf(tr):.2f} | {capital:.0f} -> {list(cu.values())[-1]:.0f}")
    merged = defaultdict(dict)
    for i, cu in enumerate(curves):
        for t, v in cu.items():
            merged[t][i] = v
    state, peak, dd = [capital] * len(curves), 1000, 0.0
    for t in sorted(merged):
        for i, v in merged[t].items():
            state[i] = v
        total = sum(state)
        peak = max(peak, total)
        dd = max(dd, (peak - total) / peak)
    t0, t1 = min(merged), max(merged) + 1
    span = t1 - t0
    part = lambda a, b: [x for x in all_trades if t0 + a * span <= x[0] < t0 + b * span]
    slices = [pf(part(i / 3, (i + 1) / 3)) for i in range(3)]
    last30 = pf(part(0.7, 1.01))
    print(f"TOPLAM: işlem {len(all_trades)} | PF {pf(all_trades):.2f} | 1000 -> {sum(state):.0f} | max DD {dd:.1%}")
    print("Dilim PF:", " / ".join(f"{x:.2f}" for x in slices), f"| son %30 PF {last30:.2f}")
    ok = (len(all_trades) >= 100 and last30 > 1.15 and sum(x > 1 for x in slices) >= 2
          and sum(state) > 1000 and dd < 0.25)
    print("SONUÇ:", "GEÇTİ" if ok else "KALDI")

if __name__ == "__main__":
    main()
