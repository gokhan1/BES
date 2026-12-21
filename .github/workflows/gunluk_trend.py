"""Gunluk Donchian trend testi (Bitget USDT-futures). Sadece test, emir gondermez."""
import json, time, urllib.request
from datetime import datetime, timezone

SYMBOLS = "BTC ETH SOL XRP BNB DOGE ADA AVAX LINK LTC".split()
START = datetime(2021, 1, 1, tzinfo=timezone.utc).timestamp() * 1000
DAY = 86_400_000
N, ATR_N, STOP = 50, 20, 3.0          # sonucu gorup DEGISTIRME
RISK, MAX_POS, MAX_GROSS = 0.005, 0.3, 1.5
COST, FUND = 0.0011, 0.0003           # tek yon komisyon+kayma, gunluk fonlama (varsayim)

def fetch(sym):
    rows, end = {}, int(time.time() * 1000)
    while end > START:
        url = ("https://api.bitget.com/api/v2/mix/market/history-candles?"
               f"symbol={sym}USDT&productType=usdt-futures&granularity=1Dutc&limit=200&endTime={end}")
        data = json.load(urllib.request.urlopen(url, timeout=30))["data"]
        if not data:
            break
        for r in data:
            rows[int(r[0])] = tuple(map(float, r[1:5]))   # o,h,l,c
        oldest = min(int(r[0]) for r in data)
        if oldest >= end:
            break
        end = oldest
        time.sleep(0.15)
    now = time.time() * 1000
    return {t: v for t, v in rows.items() if t >= START and t + DAY <= now}

def run(data, n):
    days = sorted(set().union(*data.values()))
    hist = {s: [] for s in data}
    pos, pending, exits, trades, curve = {}, {}, set(), [], []
    cash = 1000.0
    def close(s, price, t):
        nonlocal cash
        p = pos.pop(s)
        gross = p["side"] * p["qty"] * (price - p["entry"])
        cost = price * p["qty"] * COST
        cash += gross - cost
        trades.append((t, gross - cost - p["paid"]))
    for t in days:
        today = [s for s in data if t in data[s]]
        for s in today:                       # dunku sinyaller bugunun acilisinda
            o = data[s][t][0]
            if s in exits and s in pos:
                close(s, o, t)
        exits.clear()
        equity = cash + sum(p["side"] * p["qty"] * (p["last"] - p["entry"]) for p in pos.values())
        for s in today:
            if s in pending and s not in pos:
                side, atr = pending[s]
                o = data[s][t][0]
                used = sum(p["qty"] * p["last"] for p in pos.values())
                size = min(equity * RISK / (STOP * atr / o), equity * MAX_POS,
                           equity * MAX_GROSS - used)
                if size > 0:
                    fee = size * COST
                    cash -= fee
                    pos[s] = dict(side=side, qty=size / o, entry=o, last=o, best=o, paid=fee)
        pending.clear()
        for s in today:
            o, h, l, c = data[s][t]
            H = hist[s]
            prev = H[-1][3] if H else o
            H.append((h, l, max(h - l, abs(h - prev), abs(l - prev)), c))
            if s in pos:
                p = pos[s]
                f = p["qty"] * c * FUND
                cash -= f
                p["paid"] += f
                p["last"] = c
                p["best"] = max(p["best"], c) if p["side"] == 1 else min(p["best"], c)
            if len(H) <= n:
                continue
            atr = sum(x[2] for x in H[-ATR_N:]) / ATR_N
            if s in pos:
                p = pos[s]
                if p["side"] * (p["best"] - c) > STOP * atr:
                    exits.add(s)
            elif c > max(x[0] for x in H[-n-1:-1]):
                pending[s] = (1, atr)
            elif c < min(x[1] for x in H[-n-1:-1]):
                pending[s] = (-1, atr)
        curve.append((t, cash + sum(p["side"] * p["qty"] * (p["last"] - p["entry"]) for p in pos.values())))
    for s in list(pos):
        close(s, pos[s]["last"], days[-1])
    curve.append((days[-1], cash))
    return days, trades, curve

def pf(trades):
    win = sum(x for _, x in trades if x > 0)
    loss = -sum(x for _, x in trades if x < 0)
    return win / loss if loss else float("inf")

def report(data, n):
    days, trades, curve = run(data, n)
    peak, dd = 1000.0, 0.0
    for _, e in curve:
        peak = max(peak, e)
        dd = max(dd, 1 - e / peak)
    cut = [days[len(days) * i // 3] for i in range(3)] + [days[-1] + 1]
    slices = [pf([x for x in trades if cut[i] <= x[0] < cut[i+1]]) for i in range(3)]
    print(f"N={n}: islem {len(trades)}, PF {pf(trades):.2f}, 1000 -> {curve[-1][1]:.0f}, "
          f"max dusus {dd:.1%}, dilim PF " + " / ".join(f"{x:.2f}" for x in slices))
    return len(trades) >= 150 and pf(trades) > 1.3 and min(slices) > 1 and dd < 0.25

if __name__ == "__main__":
    data = {}
    for s in SYMBOLS:
        data[s] = fetch(s)
        first = datetime.fromtimestamp(min(data[s]) / 1000, timezone.utc).date() if data[s] else "-"
        print(s, len(data[s]), "gun, ilk:", first)
    if min(len(v) for v in data.values()) < 1000:
        raise SystemExit("VERI EKSIK: sonuca guvenme, ciktiyi Claude'a gonder.")
    ok = report(data, N)
    print("Saglamlik kontrolu (karar icin degil):")
    report(data, 20); report(data, 100)
    print("SONUC:", "GECTI (sirada dry-run)" if ok else "KALDI (canliya gecme)")
