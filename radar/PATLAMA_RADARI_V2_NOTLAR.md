# Patlama Radarı geliştirme notları (29 Aralık 2026)

- V1: 5m/15m/1h hacim, fiyat, direnç, BTC göreli güç. V2: buna 4 saatlik sıkışma, mum içi kapanış/hacim basıncı (gerçek taker akışı değildir), 4h hareketli trend, kırılım devamlılığı eklendi. 1 saatlik aday hafızası FOLLOW/FAILED_BREAKOUT olarak gösterilir; bu durumlar yeni işlem değildir. Haftalık EMA yalnızca manuel bağlam, eksik tarih nedeniyle otomatik veto değil.
- Birikim WATCH, CANDIDATE, FOLLOW, FAILED_BREAKOUT, LATE_OVERHEATED ayrıdır. Radar skoru, BES güven oyu veya kazanma olasılığı değildir.
- 47 parite, güncel kısa listeden geriye dönük ~6.94 gün; MAGMA ilham kaynağı olduğu için çıkarıldı. 2.000 5m mum/parite. Ortak tarihsel 24s hacim/günlük aşırı hareket filtresi. 4 saat bekleme, %1.5 stop, %3 hedef, stop önceliği, %0.16 tahmini gidiş-dönüş maliyeti. Her işlem 5 USDT bağımsız sanal teminat ve 5x. Fonlama, gerçek kayma, tasfiye ve ortak cüzdan yok.
- V1: 346 işlem, -15.997 USDT, PF 0.804. V2: 265 işlem, -21.950 USDT, PF 0.673. V1 kırılan dirençten 60 dakika içinde ilk temas alternativi: 236 işlem, -7.773 USDT, PF 0.857; son bölüm -1.987 USDT, PF 0.924. Hiçbiri kârlı doğrulanmadı.
- Sonuç: V1 varsayılan olarak korunur. V2 yalnızca isteğe bağlı araştırma modu; retest alternatif hipotez; canlı emir açılmaz. İleride farklı tarihlerde ve ortak bakiye ile önceden dondurulmuş ileri test yapılmalı. Tek örneğe göre parametre optimize edilmedi.
- Çalıştırma: python bes_radar_pipeline.py --burst-version 2 --out yeni_tarama.json. Eski davranış varsayılan 1. Tarihsel testler: python -m unittest -v test_burst2; python burst2_compare.py; python burst2_retest.py.

Grafik katmanı: bes_chart_analysis.py, kapanmış 1H/4H/1D mumlarıyla EMA20/50/200 (yeterli geçmiş varsa), RSI, MACD, ADX ve iki tarafta iki tamamlanmış mumla teyit edilmiş pivot kümelerini çıkarır. Pivot seviyeleri için geçmişte görülmüş destek/direnç dönüşü mümkündür; alım emri değildir. Pipeline'da --chart-preview grafik.json ile opsiyoneldir. 5 parite gerçek veriyle hatasız incelendi.

## Formasyon motoru + uzun zaman dilimi çıkış bağlamı
- bes_pattern_engine.py: 15m/1h tamamlanmış mum; sıkışma, yükselen dip, çift dip benzeri yapı ve bayrak; EMA8/21, RSI, MACD, hacim, BTC göreli hareket ile direnç kırılımı. 4h yön bağlamı ayrı. 5m yalnızca hızlı uyarı/veri taşıyıcıdır; formasyon modülü ayrı araştırma modu (varsayılan sistem değişmedi).
- Aynı 47 coin ve 7 günlük daha önce incelenen örnek: 5m 346 işlem -15.997 USDT, 15m 126 -10.56, 1h 80 -2.511, 15m+4h 37 -1.174. Ortalama net fiyat getirisi sırasıyla -0.185%, -0.335%, -0.126%, -0.127%. Sonuçların hiçbiri pozitif değil; bağımsız doğrulama gereklidir.
- bes_exit_context.py: günlük ve haftalık kapanmış mumda büyük direnç, RSI aşırı alım, MACD hız kaybı ve EMA20 kaybı uyarıları. Tek işaret kesin çıkış değil, iki işaret kâr koruma izleme uyarısı. Eksik haftalık tarih "INSUFFICIENT_DATA"; gösterge uydurulmaz. Borsa stopunu değiştirmez, emir göndermez. bes_chart_analysis tarafından kullanılır.
- Test: test_pattern_engine 4 başarılı (gelecek veri yok, kapanış zamanları, eksik haftalık EMA). 3 pariteyle gerçek açık piyasa verisinde çıkış bağlamı doğrulandı. GitHub Actions harcanmadı.
