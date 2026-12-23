# BES Bot

Bitget Unified Trading Account (UTA) V3 üzerinde çalışan, Railway'de 24/7 koşan iki ayrı servis:

| Servis | Başlatma komutu | Ne yapar |
| --- | --- | --- |
| BES Futures | `python railway_futures.py` | 5 dakikalık kapanmış mumlara göre long/short, borsada kurulu SL/TP, stop yalnızca lehe taşınır |
| BES Spot | `python railway_bot.py` | 11 spot paritede bileşik skor ile alış, Telegram raporu ve komutları (şimdilik devre dışı) |

## Strateji (futures)
- Her 5 dakikada bir kapanmış 5m mumlarla EMA 9/21/50, hızlı MACD (6/13/5), RSI 7, Bollinger konumu ve hacim teyidinden bileşik skor; long/short eşiği ±0.55.
- İşlem başına 5 USDT teminat (25x), en fazla 3 açık pozisyon / 15 USDT toplam teminat.
- Açılışta pozisyonla birlikte **borsada kurulu** TP/SL emri: SL = 1.5×ATR, TP = 2.5×ATR (market tetikleme).
- Her turda stop **yalnızca lehe** taşınır (asla aşağı çekilmez). Fiyat girişin 1 ATR lehe geçince stop en az başabaş + 0.1 ATR tampona kalkar; tepeden dönüşte kâr stop ile kilitlenir.
- Ters sinyal gelirse mevcut pozisyon kapatılır ve TP/SL emri iptal edilir.

## Test (GitHub Actions, sanal alım satım)
Repo → **Actions → BES Futures Test (dry-run) → Run workflow**. Bot `BES_DRY_RUN=1` ile çalışır: gerçek piyasa verisi okunur, sinyaller üretilir ama **hiçbir emir gönderilmez**; rapor iş çıktısına ve Telegram'a düşer. BITGET_*/TELEGRAM_* secret'ları repo ayarlarında tanımlı olmalıdır.

## Railway kurulumu
1. Railway'de aynı repodan **iki servis** oluşturun:
   - Servis 1 (futures): başlatma komutu `python railway_futures.py`
   - Servis 2 (spot): başlatma komutu `python railway_bot.py` (şimdilik başlatmayın)
2. Futures servisinin **Variables** bölümüne şu değerleri girin (değerleri repoya veya hiçbir sohbete yazmayın):
   - `BITGET_API_KEY`, `BITGET_SECRET`, `BITGET_PASSPHRASE`
   - `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
   - `BES_DRY_RUN=1` (ilk gün; sonra `0`)
4. Bitget API anahtarında: Unified account read + trade izinleri açık, **withdrawal izni kapalı**. IP kısıtlaması kullanacaksanız Railway çıkış IP'sini beyaz listeye alın.

## Dry-run → canlı geçiş
1. Futures servisini `BES_DRY_RUN=1` ile en az 1 gün çalıştırın (veya GitHub Actions'tan dry-run test edin).
2. Telegram raporlarını izleyin: sinyaller, atlanan işlemler ve hatalar.
3. Sorun yoksa `BES_DRY_RUN=0` yapıp yeniden dağıtın.

## Telegram komutları (spot)
`/help`, `/status`, `/balance`, `/positions`, `/pause`, `/resume`

## Ortam değişkenleri
| Değişken | Varsayılan | Açıklama |
| --- | --- | --- |
| `BES_DRY_RUN` | `1` | `1` = emir gönderilmez |
| `BES_SPOT_TRADE_AMOUNT` | `5` | Spot işlem başına USDT |
| `BES_SPOT_TRAILING_STOP_PCT` | `0.01` | Spot iz süren stop (bot tarafında) |
| `BES_SPOT_BUY_SCORE` | `0.50` | Spot alım skor eşiği |
| `BES_SPOT_RSI_CEILING` | `75` | Bu RSI üzerinde alım yok |
| `BES_RUN_INTERVAL_SECONDS` | `900` | Spot tarama aralığı |
| `BES_FUTURES_RUN_INTERVAL_SECONDS` | `300` | Futures tur aralığı |
| `BES_FUTURES_REPORT_INTERVAL_SECONDS` | `1800` | Futures Telegram rapor aralığı |
