# BES Bot

Bitget Unified Trading Account (UTA) V3 üzerinde çalışan, Railway'de 24/7 koşan iki ayrı servis:

| Servis | Başlatma komutu | Ne yapar |
| --- | --- | --- |
| BES Spot | `python railway_bot.py` | 11 spot paritede bileşik skor ile alış, %1 iz süren stop ile çıkış, Telegram raporu ve komutları |
| BES Futures | `python railway_futures.py` | 5 dakikalık kapanmış mumlarla EMA/MACD/RSI/Bollinger/hacim skoruna göre long/short, ATR SL/TP + borsa native iz süren stop |

## Strateji (spot)
- 15 dakikalık **kapanmış** mumlar üzerinden bileşik skor [0, 1]: EMA 9/21/50 dizilimi (0.35), MACD histogram (0.25), RSI 14 momentum bandı 50-75 (0.15), Bollinger orta çizgisi konumu (0.10), hacim teyidi (0.10).
- Alım eşiği varsayılan 0.50 (`BES_SPOT_BUY_SCORE`); RSI 75 üzeri paritede alım yok (`BES_SPOT_RSI_CEILING`).
- Çıkış %1 iz süren stop (`BES_SPOT_TRAILING_STOP_PCT`). Sermaye 50 USDT ve altındaysa açık pozisyon limiti sermayenin tamamı; üzerindeyse %25'i.

## Strateji (futures)
- Her 5 dakikada bir kapanmış 5m mumlarla EMA 9/21/50, hızlı MACD (6/13/5), RSI 7, Bollinger konumu ve hacim teyidinden bileşik skor; long/short eşiği ±0.55.
- İşlem başına 5 USDT teminat (25x), en fazla 3 açık pozisyon / 15 USDT toplam teminat; SL = 1.5×ATR, TP = 2.5×ATR, %1 iz süren stop borsada native UTA emri olarak.
- Ters sinyal gelirse mevcut pozisyon kapatılır.

## Railway kurulumu
1. Railway'de aynı repodan **iki servis** oluşturun:
   - Servis 1 (spot): başlatma komutu `python railway_bot.py`
   - Servis 2 (futures): başlatma komutu `python railway_futures.py`
2. Her iki servisin **Variables** bölümüne şu değerleri girin (değerleri repoya veya hiçbir sohbete yazmayın):
   - `BITGET_API_KEY`, `BITGET_SECRET`, `BITGET_PASSPHRASE`
   - `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
   - `BES_DRY_RUN=1` (ilk gün; sonra `0`)
3. Kalıcılık için spot servisine bir **Volume** bağlayın (örn. /app/data) ve `BES_SPOT_STATE_FILE=/app/data/bes_spot_state.json` değişkenini ekleyin; yoksa her yeniden dağıtımda pozisyon takibi sıfırlanır.
4. Bitget API anahtarında: Unified account read + trade izinleri açık, **withdrawal izni kapalı**. IP kısıtlaması kullanacaksanız Railway çıkış IP'sini beyaz listeye alın.

## Dry-run → canlı geçiş
1. Her iki servisi `BES_DRY_RUN=1` ile en az 1 gün çalıştırın.
2. Telegram raporlarını izleyin: sinyaller, atlanan işlemler ve hatalar.
3. Sorun yoksa `BES_DRY_RUN=0` yapıp yeniden dağıtın.

## Telegram komutları (spot)
`/help`, `/status`, `/balance`, `/positions`, `/pause`, `/resume`

## Ortam değişkenleri
| Değişken | Varsayılan | Açıklama |
| --- | --- | --- |
| `BES_DRY_RUN` | `1` | `1` = emir gönderilmez |
| `BES_SPOT_TRADE_AMOUNT` | `5` | İşlem başına USDT |
| `BES_SPOT_TRAILING_STOP_PCT` | `0.01` | Spot iz süren stop yüzdesi |
| `BES_SPOT_BUY_SCORE` | `0.50` | Spot alım skor eşiği |
| `BES_SPOT_RSI_CEILING` | `75` | Bu RSI üzerinde alım yok |
| `BES_RUN_INTERVAL_SECONDS` | `900` | Spot tarama aralığı |
| `BES_POSITION_CHECK_INTERVAL_SECONDS` | `60` | Açık pozisyon varken kontrol aralığı |
| `BES_FUTURES_RUN_INTERVAL_SECONDS` | `300` | Futures tur aralığı |
| `BES_FUTURES_REPORT_INTERVAL_SECONDS` | `1800` | Futures Telegram rapor aralığı |
| `BES_FUTURES_TRAILING_STOP_PCT` | `0.01` | Futures iz süren stop |
