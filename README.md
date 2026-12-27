# BES Futures 3.0 — araştırma sürümü

Bu temiz taslak gerçek emir veya bakiye API'si içermez. Önceki dosyalar archive/pre-futures-rebuild-2026-12-27 dalında tutulur. Railway servisleri
bu sürümde kullanılmaz. Canlı kullanım için uygunluğu kanıtlanmış değildir.

## Çalıştırma (Android / GitHub)
1. Yeni bir GitHub dalında veya ayrı test deposunda bu dosyaları yükle.
2. Actions → **BES Futures Backtest (no orders)** → Run workflow; ilk uzun deneme için 90 gün.
3. Artifacts → bes-futures-results. ZIP içinde summary.csv, strateji başına işlem/equity CSV, breakdown.csv, research_gate.csv ve metadata.json vardır.
4. API anahtarı, Bitget hesabı veya Telegram secret gerekmez. 30–180 günlük aralık hedeflenmiştir.

## Stratejiler
- referans15m: Mevcut BES 5m skorunun 15m mumlara uyarlaması; orijinal canlı yürütmenin birebir backtest'i değildir.
- trend: 4 saatlik EMA50 trend/eğim + 1 saatlik EMA20/50 ve ADX, 15m EMA21 geri çekilmesi, RSI, MACD, hacim.
- trend_secici: Daha yüksek ADX ve maliyet eşiği; daha geniş hedef.
- breakout_1h: 8 saatlik kanal kırılımı, 1 saatlik ATR stopu. İlk pilot sonrası eklenmiştir; keşif adaydır.
İlk üç varyantın parametreleri pilot testten önce belirlenmiştir. Aynı test dönemini gördükten sonra parametre seçip yeniden
test etmek bağımsız doğrulama değildir.

## Risk ve test modeli
- Tek sanal özsermaye, en çok 2 pozisyon ve %100 brüt büyüklük sınırı;
  pozisyon başına %0,5 hedef risk (gap ve kayma nedeniyle fiilî zarar daha büyük olabilir).
- Önceki kapanmış mum sinyaliyle sonraki açılış; stop/hedef aynı mumda tetiklenirse stop öncelikli.
- Stop yalnız lehe taşınır, son mumda açık pozisyonlar kapatılır.
- Her iki yön için taker komisyonu %0,06, kayma %0,05 ve 8 saatte bir %0,01 funding maliyeti varsayılır;
  stres testi bunları 2 kat yapar. Gerçek kişisel ücret veya geçmiş funding verisi değildir.
- Günlük %2 kayıp eşiği yeni girişleri durdurur; mevcut pozisyonların zararını garantiyle sınırlamaz.
- İlk 10 gün ısınma, kalan ilk %70 geliştirme ve son %30 holdout olarak ayrı portföylerle değerlendirilir.
- Eksik mum varsa test başarısız olur; sessizce eksik veriyle çalışmaz.
- Emir defteri, gerçek spread, likidasyon, geçmiş funding ve sözleşme lot adımları modellenmemiştir.
- PF (profit factor) net kazanan işlem kârları / net kaybeden işlem zararları; zarar yoksa boş.
- Araştırma eşiği: geliştirme ve holdout PF ≥1,15, holdout ≥100 işlem; stres holdout PF >1 ve ≥50 işlem. PASS yalnız araştırma kriterini ifade eder.
- Kâr garantisi yoktur. Yeterli örneklem, bağımsız yeni veride ve maliyet stresinde doğrulama gerekir.

Bitget veri belgeleri: https://www.bitget.com/docs/catalog/classic-contract-market/classic-contract-market
