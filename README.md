# BES Bot
Bitget USDT-M vadeli işlemlerde BTC, ETH ve SOL için Long/Short açan trading botu.
GitHub Actions her 15 dakikada bir çalıştırır ve durum raporu üretir.

## Strateji
- 15 dakikalık mumlar, kapsamlı teknik analiz: EMA 20/50/200 dizilimi, MACD,
  RSI, Bollinger konumu ve hacim teyidi birleşik skorla (0.55 eşiği) Long/Short
  üretir.
- 10x kaldıraç, işlem başı %3 risk, SL = 1.5×ATR, TP = 2.5×ATR.
- Ters sinyal gelirse mevcut pozisyon kapatılır.

## Kurulum
1. Bitget → API Keys: "Futures Trade" izinli, IP kısıtlamasız (veya GitHub runner
   IP'lere izin) bir API anahtarı oluştur. Withdraw izni verme.
2. GitHub deposunda Settings → Secrets and variables → Actions'a ekle:
   - `BITGET_API_KEY`, `BITGET_SECRET`, `BITGET_PASSPHRASE`
   - (opsiyonel rapor için) `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
3. Actions sekmesinden "BES Bot" workflow'unu enable et.
4. Önce test: workflow dosyasında `BES_DRY_RUN: "1"` yapıp birkaç tur izle; sonra
   "0" yap.

## Risk Uyarisi
10x kaldıraçlı vadeli işlem yüksek kayıp riski taşır. Bu bot yatırım tavsiyesi
 değildir.
