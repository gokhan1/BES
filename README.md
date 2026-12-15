# BES Bot

Bitget Unified Trading Account (UTA) V3 üzerinde BTC, ETH ve SOL USDT vadeli işlemleri için Long/Short stratejisi. GitHub Actions her 15 dakikada bir çalışır ve Telegram’a durum raporu gönderebilir.

## Strateji
- 15 dakikalık mumlar; EMA 20/50/200, MACD, RSI, Bollinger konumu ve hacim teyidinden birleşik skor üretir. Skor eşiği 0.55’tir.
- 10x kaldıraç hedefi, işlem başı %3 risk, SL = 1.5×ATR, TP = 2.5×ATR.
- Ters sinyal gelirse mevcut pozisyon kapatılır.

## Bitget API kurulumu
1. Hesabın UTA modunda olduğundan emin ol ve UTA için API Key oluştur. GitHub workflow V3 uç noktalarını kullanır.
2. API Key izinlerinde `Unified account management` için read/write, `Unified account trade` için read/write izinlerini aç. Bunlar hesap/ayar okuma, kaldıraç ayarı ve futures emirleri içindir. Withdraw izni verme.
3. GitHub deposunda **Settings → Secrets and variables → Actions** bölümüne aynı API kaydından alınan `BITGET_API_KEY`, `BITGET_SECRET`, `BITGET_PASSPHRASE` değerlerini ekle. API Key, Bitget isteğindeki `ACCESS-KEY` başlığına gönderilir; ayrı bir “Access Key” alanı yoktur.
4. Telegram raporu için `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` secret’larını ekle.
5. Actions sekmesinde **BES Bot** workflow’unu etkin tut. Workflow `BES_DRY_RUN=1` ile yapılandırılmıştır.

## Telegram hesap/PnL raporu
Rapor, coin bazında açık futures miktarı, yönü, giriş/mark fiyatı ve anlık PnL'yi; açık futures PnL toplamını; UTC gününün kapanmış futures pozisyon net PnL'sini (ücret ve funding dahil); ayrıca UTA asset listesindeki coin miktarı ve yaklaşık güncel USD değerini gösterir. Bitget'in asset endpoint'i UTA varlıklarını listeler ve `usdValue` USD cinsindendir.

Spot PnL için GitHub Actions secret'ı olarak `BES_SPOT_AVG_COSTS` ekleyebilirsin. Değeri coin başına ortalama alış fiyatını USD olarak içeren JSON nesnesidir; örneğin `{"BTC":52000,"ETH":2800}`. Bu değerleri repoya ekleme. Maliyet girilmeyen coinlerin miktarı ve güncel USD değeri raporlanır, PnL'si hesaplanmaz. Ortalama maliyet, mevcut bakiyeye karşılık gelen alış maliyetini yansıtmalıdır.

## Dry-run ve canlı emirler
`BES_DRY_RUN=1` iken bot public market verisini ve yetkili read-only hesap verisini okur; tüm `POST`/yazma istekleri API istemcisi tarafından engellenir. Kaldıraç değiştirmez ve emir göndermez. Canlı moda geçirmek için workflow’daki değeri `0` yapmak gerekir. Bu değişiklik gerçek emir ve kaldıraç ayarlarına izin verir; önce dry-run raporlarını kontrol et.

Bitget API Key’de IP kısıtlaması açıksa GitHub-hosted runner IP’leri değişebildiğinden erişim başarısız olabilir. Sabit çıkış IP’si olan bir runner kullan veya Bitget’in IP whitelist gerekliliklerini kendi güvenlik politikanla uyumlu şekilde ayarla.

## Risk uyarısı
Vadeli işlemler ve kaldıraç yüksek kayıp riski taşır. Bu bot yatırım tavsiyesi değildir.
