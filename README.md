# BES Futures 3.5 — araştırma sürümü

Bu temiz taslak gerçek emir veya bakiye API'si içermez. Önceki dosyalar archive/pre-futures-rebuild-2026-12-27 dalında tutulur. Railway servisleri
bu sürümde kullanılmaz. Canlı kullanım için uygunluğu kanıtlanmış değildir.

## Çalıştırma (Android / GitHub)
1. BES main dalındaki bu araştırma sürümünü kullan.
2. Actions → **BES Futures Backtest (no orders)** → Run workflow; ilk uzun deneme için 120–180 gün.
3. Artifacts → bes-futures-results. ZIP içinde summary.csv, strateji başına işlem/equity CSV, breakdown.csv, exit_breakdown.csv, research_gate.csv, walk_forward.csv ve metadata.json vardır.
4. GitHub çalışma logunun sonunda KÂR / ZARAR başlığında kesin test bakiyesi, normal ve iki kat maliyet sonucu tek tabloda görünür.
5. 3.5 öncesi geniş evren testi için `--universe wide`: 7 pariteyi (BTC, ETH, SOL, XRP, ADA, LINK, DOGE) ve 3.3 adaylarını önceki temel adaylarla karşılaştırır. Varsayılan artık aşağıdaki küçük-altcoin araştırmasıdır. Eski 3 parite için --universe core; tüm eski araştırma adayları için --all-strategies. Evren değiştiğinde önceki sonuçlarla doğrudan kıyaslanamaz. Eski v32_teyit_genislik sabit 2 parite teyidi kullanır; v33_genis_67 evrenin üçte ikisine ölçeklenir.
6. API anahtarı, Bitget hesabı veya Telegram secret gerekmez. 30–180 günlük aralık hedeflenmiştir.

## Stratejiler
- referans15m: Mevcut BES 5m skorunun 15m mumlara uyarlaması; orijinal canlı yürütmenin birebir backtest'i değildir.
- trend: 4 saatlik EMA50 trend/eğim + 1 saatlik EMA20/50 ve ADX, 15m EMA21 geri çekilmesi, RSI, MACD, hacim.
- trend_secici: Daha yüksek ADX ve maliyet eşiği; daha geniş hedef.
- breakout_1h: 8 saatlik kanal kırılımı, 1 saatlik ATR stopu. İlk pilot sonrası eklenmiştir; keşif adaydır.
- v31_retest: daha geniş 15m geri çekilme, 1h ATR stop, 4h/1h trend ve gecikmeli takip.
- v31_hour_pullback: yalnız kapanmış 1h mumunda EMA20 geri çekilmesi, 4h trend.
- v31_hour_breakout: kapanmış 1h mumunda 12 saatlik kanal kırılımı.
- v31_range_reject: yatay rejimde 6 saatlik kanal dışından dönüş.
- v31_slow_channel: kapanmış 4h mumunda 3 günlük kanal, 4h ATR.
- v31_slow_momentum: kapanmış 4h mumunda 7 günlük momentum ve 4h EMA20/50, 4h ATR.
Son iki 3.1 adayı ilk 120 günlük araştırma sonuçlarından sonra, ikinci ayrı 120 günlük veri görünmeden tanımlandı.
- v32_kalite: kanal dışına ATR ile ölçülen anlamlı kırılım, mum kapanış konumu ve hacim teyidi; başarısız kırılımda kanal seviyesine göre çıkış.
- v32_teyit: önceki 4h kırılımından sonra seviyenin dışında ikinci 4h kapanışı; kanal içine belirgin geri dönüşte çıkış.
- v32_genislik: üç paritenin en az ikisi 4h trend yönünde olduğunda giriş; tek açık pozisyon, aynı kapanıştaki adaylar güç sırasına göre.
- v32_chandelier: sabit hedef yerine ilk 4h ATR'ye bağlı iz süren stop; 1R sonrası etkin.
- v32_sikisma: önceki 4h ATR/fiyat oranı sıkışması ve hacim teyidiyle kanal kırılımı; kanal içine geri dönüşte çıkış.
İlk beş 3.2 adayı 2025-12-20 bitişli yeni tarih penceresi görülmeden önce sabitlendi.
- v32_teyit_short / v32_teyit_long: iki kapanış teyidinin yön ayrımı; keşif amaçlı, mevcut sonuçlarda kârlı yönün gelecekte de kazanacağı varsayılmaz.
- v32_teyit_genislik: ikinci kapanış teyidi + piyasa genişliği, tek pozisyon.
Son üç aday ilk 3.2 sonuçları incelendikten sonra, 2025-08-20 bitişli ayrı veri penceresi görülmeden oluşturuldu. 3.1 test dönemleri artık geliştirme verisidir. Hipotezler: daha az işlem ve daha düşük maliyet baskısı; kârlılık garantisi yok.
Momentum yaklaşımı için araştırma: https://www.nber.org/papers/w24877 (akademik ampirik bulgu; bu botun parametrelerini veya kârlılığını doğrulamaz).
Yeni adaylar ilk 120 günlük farklı veri penceresine bakılmadan belirlendi. Referans sonuçları günlük kilit iyileştirmesi nedeniyle önceki sürümle az farklı olabilir. İlk üç önceki varyantın parametreleri pilot testten önce belirlenmiştir. Aynı test dönemini gördükten sonra parametre seçip yeniden
test etmek bağımsız doğrulama değildir.

## 3.3 adayları
- v33_genis_67: teyitli kanal + paritelerin en az üçte ikisinin trend yönü (7 paritede 5), tek pozisyon.
- v33_btc_rejim: en az yarı evrenin yönü, ayrıca BTC 4h trend ve 7 günlük momentum teyidi.
- v33_momentum_rank: en az yarı evren, 7 günlük momentumda en güçlü/en zayıf %40; yönle aynı momentum ve tek pozisyon.
- v33_vol_rejim: üçte iki evren, 4h ATR/fiyat oranı son 7 gün medyanının 0,7–1,8 katı.
- v33_dengeli_iki: momentum sıralamasıyla en çok iki pozisyon, her birinde %0,25 hedef risk.
Yeni adaylar 2025-04-20 bitişli veri penceresi görülmeden oluşturuldu. Yeni coinler geçmişte likit olduğu varsayılan araştırma evrenidir; bugünkü listeden geçmişe bakmak seçilim yanlılığına yol açabilir. Herhangi bir paritede eksik veri varsa test çalışmaz, sessizce dışlanmaz.

## Risk ve test modeli
- Tek sanal özsermaye, en çok 2 pozisyon ve %100 brüt büyüklük sınırı;
  pozisyon başına %0,5 hedef risk (dengeli iki adayında %0,25) (gap ve kayma nedeniyle fiilî zarar daha büyük olabilir).
- Önceki kapanmış mum sinyaliyle sonraki açılış; stop/hedef aynı mumda tetiklenirse stop öncelikli.
- Yeni trend adaylarında 1h veya 4h ters trend yönünde kapanıştan sonra sonraki açılışta çıkış, ayrıca tekrar giriş bekleme süresi. 3.2 kanal geri dönüş çıkışı yalnızca tamamlanmış 4h kapanışında tetiklenir ve sonraki açılışta çalışır.
- Stop yalnız lehe taşınır, son mumda açık pozisyonlar kapatılır.
- Her iki yön için taker komisyonu %0,06, kayma %0,05 ve 8 saatte bir %0,01 funding maliyeti varsayılır;
  stres testi bunları 2 kat yapar. Gerçek kişisel ücret veya geçmiş funding verisi değildir.
- Günlük %2 kayıp eşiği gün sonuna dek yeni girişleri kalıcı olarak durdurur; mevcut pozisyonların zararını garantiyle sınırlamaz.
- İlk 10 gün ısınma, kalan ilk %70 geliştirme ve son %30 holdout olarak ayrı portföylerle değerlendirilir. Continuous satırı ısınma sonrası bütün dönemi aynı başlangıç sermayesiyle kesintisiz test eder; ayrı dönemlerin netleri toplanmaz.
- Eksik mum varsa test başarısız olur; sessizce eksik veriyle çalışmaz.
- Emir defteri, gerçek spread, likidasyon, geçmiş funding ve sözleşme lot adımları modellenmemiştir.
- exit_breakdown.csv çıkış nedenlerine göre brüt gerçekleşen fiyat PnL (kayma dahil), komisyon, funding ve net sonucu gösterir.
- PF (profit factor) net kazanan işlem kârları / net kaybeden işlem zararları; zarar yoksa boş.
- Araştırma eşiği: geliştirme ve holdout PF ≥1,15, holdout ≥100 işlem; stres holdout PF >1 ve ≥50 işlem. PASS yalnız araştırma kriterini ifade eder.
- Walk-forward araştırması: Önceki 50 gün normal ve 2 kat maliyette geçme kriterleriyle aday seçilir. Seçim 20 gün boyunca sabit kalır; aday yoksa BEKLE. 20 gün sonunda portföy düzlenir. Bu da gerçek işlem değildir ve tüm geçmiş verinin üzerinden yapılan keşif bağımsız ileri tarih doğrulaması sayılamaz.
- Kâr garantisi yoktur. Yeterli örneklem, bağımsız yeni veride ve maliyet stresinde doğrulama gerekir.

Bitget veri belgeleri: https://www.bitget.com/docs/catalog/classic-contract-market/classic-contract-market

## BES 3.4 — kaldıraç laboratuvarı (gerçek emir yok)

GitHub Actions'ın geniş parite testinde ek olarak **20 USDT** ile
`v33_momentum_rank` için sabit 5x ve değişken 5/10/15/20/25x karşılaştırılır.
Sinyal puanı kapanmış mumdaki ADX, kırılım kuvveti, piyasa yön uyumu ve
7 günlük yönlü momentumdan oluşur; bu bir başarı olasılığı değildir.
Stop mesafesi ve tasfiye tamponu yetersizse kaldıraç düşürülür veya işlem atlanır.
Teminat yalnızca hesaplama amaçlıdır. Sabit %0,5 risk değişmez; ayrıca
%2 riskli duyarlılık deneyi yalnızca araştırma amacıyla raporlanır.
Lot miktarı aşağı yuvarlanır, minimum 5 USDT emir ve lot kısıtları uygulanır
(27.12.2026 güncel Bitget limitleri, geçmiş limitler bilinmiyor).
İzole teminat, yaklaşık %1 bakım teminatı ve funding rezervi modellenir.
Gerçek mark fiyatı geçmişi olmadığından işlem fiyatı mumları ve %0,5 ters yön
tamponuyla kötümser tasfiye vekili kullanılır; kesin borsa simülasyonu değildir.
Aynı mumda stop ve tahmini tasfiye görülürse tasfiye önceliklidir.
Kaldıraç tek başına pozisyon risk bütçesini artırmaz. Sonuçlar
`results/leverage_20/leverage_summary.csv` içinde bulunur.

Yerel: `python leverage_test.py --days 120 --cash 20`.
Gerçek sistemde SL/TP borsa tarafında, pozisyon kapatıcı ve mark-price tetiklemeli
olarak doğrulanmalıdır. Stop fiyatı garanti değildir. Bu depoda canlı emir
gönderen kod, API anahtarı veya canlı stop bulunmaz.


## BES 3.5 — yeni giriş ve çıkış bölgeleri

Varsayılan GitHub Actions testi, 20 USDT ve 7 farklı altcoin ile çalışır:
**BIGTIME, MOVE, HOME, INIT, STRK, CATI, ME** (USDT perpetual).
27.12.2026 tarihli Bitget public ticker verisinde 24s işlem hacimleri 3,29–40,82 milyon USDT,
anlık alış/satış farkları yaklaşık %0,012–0,109 aralığındaydı.
Coin birim fiyatı piyasa değeri değildir; daha düşük fiyat kazancı garanti etmez.
Evren bugünkü hacme göre sabitlendi; geçmiş seçim yanlılığı mümkündür.
Her sinyalde önceki 24s işlem hacmi vekili, ATR/fiyat ve göreli hacim filtresi vardır.

- **v35_trend_sweep:** 4h/1h yön uyumu, son 3 saatlik destek/direncin
  aşılması ve mumun tekrar bölge içinde kapanması. Stop iğne dışında.
- **v35_break_retest:** 8 saatlik kanalın güçlü hacimle kırılması,
  sonraki 1–4 mumda seviyenin yeniden testi. Stop seviyenin dışında.
- **v35_range_reject:** ADX düşükken 6 saatlik kanal kenarındaki dönüş.
  Hedef en çok 2R ve kanal ortası; 1,5R elde edilemiyorsa işlem yok.
- Önceki v33_momentum_rank aynı paritelerde kontrol grubu.
- Önceki kapanıştan sonra giriş; açılışta fiyat yarım ATR'den fazla uzaklaşırsa,
  stop yanlış taraftaysa veya yeterli getiri/risk yoksa atlanır.
  Trend adayları 2,5R hedef, trend dönüşünde çıkış; en çok bir pozisyon.
  Stop mesafesi 1–3 ATR, trailing stop ve süre çıkışı vardır.
- 5x ve dinamik 5–25x (HOME en fazla 20x), minimum emir ve lot,
  %0,5 risk ve ayrıca %2 duyarlılık deneyi. Funding periyodu BIGTIME 1 saat,
  diğer 6 sözleşme 4 saat (bugünkü sözleşme kuralları).
- Küçük coinler için daha yüksek kayma varsayımı: %0,10/yan ve %0,06/yan ücret;
  stres testinde iki katı. Tarihi mark fiyatı, spread ve funding mevcut olmadığı
  için tahmini tasfiye ve maliyet modeli uygulanır, canlı sonuç garantisi yoktur.
- `small_summary.csv`, `small_research_gate.csv`, işlem/equity CSV ve
  `universe_snapshot.csv` sonuçları. İlk 10 gün ısınma, gelişim %70,
  son %30 ayrı test, tüm dönem kesintisiz; hepsi başlangıçta 20 USDT.
  Canlı emir/secret yok; borsada gerçek stop kurulmadı.
- Eski 3.4 çalıştırması: `python backtest.py --universe wide --days 120`.
  Yeni: `python backtest.py --universe small --days 120 --cash 20`.

## BES 4.0 — rejim kontrollü, maliyet duyarlı momentum (araştırma)

Yeni modül önceki 3.5 kodundan ayrıdır. **Gerçek emir, API anahtarı ve
borsada canlı stop yoktur.** Çalıştırmak için:

```bash
python bes4.py --days 27
```

Bitget'in herkese açık API'si: 1h market, mark ve index fiyat mumları,
gerçek funding ödemeleri, günlük açık pozisyon (OI), güncel sözleşme
minimumları ve ilk risk kademesi. OI endpoint'i yalnız 30 günlük kayıt
döndürdüğü için en çok 27 tam UTC günü; eksik veri varsa test durur.
70 günlük market mumları ısınma ve yalnız geçmişte bilinen beklenti
hesabı için kullanılır. Veri penceresi eski 3.5 fiyat tarihleriyle
çakışır, bağımsız uzun dönem doğrulaması değildir.

Tek araştırma hipotezi:
- Önceki likit altcoin evreni (BIGTIME, MOVE, HOME, INIT, STRK, CATI, ME),
  BTC sadece piyasa rejimini belirler. Geçmiş gerçek spread bulunmadığından
  24 saatlik minimum 1M USDT hacim ve kayma varsayımı kullanılır.
- Tam kapanmış günlük BTC trendi ve 4 saatlik coinin kendi EMA20/50
  trendi ile volatilite-normalize 7 günlük momentum aynı yönü gösterir.
  Yatay/kararsız koşulda bekle. 1 saatlik EMA20 yakınında kapanış teyidi;
  açılış fiyatı .5 ATR'den çok değişirse giriş yok.
- Funding maliyetini, mark-index farkını ve günlük OI değişimini
  kalabalık pozisyon filtresi olarak kullan. OI tek başına yön vermez.
- Geçmişte aynı yönde koşulların 24 saatlik getirilerini, yalnız sonuç
  kesinleştikten sonra hesapla; gün bazında ortalama kullan. En az 10
  gözlenen gün ve tahmini ortalama hareketin tahmini maliyetin iki katından
  yüksek olması gerekir. Bu tahmin işlem garantisi veya kazanma olasılığı değildir.
- Başlangıç stopu son 8 saat yapısından dışarıda, 1.5–3 ATR; fiyat koşulu
  uygun değilse işlem yok. 1R sonrası 2 ATR hareketli stop, trend biterse
  çıkış, maksimum 24 saat. Stop mark fiyatı ile tetiklenir; fill ve
  tasfiye fiyatı 1h mumlarından yaklaşık ve kötümser modellenir.
- Sabit 5x izole kaldıraç simülasyonu; %0.5 hedef risk, minimum miktar
  aşağı yuvarlama, tek pozisyon, günlük %2 yeni giriş kilidi ve %10
  toplam düşüş kilidi. Bunlar zarar üst sınırı garantisi değildir.
  Güncel kademe ve lot, tarihsel kademe/lot yerine yaklaşık uygulanır.
- Normal ve iki kat maliyet (taker fee, %0.1/yan tahmini kayma,
  gerçekleşen funding ödemeleri; stres yalnız borç funding'i iki kat).
  20 USDT uygunluk ve 1000 USDT ölçek referansı aynı %0.5 riskle,
  kesintisiz 27 gün ve son %30 ayrı test. 1000 USDT yatırım tavsiyesi değildir.
- `bes4_results/summary.json` ve trade/equity CSV dosyaları. Günlük
  OI sınırı nedeniyle canlı kullanıma yeterli örneklem yok.

Araştırma kaynakları: [realistic momentum](https://doi.org/10.1093/rapstu/raag011),
[basis](https://doi.org/10.1002/fut.22425),
[cost-aware execution](https://arxiv.org/abs/2606.00060),
[Bitget funding/OI API](https://www.bitget.com/docs/catalog/market/derivatives).

## BES 5.0: geniş piyasa, geri çekilme sinyali (araştırma)
TA Trading arşivi üzerinden 20 tarihsel sinyalin öncesindeki kamuya açık Bitget
mumlarından bir hipotez oluşturuldu. 32 altcoin, 15dk veri ve 5 USDT teminat
üst sınırıyla 5x ve en çok 50x izole kaldıraç senaryoları; borsa sınırları,
mark fiyatı, fonlama, ücret ve kayma simüle edilir. Gerçek emir yok.
Sonuç: 602 aday; 20 USDT testinde tüm tam dönem senaryoları zararlı.
Canlı kullanımı uygun değildir. [BES 5.0 test raporu](BES5_TEST_RESULTS.md).

```sh
python -m unittest -v test_bes5
python bes5.py --days 26 --end 2026-12-27
```
