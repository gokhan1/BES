# BES Radar – Haber + grafik + erken hareket (araştırma)
Bu sistem gerçek emir göndermez. Bitget API anahtarları kullanılmaz. GitHub Actions içindeki yalnızca Telegram token/chat ID kullanılır.

## Ne çalışır?
- Bitget normal likit coin radarı ve 5 dakikalık erken hareket radarı (64 sembollük kısa liste).
- Gate public futures taraması (48 sembol; spot'ta da işlem gören USDT kontratları).
- BES 4s/1s yön, 100 puan, A/B sanal giriş, SL ve TP1/TP2 (Bitget adayları). Leverage gerçek emir değildir.
- Formasyon motoru 15dk/1s, 4s grafik bağlamı; RSI/MACD/EMA, swing destek/direnç ve günlük/haftalık kâr koruma izlemesi.
- Uzun vadeli taban radarı: Bitget spot günlük grafikleri, dönen 16 parite ve GPS uygunsa aday; sadece izleme. Haftalık veri eksikliği uydurulmaz.
- Haber radarı: Bitget/Gate resmî duyuruları, Starknet topluluk forumu ve Ethereum Foundation RSS. İngilizce kaynak başlığı, Türkçe kategori ve kaynak bağlantısı. Proje forumu yazısı resmî karar değildir; her proje/haber kaynağı kapsanmamaktadır.
- Tekrarlayan Telegram mesajları durum önbelleği ile engellenir; haberler yedi gün, erken hareket dört saat, birikim 24 saat. Ön bellek kaybında tekrar mümkündür. Bildirimler araştırma uyarısıdır.

## GitHub Action
BES Radar - Haber ve Grafik (Emir Yok): her 15 dakikada bir (GitHub zamanlaması gecikebilir, 7/24 kesintisiz yayın garantisi yok). Elle Run workflow veya Telegram test seçeneği. Standart GitHub-hosted runner public repo için ücretsiz; ücretli runner yok.
Repository secrets: TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID. Mevcut varsa kullanılır. Asla koda, README'ye ya da çıktı dosyalarına eklenmez. Bot ile Telegram'da önce /start gerekir. Token yoksa test/log bunu bildirir, gerçek emir yine yok.
Rapor public market verisi içerir ve üç gün artifact saklanır; hiçbir secret değerini içermez.
Yerel deneme: pip install -r requirements.txt; python radar/bes_live_radar.py. Bu dry run Telegram göndermez. --send yalnızca yapılandırılmış botu kullanır.

## Test sonuçları
47 güncel seçilmiş parite, yaklaşık 7 gün, sanal bağımsız 5 USDT teminat ve 5x kıyaslaması. V1 -16.00 USDT, V2 -21.95, retest -7.77; 15dk formasyon -10.56, 1s -2.51, 15dk+4s -1.17. Pozitif ve bağımsız canlı doğrulama yok; bu nedenle **gerçek işlem sistemi veya kâr garantisi değildir**.
