"""Parite trend stratejisi v5: 1h + maker + funding/BTC + ablation.

v4'ten degisiklikler (oneriler uygulandi):
A) Zaman dilimi 15m -> 1h (maliyet/R ~4x duser; 1095 gun veri).
B) Maker limit giris: sinyal kapanisindan sonra 0.25xATR geri cekilmeye
   limit emir, 6 bar gecerli; dolmazsa iptal. Komisyon maker (0.02%).
C) Funding kenari: 8 saatlik gercek funding verisi (ccxt) hem maliyet
   olarak islenir (flat tahmin yerine) hem de asiri kalabalik yonune
   giris engeli (|funding_z| > 2).
D) BTC rejim filtresi: BTC 4h MA200 altindaysa altcoin long sinyali yok.
E) Ablation: 5 varyant — taker / maker / +funding / +btc / +zone-trigger.
F) verdict: min sembol 10 (1h'de islem sayisi az), DD, bootstrap.
"""
import sys, time
import numpy as np
import pandas as pd

SYMBOLS = [f"{c}/USDT:USDT" for c in ("SOL", "INJ", "BTC", "ETH", "NEAR", "XRP", "LTC")]
DAYS = 1095              # 3 yil; 1h'de istatistiksel guc icin
TF = "1h"
BAR_HOURS = 1.0
WARMUP_BARS = 900        # 4h MA200 + atr_z isinmasi sonrasi
START_CASH = 1000.0
RISK = 0.003
MAX_LEV = 3
MAKER_FEE = 0.0002
TAKER_FEE = 0.0006
SLIP = 0.0002
FUND_H = 0.0000125       # funding verisi yoksa yedek flat tahmin
DAY_LIMIT = 0.02

BASE = dict(
    sl_atr=2.0, tp_r=0.0, be_r=1.0, tr_start=1.5, tr_atr=2.5,
    adx=22, slope=True, min_atr=0.005, tstop=24,
    use_zone_trigger=False, vol_mult=1.5,
    mode="taker", pull_atr=0.25, fill_bars=6,
    funding_filter=False, btc_filter=False,
    zone_min=2, fib_tol=0.3, ma_tol=0.5, sw_t
