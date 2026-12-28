# BES Hybrid 6.0 – Araştırma sonuçları

**Gerçek emir yok.** 20 USDT sanal başlangıç, en fazla bir pozisyon, pozisyon başına en fazla 5 USDT teminat. Kod testi ve piyasa geçmişi ayrı şeylerdir. Sonuçlar gelecekte kârlılık garantisi değildir. GitHub Actions kullanılmadı.

## Kısa karar

52 kod testi başarılı (14 yeni). 60 tam gün 28 Ekim–26 Aralık UTC (16 altcoin, 92.160 adet işlem fiyatı mumu ve eşleşen mark mumları; BTC ek referans). 26 günlük önceki veri paneli 32 altcoin.

| Motor | 60 gün %2 risk 5x net | 60 gün 5 USDT/5x net | 60 gün 5 USDT/50x üst sınır net |
|---|---:|---:|---:|
| Trend | -6,10 | -6,15 | -6,39 |
| Kırılım | -6,04 | -6,25 | -6,22 |
| Yatay | +0,07 | +0,70 | -7,51 |
| Karma | -6,21 | -7,51 | -6,39 |

Yatay motor 60 günlük 5 USDT/5x senaryosunda 26 işlemle 20,70 USDT'ye geldi (PF 1,1183; kapanış mark DD %9,12). Ancak son %30 dönemde -0,28 USDT, iki kat maliyetli %2 risk senaryosu tam dönemde -0,36 USDT ve 26 günlük 32 coin panelinde +3,64 USDT kâra rağmen son %30 ayrı testinde -0,32 USDT. Bu, kârlılığın dönem ve coin paneline duyarlı olduğunu gösterir. Karma motorun %2 riskli 5x testinde üç bileşenin de net sonucu eksi; yatay motor tek başına gösterdiği avantajı birleşik seçimde koruyamadı. Hiçbir motor canlıya geçişe hazır kabul edilmedi. 50x üst sınır, 50x fiilen kullanıldığı anlamına gelmez; riskli tam teminat senaryolarında tasfiye vekilleri görüldü.

## Kaynaklar ve yeni kurallar

- [Jesse RSI2](https://raw.githubusercontent.com/jesse-ai/example-strategies/master/RSI2/__init__.py): trend içindeki geri çekilme. BES'te 1H EMA20/50 yönü, Wilder ADX>=25, 15m RSI2 eşik dönüşü (10/90).
- [Jesse Turtle](https://raw.githubusercontent.com/jesse-ai/example-strategies/master/TurtleRules/__init__.py) ve [Donchian](https://raw.githubusercontent.com/jesse-ai/example-strategies/master/Donchian/__init__.py): önceki 20 kapanmış mumun ekstremi kırılır, hacim/turnover önceki 20 mum ortalamasının en az 1,5 katı. Önceki Bollinger sıkışması aday sıralamasına küçük puan ekler; zorunlu değildir.
- [Freqtrade ADX-SMA](https://raw.githubusercontent.com/freqtrade/freqtrade-strategies/main/user_data/strategies/futures/FAdxSmaStrategy.py): trend/yatay rejimi ayırmak için.
- [Hummingbot MACD-BB](https://github.com/hummingbot/hummingbot/blob/master/controllers/directional_trading/macd_bb_v1.py): yatay modda 1H ADX<20, önce Bollinger bandı dışında kapanış, sonra bandın içine dönüş ve MACD histogramı yön onayı; hedef orta bant. Kaynak kodunun birebir kopyası değil.
- [NFI işlem modları](https://github.com/iterativv/NostalgiaForInfinity/blob/main/docs/trading-modes/trading-modes.md): piyasa rejimine göre farklı motor; DCA/grind eklenmedi.
- [Hummingbot Triple Barrier](https://raw.githubusercontent.com/hummingbot/hummingbot/master/hummingbot/strategy_v2/executors/position_executor/data_types.py): stop, hedef, süre sınırı ve takip eden stop tasarımı.

Özgün Python uygulaması. 15m kapanışından sonra giriş en erken sonraki mum açılışındadır. 1H gösterge yalnızca tam bitmiş 4 adet 15m mumu kullanır. 24 saatlik turnover >=1 milyon USDT, ATR/fiyat %0,15–4; BTC 4H yönüne karşı %2 üzeri sert hareketler elenir. Aynı coinde zıt sinyaller reddedilir; aynı yönlü sinyallerde kırılım, trend, yatay sırası; farklı coinler likidite ve hacimle sıralanır.

Trend/kırılım stopu son 4 mumun yapısı ve >=1,5 ATR; yatay >=1 ATR; 4 ATR üzeri mesafe reddedilir. Trend/kırılım hedefi brüt 2R, +1,5R sonrası sonraki mumdan itibaren 1R iz süren stop. Yatay hedef orta Bollinger; maliyet sonrası beklenen hedef/stop oranı en az 1,25. Süre 24 saat / yatay 8 saat. Açık pozisyon varken yeni sinyal işleme alınmaz. Günlük %6 veya başlangıçtan %30 zarar sonrası yeni işlem kilidi (tek kayıp bu seviyeleri aşabilir).

## Risk senaryoları

- risk_5x: sermayenin planlanan %2'si risk; 5x üst sınır.
- risk_50cap: aynı %2 risk, en fazla 50x fakat pozisyon büyüklüğü önce riskten hesaplanır ve gereken en küçük kaldıraç seçilir (en az 5x). Yüksek kaldıraç sinyal kalitesinin kanıtı değildir.
- risk_50cap_stress: aynı, iki kat taker ücret ve kayma, negatif funding iki kat.
- margin5_5x: risk yüzdesi sınırı olmadan 5 USDT teminat, 5x azami.
- margin5_50cap: risk yüzdesi sınırı olmadan 5 USDT teminat, sözleşme/stop güvenliğinin izin verdiği en yüksek kaldıraç (en fazla 50x). Yüksek risk araştırması, canlı öneri değildir.

Normal ücret her sözleşmenin mevcut takerFeeRate, varsayımsal %0,1 kayma her giriş/çıkış, gerçek geçmiş işaretli funding. Mevcut minimum emir, miktar adımı, tier ve max leverage uygulanır; bunlar geçmiş sözleşme şartlarının vekilidir. Kaldıraç üst sınırından bağımsız olarak stop/tasfiye mesafesi tamponu gerekir. Mark mumları stop ve tasfiye vekilinde, işlem mumları giriş/hedef/çıkışta kullanılır. Aynı mumda olay sırası bilinmediğinde tasfiye, stop, hedef önceliği ihtiyatlı varsayımdır (gerçek tasfiye sayısı değil). Açık işlem kapanış mark fiyatına göre hesaplanmış maksimum düşüş DD, intrabar maksimum düşüş değildir. Borsa stopu yerleştirilmez; simülasyon yalnızca stop davranışını modeller.

## Sınırlamalar

Bugünkü aktif coin listesi, bazı tarihsel listelenmeyen coinleri dışarıda bırakır; delist edilenlerin tam evreni yoktur. Tarihsel spread, emir defteri, kısmi dolum ve tam likidasyon formülü yoktur. 60 günlük panel ve 26 günlük panel farklı coin sayısına sahiptir; sonuçları toplanamaz. Aralık daha önceki BES araştırmasında kullanılmıştır; bu kesin bağımsız, ileriye dönük kanıt değildir. Her alt dönem 20 USDT'den ayrı başlar. Parametreler test öncesinde belirlenmiştir.


## 60 günlük ana test

UTC: 2026-10-28 00:00:00+00:00 – 2026-12-27 00:00:00+00:00 (son dahil değil). 16 altcoin; BTC referans, işlem yapılmaz.

Coinler: BASEDUSDT, EDGEUSDT, AZTECUSDT, ROBOUSDT, GENIUSUSDT, BILLUSDT, REUSDT, ZKPUSDT, SKRUSDT, ESPUSDT, TRIAUSDT, INXUSDT, OPNUSDT, ZECUSDT, APRUSDT, CHIPUSDT.

Veri hataları: yok.

### Tam dönem

| Motor | Risk senaryosu | İşlem | Kazanan | Net K/Z USDT | Son bakiye USDT | PF | Max DD % | Tasfiye vekili |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| trend | risk_5x | 72 | 25 | -6,10 | 13,90 | 0.5849 | 31,86 | 0 |
| trend | risk_50cap | 71 | 25 | -6,04 | 13,96 | 0.5921 | 31,88 | 0 |
| trend | risk_50cap_stress | 54 | 20 | -6,26 | 13,74 | 0.4297 | 32,40 | 0 |
| trend | margin5_5x | 34 | 11 | -6,15 | 13,85 | 0.4485 | 32,14 | 0 |
| trend | margin5_50cap | 3 | 1 | -6,39 | 13,61 | 0.1787 | 41,03 | 1 |
| breakout | risk_5x | 117 | 46 | -6,04 | 13,96 | 0.7458 | 36,60 | 0 |
| breakout | risk_50cap | 117 | 46 | -6,15 | 13,85 | 0.7416 | 36,96 | 0 |
| breakout | risk_50cap_stress | 65 | 23 | -6,02 | 13,98 | 0.543 | 30,11 | 0 |
| breakout | margin5_5x | 48 | 20 | -6,25 | 13,75 | 0.717 | 41,91 | 0 |
| breakout | margin5_50cap | 18 | 7 | -6,22 | 13,78 | 0.8156 | 65,73 | 1 |
| range | risk_5x | 26 | 10 | 0,07 | 20,07 | 1.0122 | 9,04 | 0 |
| range | risk_50cap | 26 | 10 | -0,19 | 19,81 | 0.9708 | 9,50 | 0 |
| range | risk_50cap_stress | 10 | 4 | -0,36 | 19,64 | 0.8464 | 7,56 | 0 |
| range | margin5_5x | 26 | 10 | 0,70 | 20,70 | 1.1183 | 9,12 | 0 |
| range | margin5_50cap | 5 | 1 | -7,51 | 12,49 | 0.3746 | 49,04 | 1 |
| hybrid | risk_5x | 71 | 22 | -6,21 | 13,79 | 0.581 | 33,71 | 0 |
| hybrid | risk_50cap | 69 | 22 | -6,05 | 13,95 | 0.588 | 32,89 | 0 |
| hybrid | risk_50cap_stress | 52 | 17 | -6,22 | 13,78 | 0.4296 | 32,20 | 0 |
| hybrid | margin5_5x | 56 | 20 | -7,51 | 12,49 | 0.643 | 46,28 | 0 |
| hybrid | margin5_50cap | 3 | 1 | -6,39 | 13,61 | 0.1787 | 41,03 | 1 |

### İlk %70 (ayrı başlangıç)

| Motor | Risk senaryosu | İşlem | Kazanan | Net K/Z USDT | Son bakiye USDT | PF | Max DD % | Tasfiye vekili |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| trend | risk_5x | 72 | 25 | -6,10 | 13,90 | 0.5849 | 31,86 | 0 |
| trend | risk_50cap | 71 | 25 | -6,04 | 13,96 | 0.5921 | 31,88 | 0 |
| trend | risk_50cap_stress | 54 | 20 | -6,26 | 13,74 | 0.4297 | 32,40 | 0 |
| trend | margin5_5x | 34 | 11 | -6,15 | 13,85 | 0.4485 | 32,14 | 0 |
| trend | margin5_50cap | 3 | 1 | -6,39 | 13,61 | 0.1787 | 41,03 | 1 |
| breakout | risk_5x | 94 | 40 | -3,48 | 16,52 | 0.8174 | 27,71 | 0 |
| breakout | risk_50cap | 94 | 40 | -3,58 | 16,42 | 0.8126 | 28,02 | 0 |
| breakout | risk_50cap_stress | 65 | 23 | -6,02 | 13,98 | 0.543 | 30,11 | 0 |
| breakout | margin5_5x | 48 | 20 | -6,25 | 13,75 | 0.717 | 41,91 | 0 |
| breakout | margin5_50cap | 18 | 7 | -6,22 | 13,78 | 0.8156 | 65,73 | 1 |
| range | risk_5x | 18 | 7 | 0,41 | 20,41 | 1.1043 | 9,04 | 0 |
| range | risk_50cap | 18 | 7 | 0,23 | 20,23 | 1.052 | 9,50 | 0 |
| range | risk_50cap_stress | 9 | 3 | -0,59 | 19,41 | 0.7487 | 7,56 | 0 |
| range | margin5_5x | 18 | 7 | 0,98 | 20,98 | 1.224 | 9,12 | 0 |
| range | margin5_50cap | 5 | 1 | -7,51 | 12,49 | 0.3746 | 49,04 | 1 |
| hybrid | risk_5x | 71 | 22 | -6,21 | 13,79 | 0.581 | 33,71 | 0 |
| hybrid | risk_50cap | 69 | 22 | -6,05 | 13,95 | 0.588 | 32,89 | 0 |
| hybrid | risk_50cap_stress | 52 | 17 | -6,22 | 13,78 | 0.4296 | 32,20 | 0 |
| hybrid | margin5_5x | 56 | 20 | -7,51 | 12,49 | 0.643 | 46,28 | 0 |
| hybrid | margin5_50cap | 3 | 1 | -6,39 | 13,61 | 0.1787 | 41,03 | 1 |

### Son %30 (ayrı başlangıç)

| Motor | Risk senaryosu | İşlem | Kazanan | Net K/Z USDT | Son bakiye USDT | PF | Max DD % | Tasfiye vekili |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| trend | risk_5x | 48 | 21 | -1,43 | 18,57 | 0.8515 | 20,48 | 0 |
| trend | risk_50cap | 48 | 21 | -1,28 | 18,72 | 0.8671 | 20,26 | 0 |
| trend | risk_50cap_stress | 44 | 17 | -4,06 | 15,94 | 0.5586 | 24,18 | 0 |
| trend | margin5_5x | 47 | 21 | 1,13 | 21,13 | 1.07 | 25,54 | 0 |
| trend | margin5_50cap | 5 | 2 | -7,95 | 12,05 | 0.2704 | 39,75 | 1 |
| breakout | risk_5x | 41 | 15 | -2,14 | 17,86 | 0.7577 | 17,56 | 0 |
| breakout | risk_50cap | 41 | 15 | -2,26 | 17,74 | 0.7472 | 18,27 | 0 |
| breakout | risk_50cap_stress | 42 | 12 | -5,36 | 14,64 | 0.4584 | 28,48 | 0 |
| breakout | margin5_5x | 25 | 8 | -6,39 | 13,61 | 0.4205 | 37,96 | 0 |
| breakout | margin5_50cap | 17 | 8 | -9,83 | 10,17 | 0.6487 | 65,13 | 1 |
| range | risk_5x | 8 | 3 | -0,35 | 19,65 | 0.7705 | 5,67 | 0 |
| range | risk_50cap | 8 | 3 | -0,41 | 19,59 | 0.7958 | 6,26 | 0 |
| range | risk_50cap_stress | 1 | 1 | 0,24 | 20,24 | — | 3,18 | 0 |
| range | margin5_5x | 8 | 3 | -0,28 | 19,72 | 0.8144 | 5,93 | 0 |
| range | margin5_50cap | 6 | 1 | -10,04 | 9,96 | 0.2608 | 50,22 | 1 |
| hybrid | risk_5x | 53 | 20 | -3,15 | 16,85 | 0.7275 | 18,96 | 0 |
| hybrid | risk_50cap | 53 | 20 | -3,42 | 16,58 | 0.7098 | 20,25 | 0 |
| hybrid | risk_50cap_stress | 51 | 16 | -5,87 | 14,13 | 0.4903 | 31,00 | 0 |
| hybrid | margin5_5x | 50 | 19 | 0,76 | 20,76 | 1.0375 | 20,59 | 0 |
| hybrid | margin5_50cap | 6 | 3 | -7,15 | 12,85 | 0.36 | 45,51 | 1 |

### Aralık öncesi (ayrı başlangıç)

| Motor | Risk senaryosu | İşlem | Kazanan | Net K/Z USDT | Son bakiye USDT | PF | Max DD % | Tasfiye vekili |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| trend | risk_5x | 72 | 25 | -6,10 | 13,90 | 0.5849 | 31,86 | 0 |
| trend | risk_50cap | 71 | 25 | -6,04 | 13,96 | 0.5921 | 31,88 | 0 |
| trend | risk_50cap_stress | 54 | 20 | -6,26 | 13,74 | 0.4297 | 32,40 | 0 |
| trend | margin5_5x | 34 | 11 | -6,15 | 13,85 | 0.4485 | 32,14 | 0 |
| trend | margin5_50cap | 3 | 1 | -6,39 | 13,61 | 0.1787 | 41,03 | 1 |
| breakout | risk_5x | 82 | 36 | -1,45 | 18,55 | 0.9109 | 26,43 | 0 |
| breakout | risk_50cap | 82 | 36 | -1,55 | 18,45 | 0.9049 | 26,78 | 0 |
| breakout | risk_50cap_stress | 65 | 23 | -6,02 | 13,98 | 0.543 | 30,11 | 0 |
| breakout | margin5_5x | 48 | 20 | -6,25 | 13,75 | 0.717 | 41,91 | 0 |
| breakout | margin5_50cap | 18 | 7 | -6,22 | 13,78 | 0.8156 | 65,73 | 1 |
| range | risk_5x | 15 | 6 | 0,56 | 20,56 | 1.177 | 9,04 | 0 |
| range | risk_50cap | 15 | 6 | 0,42 | 20,42 | 1.117 | 9,50 | 0 |
| range | risk_50cap_stress | 8 | 3 | -0,19 | 19,81 | 0.9006 | 7,56 | 0 |
| range | margin5_5x | 15 | 6 | 1,33 | 21,33 | 1.3929 | 9,12 | 0 |
| range | margin5_50cap | 5 | 1 | -7,51 | 12,49 | 0.3746 | 49,04 | 1 |
| hybrid | risk_5x | 71 | 22 | -6,21 | 13,79 | 0.581 | 33,71 | 0 |
| hybrid | risk_50cap | 69 | 22 | -6,05 | 13,95 | 0.588 | 32,89 | 0 |
| hybrid | risk_50cap_stress | 52 | 17 | -6,22 | 13,78 | 0.4296 | 32,20 | 0 |
| hybrid | margin5_5x | 56 | 20 | -7,51 | 12,49 | 0.643 | 46,28 | 0 |
| hybrid | margin5_50cap | 3 | 1 | -6,39 | 13,61 | 0.1787 | 41,03 | 1 |

### Aralık 1–26 (ayrı başlangıç)

| Motor | Risk senaryosu | İşlem | Kazanan | Net K/Z USDT | Son bakiye USDT | PF | Max DD % | Tasfiye vekili |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| trend | risk_5x | 70 | 30 | -1,07 | 18,93 | 0.9279 | 22,79 | 0 |
| trend | risk_50cap | 70 | 30 | -0,84 | 19,16 | 0.9436 | 22,51 | 0 |
| trend | risk_50cap_stress | 66 | 26 | -4,01 | 15,99 | 0.7195 | 27,67 | 0 |
| trend | margin5_5x | 67 | 29 | 0,47 | 20,47 | 1.0177 | 35,21 | 0 |
| trend | margin5_50cap | 2 | 0 | -7,25 | 12,75 | 0.0 | 40,98 | 1 |
| breakout | risk_5x | 54 | 16 | -6,12 | 13,88 | 0.4672 | 30,58 | 0 |
| breakout | risk_50cap | 54 | 16 | -6,15 | 13,85 | 0.466 | 30,73 | 0 |
| breakout | risk_50cap_stress | 44 | 11 | -6,07 | 13,93 | 0.4174 | 30,33 | 0 |
| breakout | margin5_5x | 8 | 1 | -7,25 | 12,75 | 0.0525 | 36,23 | 0 |
| breakout | margin5_50cap | 5 | 1 | -7,41 | 12,59 | 0.2167 | 45,29 | 0 |
| range | risk_5x | 11 | 4 | -0,51 | 19,49 | 0.778 | 5,70 | 0 |
| range | risk_50cap | 11 | 4 | -0,56 | 19,44 | 0.7964 | 6,22 | 0 |
| range | risk_50cap_stress | 2 | 1 | -0,17 | 19,83 | 0.5799 | 3,34 | 0 |
| range | margin5_5x | 11 | 4 | -0,63 | 19,37 | 0.7514 | 6,53 | 0 |
| range | margin5_50cap | 8 | 2 | -7,87 | 12,13 | 0.5015 | 45,30 | 1 |
| hybrid | risk_5x | 75 | 29 | -4,10 | 15,90 | 0.739 | 24,32 | 0 |
| hybrid | risk_50cap | 76 | 29 | -4,65 | 15,35 | 0.7106 | 25,07 | 0 |
| hybrid | risk_50cap_stress | 54 | 16 | -6,02 | 13,98 | 0.5272 | 31,69 | 0 |
| hybrid | margin5_5x | 24 | 8 | -7,23 | 12,77 | 0.6139 | 39,25 | 0 |
| hybrid | margin5_50cap | 2 | 0 | -6,33 | 13,67 | 0.0 | 31,67 | 1 |

## 26 günlük önceki veriyle karşılaştırma

UTC: 2026-12-01 00:00:00+00:00 – 2026-12-27 00:00:00+00:00 (son dahil değil). 32 altcoin; BTC referans, işlem yapılmaz.

Coinler: BASEDUSDT, EDGEUSDT, AZTECUSDT, ROBOUSDT, GENIUSUSDT, BILLUSDT, REUSDT, ZKPUSDT, SKRUSDT, ESPUSDT, TRIAUSDT, INXUSDT, OPNUSDT, CFGUSDT, ARXUSDT, PRLUSDT, GRVTUSDT, ZECUSDT, MAGMAUSDT, APRUSDT, RAVEUSDT, GWEIUSDT, NIGHTUSDT, SPACEUSDT, BIRBUSDT, ELSAUSDT, OPGUSDT, SLXUSDT, CHIPUSDT, DOSUSDT, PONSUSDT, JCTUSDT.

Veri hataları: yok.

### Tam dönem

| Motor | Risk senaryosu | İşlem | Kazanan | Net K/Z USDT | Son bakiye USDT | PF | Max DD % | Tasfiye vekili |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| trend | risk_5x | 67 | 22 | -6,12 | 13,88 | 0.6045 | 33,79 | 0 |
| trend | risk_50cap | 67 | 22 | -6,11 | 13,89 | 0.6045 | 33,78 | 0 |
| trend | risk_50cap_stress | 54 | 17 | -6,15 | 13,85 | 0.5144 | 33,34 | 0 |
| trend | margin5_5x | 24 | 8 | -6,00 | 14,00 | 0.5186 | 34,20 | 0 |
| trend | margin5_50cap | 2 | 0 | -7,25 | 12,75 | 0.0 | 40,98 | 1 |
| breakout | risk_5x | 71 | 29 | 0,51 | 20,51 | 1.0318 | 17,15 | 0 |
| breakout | risk_50cap | 71 | 29 | 0,02 | 20,02 | 1.0012 | 18,79 | 0 |
| breakout | risk_50cap_stress | 77 | 29 | -4,59 | 15,41 | 0.748 | 36,51 | 0 |
| breakout | margin5_5x | 51 | 18 | -6,83 | 13,17 | 0.7722 | 42,19 | 0 |
| breakout | margin5_50cap | 10 | 4 | -6,00 | 14,00 | 0.6492 | 38,24 | 1 |
| range | risk_5x | 22 | 11 | 2,59 | 22,59 | 1.7294 | 6,19 | 0 |
| range | risk_50cap | 22 | 11 | 2,43 | 22,43 | 1.5377 | 6,76 | 0 |
| range | risk_50cap_stress | 7 | 5 | 1,62 | 21,62 | 3.7731 | 3,17 | 0 |
| range | margin5_5x | 22 | 11 | 3,64 | 23,64 | 1.9706 | 6,30 | 0 |
| range | margin5_50cap | 16 | 7 | 0,44 | 20,44 | 1.02 | 28,78 | 2 |
| hybrid | risk_5x | 79 | 27 | -6,02 | 13,98 | 0.6754 | 38,69 | 0 |
| hybrid | risk_50cap | 79 | 27 | -6,09 | 13,91 | 0.6727 | 38,99 | 0 |
| hybrid | risk_50cap_stress | 56 | 18 | -6,17 | 13,83 | 0.5095 | 30,85 | 0 |
| hybrid | margin5_5x | 8 | 0 | -7,48 | 12,52 | 0.0 | 37,38 | 0 |
| hybrid | margin5_50cap | 2 | 0 | -7,61 | 12,39 | 0.0 | 38,03 | 1 |

### İlk %70 (ayrı başlangıç)

| Motor | Risk senaryosu | İşlem | Kazanan | Net K/Z USDT | Son bakiye USDT | PF | Max DD % | Tasfiye vekili |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| trend | risk_5x | 67 | 22 | -6,12 | 13,88 | 0.6045 | 33,79 | 0 |
| trend | risk_50cap | 67 | 22 | -6,11 | 13,89 | 0.6045 | 33,78 | 0 |
| trend | risk_50cap_stress | 54 | 17 | -6,15 | 13,85 | 0.5144 | 33,34 | 0 |
| trend | margin5_5x | 24 | 8 | -6,00 | 14,00 | 0.5186 | 34,20 | 0 |
| trend | margin5_50cap | 2 | 0 | -7,25 | 12,75 | 0.0 | 40,98 | 1 |
| breakout | risk_5x | 51 | 22 | 0,94 | 20,94 | 1.0836 | 10,19 | 0 |
| breakout | risk_50cap | 51 | 22 | 0,53 | 20,53 | 1.0466 | 11,39 | 0 |
| breakout | risk_50cap_stress | 52 | 23 | 0,52 | 20,52 | 1.046 | 11,77 | 0 |
| breakout | margin5_5x | 41 | 17 | -0,45 | 19,55 | 0.9807 | 32,60 | 0 |
| breakout | margin5_50cap | 10 | 4 | -6,00 | 14,00 | 0.6492 | 38,24 | 1 |
| range | risk_5x | 18 | 10 | 2,91 | 22,91 | 2.0082 | 6,19 | 0 |
| range | risk_50cap | 18 | 10 | 2,67 | 22,67 | 1.7554 | 6,76 | 0 |
| range | risk_50cap_stress | 6 | 5 | 1,78 | 21,78 | 5.1892 | 3,17 | 0 |
| range | margin5_5x | 18 | 10 | 3,95 | 23,95 | 2.2843 | 6,30 | 0 |
| range | margin5_50cap | 12 | 6 | 4,69 | 24,69 | 1.3264 | 25,26 | 1 |
| hybrid | risk_5x | 69 | 26 | -4,59 | 15,41 | 0.7158 | 33,66 | 0 |
| hybrid | risk_50cap | 69 | 26 | -4,66 | 15,34 | 0.7127 | 33,95 | 0 |
| hybrid | risk_50cap_stress | 54 | 19 | -5,52 | 14,48 | 0.5378 | 28,52 | 0 |
| hybrid | margin5_5x | 8 | 0 | -7,48 | 12,52 | 0.0 | 37,38 | 0 |
| hybrid | margin5_50cap | 2 | 0 | -7,61 | 12,39 | 0.0 | 38,03 | 1 |

### Son %30 (ayrı başlangıç)

| Motor | Risk senaryosu | İşlem | Kazanan | Net K/Z USDT | Son bakiye USDT | PF | Max DD % | Tasfiye vekili |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| trend | risk_5x | 26 | 8 | -2,30 | 17,70 | 0.6435 | 16,61 | 0 |
| trend | risk_50cap | 26 | 8 | -2,60 | 17,40 | 0.6114 | 16,87 | 0 |
| trend | risk_50cap_stress | 26 | 8 | -3,13 | 16,87 | 0.5273 | 18,44 | 0 |
| trend | margin5_5x | 25 | 5 | -6,29 | 13,71 | 0.5145 | 41,18 | 0 |
| trend | margin5_50cap | 12 | 4 | -9,92 | 10,08 | 0.6144 | 64,10 | 2 |
| breakout | risk_5x | 25 | 8 | -1,94 | 18,06 | 0.6714 | 16,46 | 0 |
| breakout | risk_50cap | 25 | 8 | -2,19 | 17,81 | 0.6417 | 17,64 | 0 |
| breakout | risk_50cap_stress | 24 | 8 | -3,12 | 16,88 | 0.4517 | 20,33 | 0 |
| breakout | margin5_5x | 10 | 0 | -6,20 | 13,80 | 0.0 | 31,01 | 0 |
| breakout | margin5_50cap | 3 | 0 | -10,29 | 9,71 | 0.0 | 51,45 | 1 |
| range | risk_5x | 4 | 1 | -0,32 | 19,68 | 0.5301 | 3,52 | 0 |
| range | risk_50cap | 4 | 1 | -0,21 | 19,79 | 0.7582 | 5,08 | 0 |
| range | risk_50cap_stress | 1 | 0 | -0,15 | 19,85 | 0.0 | 3,13 | 0 |
| range | margin5_5x | 4 | 1 | -0,32 | 19,68 | 0.5301 | 3,52 | 0 |
| range | margin5_50cap | 4 | 1 | -4,25 | 15,75 | 0.4548 | 33,10 | 1 |
| hybrid | risk_5x | 30 | 6 | -5,07 | 14,93 | 0.3563 | 30,99 | 0 |
| hybrid | risk_50cap | 26 | 3 | -6,05 | 13,95 | 0.209 | 30,25 | 0 |
| hybrid | risk_50cap_stress | 29 | 6 | -5,64 | 14,36 | 0.2577 | 30,62 | 0 |
| hybrid | margin5_5x | 18 | 5 | -5,34 | 14,66 | 0.4894 | 31,55 | 0 |
| hybrid | margin5_50cap | 8 | 3 | -6,69 | 13,31 | 0.6197 | 44,31 | 2 |

## Tekrar çalıştırma

```bash
python -m unittest -v test_bes6
python bes6.py --days 60 --end 2026-12-27 --cache cache60 --output results60
python bes6.py --days 26 --end 2026-12-27 --cache cache26 --recent-only --output results26
```

Veri kaynağı: [Bitget tarihi mumlar](https://www.bitget.com/legacy-docs/uta/public/Get-History-Candle-Data), [funding geçmişi](https://www.bitget.com/legacy-docs/uta/public/Get-History-Funding-Rate). Funding API geçmişi sınırlı; tarihler yaşlandığında doğrulanmış yerel önbellek gereklidir. Veri eksikliği normalde hata verir. Sonuçların ayrıntılı JSON çıktısı ve işlem bazlı CSV'ler yerelde üretilir. Hiçbir API anahtarı veya gerçek para kullanılmaz.
