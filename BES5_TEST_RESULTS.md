# BES 5.0 — TA tarzı geri çekilme araştırması
27 Aralık 2026 · Emir göndermez. **Canlı kullanıma uygun bulunmadı.**

## Hipotezin kaynağı
Ekim–Kasım 2026'da arşivde 31 adet yeni format futures sinyali; 20'si güncel Bitget'te sembolü eşleşen ve eksiksiz 15 dakikalık geçmiş mumları bulunan örnekler (17 long, 3 short). Yalnız sinyal saatinden önce kapanmış 200 mum kullanıldı; kontrol aynı coin ve yönde 24 saat öncesi. Sonuçlar betimleyicidir:
- İşlem yönünde son 24 saat medyanı +%1,144 (kontrol -%1,268).
- Son 1 saat medyanı -%0,219 (kontrol -%0,343); 20 sinyalin 13'ünde aksi yönde hareket.
- 24 saat yönlü hareket pozitif ve son 1 saat ters yönde: 8/20 (kontrol 4/20).
- Önceki 1 saat hacminin önceki 24 saatin ortalamasına oranı medyan 0,762 (kontrol 1,305).
- Son 4 saat yönlü hareket medyanı -%0,135; dolayısıyla saf momentum kırılımı yerine geri çekilme hipotezi seçildi. Küçük örneklem, taraflı eksik semboller ve tek kontrol; Tarek'in özel yöntemi veya başarısı ispatlanmadı.

Arşiv yüklenmez, kimlik bilgisi gerekmez. Araştırma listesi 1 Aralık öncesi arşivdeki parite sıklığından türetildi; sonraki sinyal veya getirilerle seçilmedi. Aralık testi arşivden türetilen giriş hipotezinin ayrı dönem simülasyonudur. Önceki BES sürümlerinin test dönemleri ile çakışabilir.

## Yeni model
- 32 altcoin + BTC piyasa göstergesi. 24s yönlü getiri sıralaması, 1s ters hareket, daralan hacim; 15dk önceki mum seviyesinin geri kazanımı/kırılımı. Long/short; BTC ve piyasa geneli karşı yönde sertleşirse veto.
- 24 saat cirosu en az 1M USDT; ATR/fiyat %0,15–2,5. Giriş yalnız sonraki mumda; gap, minimum tutar, lot, stop/maliyet kontrolü.
- Yapısal stop son 6 mum ve en az 1,2 ATR, en çok 3 ATR. Hedef 2R; 1R sonrası sonraki mumdan itibaren maliyet düzeltilmiş başa baş stop; azami 24 saat.
- Tek izole pozisyon. Pozisyon başına en çok 5 USDT başlangıç teminatı. Sabit 5x ve 50x üst sınırılı karşılaştırmalar; güncel borsa/kademe kaldıraç tavanı ve stop mesafesi üst sınırı düşürür. Ayrı %2 planlanan hesap riski senaryosu. %10 günlük / %30 başlangıç bakiyesinden yeni giriş kilidi (kayıp garantisi değil; zarar bir işlemde sınırı aşabilir).
- Piyasa ve mark OHLC, gerçekleşmiş fonlama, güncel taker ücreti, %0,1/yön tahmini kayma, stres iki kat maliyet ve yalnız olumsuz fonlama çarpanı. Likidasyon tahmini kesin borsa simülasyonu değildir; aynı mumda stop/tasfiye görülürse kötümser olarak tasfiye önce kabul edilir.
- 50x izinli mevcut test sözleşmeleri sadece ZEC (75x üst sınır), APR (50x), CHIP (50x). Diğer 29 sözleşme 50x'e izin vermiyor. Örnek HOME, MAGMA, USELESS güncel Bitget üst sınırı 20x.

## Gerçek Bitget veri testi
1–26 Aralık 2026 UTC: 26 gün, 32 × 2.496 = 79.872 altcoin 15dk mumu, ayrıca mark ve BTC; 602 aday. Sadece güncel aktif sözleşme ve güncel kademe kullanılabildi (survivorship bias, tarihsel lot/kademe bilinmiyor). Emir defteri/kayma gözlemi ve mum içi sıralama yok. Sanal başlangıç 20 USDT, toplam bakiyeyi yatırma önerisi değildir.

| Senaryo | İşlem | Kazanan | Net USDT | Son bakiye | PF | Gerçekleşen DD | Tahmini tasfiye |
|---|---:|---:|---:|---:|---:|---:|---:|
| 5x / 5 USDT | 14 | 3 | -6,81 | 13,19 | 0,074 | %34,03 | 0 |
| 50x tavan / 5 USDT | 6 | 2 | -9,53 | 10,48 | 0,000 | %47,63 | 1 |
| 50x tavan / %2 risk | 133 | 53 | -6,27 | 13,73 | 0,769 | %35,73 | 14 |
| 50x tavan / %2 risk, 2x maliyet | 58 | 17 | -6,09 | 13,91 | 0,423 | %30,47 | 2 |

5 USDT yüksek kaldıraç senaryosunda gerçekleşen kaldıraç 9–20x; zarar kilidi 6 işlemden sonra devreye girdi. %2 risk modelinde 10–50x ve bir 50x işlem gerçekleşti; ortalama teminat 0,92 USDT. Planlanan risk, tasfiye veya fiyat boşluğunda aşılabilir.

| Son 8 gün ayrı 20 USDT başlangıç | İşlem | Net USDT | Son bakiye |
|---|---:|---:|---:|
| 5x / 5 USDT | 48 | +1,63 | 21,63 |
| 50x tavan / 5 USDT | 3 | -6,90 | 13,10 |
| 50x tavan / %2 risk | 35 | -6,04 | 13,96 |
| 50x tavan / %2 risk, 2x maliyet | 45 | -5,82 | 14,18 |

İlk 18 gün ve son 8 gün bağımsız sıfırlanmış portföylerdir; birbirine eklenmez. Pozitif son pencere tüm dönem zararını düzeltmez. Strateji ve yüksek kaldıraç hipotezi bu testte reddedildi; daha fazla parametre araması yapılmadı, gerçek emir gönderilmedi.

Yerel test: `python -m unittest -v test_bes5` (11 kod testi). `python bes5.py --days 26 --end 2026-12-27` (GitHub Actions kullanım süresi harcanmadı). Sonuçlar `results_v50/summary.json` ve işlem CSV dosyalarında. Veri API'sı: [Bitget Market Data](https://www.bitget.com/docs/catalog/market/market-data), [Bitget Derivatives Data](https://www.bitget.com/docs/catalog/market/derivatives).
