# BES Bot

Bitget Unified Trading Account (UTA) V3 üzerinde vadeli işlem stratejisi ve spot botu. Futures workflow’u her 5 dakikada bir çalışır; spot taraması GitHub Actions ile 15 dakikada bir yapılabilir.

## Strateji
- Futures botu her 5 dakikada bir çalışır; yalnızca kapanmış 5 dakikalık mumlarla EMA 9/21/50, hızlı MACD (6/13/5), RSI 7, Bollinger konumu ve hacim teyidinden birleşik skor üretir. Skor eşiği 0.55’tir.
- Futures canlı işlem limiti: işlem başına 5 USDT teminat (25x ile yaklaşık 125 USDT nominal), en fazla 3 açık pozisyon / toplam 15 USDT teminat; SL = 1.5×ATR, TP = 2.5×ATR. Spot ile aynı %1 iz süren stop borsada native UTA trailing emri olarak çalışır.
- Ters sinyal gelirse mevcut pozisyon kapatılır.

## Bitget API kurulumu
1. Hesabın UTA modunda olduğundan emin ol ve UTA için API Key oluştur. GitHub workflow V3 uç noktalarını kullanır.
2. API Key izinlerinde `Unified account management` için read/write, `Unified account trade` için read/write ve spot emirleri için gerekli `Spot trade` read/write izinlerini aç. Withdraw izni verme.
3. GitHub deposunda **Settings → Secrets and variables → Actions** bölümüne aynı API kaydından alınan `BITGET_API_KEY`, `BITGET_SECRET`, `BITGET_PASSPHRASE` değerlerini ekle. API Key, Bitget isteğindeki `ACCESS-KEY` başlığına gönderilir; ayrı bir “Access Key” alanı yoktur.
4. Telegram raporu için `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` secret’larını ekle.
5. Actions sekmesinde **BES Bot** ve **BES Spot Bot** workflow’larını etkin tut. Futures workflow’u 5 dakikada bir canlı emir modunda (`BES_DRY_RUN=0`), Spot workflow’u da canlı emirler için yapılandırılmıştır.

## Telegram spot komutları
`TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` tanımlı olmalıdır. Spot botu yalnızca bu kimlikle eşleşen özel sohbetten gelen `/help`, `/status`, `/balance`, `/positions`, `/pause` ve `/resume` komutlarını kabul eder. Komutlar Telegram `getUpdates` ile alındığından botta webhook tanımlı olmamalıdır. Railway’de komutlar botun kontrol döngüsünde; GitHub Actions kullanımında sonraki 15 dakikalık çalıştırmada işlenir.

`/pause` yeni spot alımlarını durdurur; takip edilen pozisyonların iz süren stop satışları devam eder. `/resume` yeni alımları yeniden açar; sinyal ve risk kontrollerini atlamaz. `/positions` botun state dosyasında takip ettiği spot pozisyonları gösterir.

Spot bot, kontrol anında son 15 dakikalık mumun fiyatı açılışının üzerindeyse alım sinyali üretir. Her pozisyonda başlangıç stopu giriş fiyatının %1 altındadır; stop, görülen en yüksek fiyattan %1 aşağısına doğru yalnızca yukarı taşınır. Sabit kâr hedefi yoktur. Stop, botun kontrol döngüsünde izlenir; borsaya önceden stop emri gönderilmez. Bot, takip ettiği coin bakiyesini her kontrolde borsayla eşleştirir; kullanıcı coin'i manuel kapatırsa pozisyon state kaydı temizlenir. Alım öncesi coin bakiyesi de state'e yazılarak kullanıcının önceden tuttuğu coinlerin bot pozisyonu sanılması önlenir.

## Railway sürekli çalışma
`railway_bot.py`, tüm pariteleri varsayılan olarak 15 dakikada bir tarar; mevcut pozisyonları da her döngüde izler. Açık pozisyon varken yeni coin alımları, kullanılabilir bakiye en az işlem tutarını karşılıyor ve toplam açık pozisyon bütçesinde yer varsa yapılır. Her alış en az 5 USDT'dir; bakiye 50 USDT üzerindeyken tüm açık pozisyonların toplam üst sınırı sermayenin %25'idir. 50 USDT üzeri sermayede BTC/ETH yeni alım için atlanır. Sermaye 500 USDT'nin altındayken aday alış miktarı en az 0.05 coin üretmiyorsa o parite atlanır. `BES_RUN_INTERVAL_SECONDS` boşta tarama aralığını, `BES_POSITION_CHECK_INTERVAL_SECONDS` açık pozisyon kontrol aralığını belirler (varsayılanları sırasıyla 900 ve 60 saniye; ikisi de en az 60 saniye). Railway’de bu repoyu Dockerfile ile deploy et; Worker hizmet türünde çalıştır. Railway Variables: `BITGET_API_KEY`, `BITGET_SECRET`, `BITGET_PASSPHRASE`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `BES_DRY_RUN=0`, `BES_SPOT_TRADE_AMOUNT=5`, `BES_SPOT_TRAILING_STOP_PCT=0.01`. `BES_SPOT_STATE_FILE` kalıcı hacme bağlı bir dosya yolu olabilir; aksi halde pozisyon takip durumu servis yeniden başlatıldığında kaybolabilir. Stop borsaya canlı emir olarak gönderilmez; Railway çalışır durumda değilse veya fiyat kontroller arasında stop seviyesini aşıp geri dönerse bot bunu kaçırabilir.

## Telegram hesap/PnL raporu
Rapor, coin bazında açık futures miktarı, yönü, giriş/mark fiyatı ve anlık PnL'yi; açık futures PnL toplamını; UTC gününün kapanmış futures pozisyon net PnL'sini (ücret ve funding dahil); ayrıca UTA asset listesindeki coin miktarı ve yaklaşık güncel USD değerini gösterir. Bitget'in asset endpoint'i UTA varlıklarını listeler ve `usdValue` USD cinsindendir.

Spot PnL için GitHub Actions secret'ı olarak `BES_SPOT_AVG_COSTS` ekleyebilirsin. Değeri coin başına ortalama alış fiyatını USD olarak içeren JSON nesnesidir; örneğin `{"BTC":52000,"ETH":2800}`. Bu değerleri repoya ekleme. Maliyet girilmeyen coinlerin miktarı ve güncel USD değeri raporlanır, PnL'si hesaplanmaz. Ortalama maliyet, mevcut bakiyeye karşılık gelen alış maliyetini yansıtmalıdır.

## Dry-run ve canlı emirler
Futures workflow’u canlı modda çalışır; Telegram raporunda emir modu belirtilir. Her pozisyonun teminat hedefi 5 USDT ve kaldıracı 25x’tir; toplam teminat 15 USDT ve açık pozisyon sayısı 3 ile sınırlıdır. Emir açılışında borsaya ATR tabanlı SL/TP ve Spot botla aynı yüzde bazlı (%1 varsayılanı) native iz süren stop gönderilir. `BES_FUTURES_TRAILING_STOP_PCT` ile iz süren stop oranı ayarlanabilir; oran varsayılanı `0.01`’dir. İz süren emir UTA V3 `trailing_stop` strateji emridir ve pozisyon/stop emirleri takip edilerek yinelenen emirlerin açılması engellenir. `BES_DRY_RUN=1` ile futures emirleri simüle edilebilir. Spot workflow’u canlı moda ayarlıdır: her alım 5 USDT’dir. Toplam sermaye 50 USDT veya altındaysa açılabilecek toplam spot pozisyon maliyeti tüm sermayeyle sınırlandırılır; sermaye 50 USDT üzerindeyse açık pozisyonların toplamı sermayenin %25’iyle sınırlandırılır. Spot bot yeni alımları yalnızca Telegram komut kanalı doğrulandığında, yeterli USDT ve strateji sinyali olduğunda gönderir; satışlar iz süren stop kuralına göre yapılır.

Bitget API Key’de IP kısıtlaması açıksa GitHub-hosted runner IP’leri değişebildiğinden erişim başarısız olabilir. Sabit çıkış IP’si olan bir runner kullan veya Bitget’in IP whitelist gerekliliklerini kendi güvenlik politikanla uyumlu şekilde ayarla.

## Risk uyarısı
Vadeli işlemler ve spot alım-satım kayıp riski taşır. Bu bot yatırım tavsiyesi değildir.
