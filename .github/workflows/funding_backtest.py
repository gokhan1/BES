"""Funding toplama testi: spot al + aynı miktarda vadeli short (Bitget funding geçmişi)."""
import time
import requests

URL = "https://api.bitget.com/api/v2/mix/market/history-fund-rate"
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "TAOUSDT", "INJUSDT"]
# gir + çık: spot %0,1 x2, vadeli %0,06 x2, kayma %0,05 x2
ROUND_TRIP = 2 * (0.001 + 0.0006 + 0.0005)
CAPITAL = 1.5      # 1 birim spot + 0,5 birim teminat (2x short)

def fetch(symbol, days=365):
    start = (time.time() - days * 86400) * 1000
    rows = {}
    for page in range(1, 101):
        r = requests.get(URL, params={"symbol": symbol, "productType": "usdt-futures",
                         "pageSize": 100, "pageNo": page}, timeout=20)
        r.raise_for_status()
        data = r.json().get("data") or []
        before = len(rows)
        for d in data:
            rows[int(d["fundingTime"])] = float(d["fundingRate"])
        if len(rows) == before or min(rows) <= start:
            break
        time.sleep(0.1)
    return [(t, rows[t]) for t in sorted(rows) if t >= start]

def always(rows):
    return sum(f for _, f in rows) - ROUND_TRIP

def filtered(rows):
    """Son 3 günün funding toplamı komisyona değecek kadar artıysa gir, eksiye dönünce çık."""
    pos, total, n = False, 0.0, 0
    window = []
    for t, f in rows:
        if pos:                     # karar önceki verilerle verildi
            total += f
        window = [(a, b) for a, b in window if a > t - 3 * 86_400_000] + [(t, f)]
        s = sum(b for _, b in window)
        if not pos and s > 0.0009:
            pos, n = True, n + 1
            total -= ROUND_TRIP
        elif pos and s < 0:
            pos = False
    return total, n

def main():
    for s in SYMBOLS:
        rows = fetch(s)
        if len(rows) < 2:
            print(f"{s}: veri yok")
            continue
        days = (rows[-1][0] - rows[0][0]) / 86_400_000
        a = always(rows) / CAPITAL
        f, n = filtered(rows)
        f /= CAPITAL
        print(f"{s}: {days:.0f} gün | sürekli tut {a:+.2%} | filtreli {f:+.2%} ({n} giriş) "
              f"| 100 USDT ile: {100*a:+.1f} / {100*f:+.1f}")

if __name__ == "__main__":
    main()
