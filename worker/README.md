# BES aşama değerlendirmesi ve elle tarama

Python tarafında `python radar/bes_live_radar.py --out report.json` ile gönderimsiz taranır. Mevcut haberler ve zamanlama korunur. Yeni alan ilk üç normal aday ve bir aşırı hareket için hesaplanır. Mevcut aday listelerinin dışındaki pariteler sınıflandırılmaz. Kaynak gecikirse yeni fiyat bildirimi atlanır.

Her kapanıştan önceki 70 günlük, 32 saatlik ve 49 beş dakikalık eksiksiz OHLC ve işlem tutarı gerekir. Saatler UTC hizalıdır. Pazartesi başlayan haftalar, 4 saat ve 15 dakika yalnız tamamlanan gruplardan hesaplanır. Son 20 günlük aralık, son kapanan günü içermez. Bu aralığın en düşük fiyatı önceki 69 günün zirvesinden en az %40 aşağıdaysa ve en yüksek/en düşük oranı en fazla 1,65 ise uzun dip adayıdır. Son gün bu aralığın zirvesini kesin olarak aşmalı ve son tam hafta bir önceki haftadan yüksek kapanmalıdır. Bu eşikler deneysel gözlem kurallarıdır.

Son 24 kapanmış saatte en az 1 milyon kotasyon hacmi gerekir. 4 saatlik ve 1 saatlik kapanışlar üç dönem öncesinden yüksek, son 5 dakikalık hacim önceki 12 mum ortalamasının en az 1,8 katı ve son 15 ve 5 dakika kapanışları önceki dört çeyrek saatin direncini geçmiş olmalıdır. Dirençten %4, 15 dakikada %6 veya saatte %12 üstü geç kalınmış sayılır. Geri çekilmede 4 saat artı, 15 dakikalık getiri eksi ve fiyat destek üstünde olmalıdır. Koşullar olasılık, garanti veya emir değildir.

## Worker

`stage.mjs` ek modüldür. `node worker/attach.mjs /path/to/161319cb.mjs` yalnız beklenen eski sürümle birleştirir. Mevcut KV, erişim engelleri ve 5 dakikalık Cron korunur. Kraken USD spottur. SOL, ETH ve XRP sırasıyla döner. Otomatik tarama her turda bir pariteye bakar ve KV'de report.stage tutar. Elle tarama yalnız Gate SOL_USDT vadeli verisini kontrol eder. Erişim engelinde spot veri ile doldurulmaz. Otomatik bildirim kuyruğuna girmez. Worker MODE=dry kalır. GitHub üretim bildirimleri ayrı devam eder.

Yeni bir kurulumda webhook kapalı başlatılır. Mevcut bot ile getMe, getWebhookInfo, getMyCommands ve polling sorumlusu doğrulanmadan alıcı değiştirilmemelidir. Webhook'u değiştirme veya menüye otomatik yazma bu kodun parçası değildir. Var olan alıcı varsa oradan güvenli yönlendirme yapılır. Cloudflare bes-radar-test → Settings → Runtime variables and secrets bölümünde Production Secret olarak TELEGRAM_CHAT_ID ve güçlü, benzersiz WEBHOOK_SECRET (en az 32 karakter) tanımlanmalıdır. BOT_USERNAME bot adına hitap edilen komutlar içindir. GitHub secret'larını taşımayın. Token sohbetlere, kodlara ya da loglara konmaz. Telegram webhook yanıtı sendMessage yöntemini içerir, doğrudan yanıt için Worker bot token'ına gerek yoktur. Ayrı bildirimler için TELEGRAM_BOT_TOKEN gerekir. Yalnız güvenli test tamamlandıktan sonra HTTPS /telegram adresi ve komut menüsü etkinleştirilir. Webhook secret başlığı eşleşmeli, max_connections=1 olmalıdır. Eski alıcı ve ayarlar güvenli şekilde yedeklenmelidir.

Tek izinli sohbet, en fazla 120 komut/gün, 4 saniyelik komut ve 5 dakikalık tarama beklemesi. Son otomatik tarama bu zaman diliminde bitmediyse veya döngünün ilk 100 saniyesi ya da son 60 saniyesindeyse tarama başlamaz. İki dakikadan eski güncellemeler reddedilir. Güncelleme numarası işlem öncesi kaydedilir. KV bölgesel gecikmede kesin tek teslim sağlamaz. Başarısız yanıtın yeniden gönderilmesindense tekrar engelleme önceliklidir. Tercihen tek özel sohbet kullanın. Telegram komutları /tara, /durum, /takip, /haber (kaynak zamanları), /radar, /yardim.

## Doğrulama

    python -m unittest discover -s radar
    node --test worker/test.mjs
    node worker/live-test.mjs

Son komut Telegram'a bağlanmaz. Yerel sahte kimlik doğrulama ve Gate bekleme durumunu kullanır. Üretim anahtarlarını gerektirmez.

## Gir-çık araştırması ve Free sürümü

Python tarafında yalnız deneysel aday bildirimi açık. BES_SCALP=off kapatır. Worker varsayılan kapalı. Python 3 ve Node 20+ ile depo kökünde `python radar/bes_live_radar.py --scalp` gönderimsiz SOLUSDT Bitget vadeli önizlemesi yapar. BES_SCALP=watch aynı seçeneği açar. Anlık mum yalnız geç kalmış adayı eler. Bildirimdeki 1R ara seviyedir, test çıkışı 2R olur. Yalnız --send ile ayrıca bildirim gönderilebilir. Otomatik iş akışı değiştirilmedi. Worker SCALP=watch iken yalnız mevcut vadeli taramada eksiksiz fiyat, spread ve mum bulunan pariteye ek hesap yapar. KV report.Gate.scalp veya report.Bitget.scalp alanı kullanılır. Kraken spot bundan hariçtir. Worker yeni bir Telegram gönderimi yapmaz. /tara Gate SOL_USDT vadeli fiyatlarını denetler. Canlı modül fiyat gözlemidir. Gerçek pozisyon açmaz, cüzdan tutmaz.

`python radar/bes_scalp.py` son 7200 Bitget SOLUSDT mumunu 70/30 ayırıp iki dönemi ayrı 20 USDT ile sınar. Ana karar kapanmış 15 dk mumunda alınır. Son 48 eksiksiz 5 dk mumundan UTC hizalı 16 adet 15 dk mum hesaplanır. Bir saatlik kapanış yönü ve yardımcı 5 dk teyidi, 1,4 kat 15 dk hacim, 14 mum ATR ve 12 mum sınırı kullanılır. İlk 30 dk temas, girişten itibaren en çok 60 dk, giriş mumunda hedef sayılmaz, belirsizlikte stop önce. Tek pozisyon, azami %20 marj ve 5x, işlem başına %0,5 veya 0,10 USDT, UTC gününde 6 işlem ve 0,60 USDT net zarar bütçesi. Fiyat boşluğu sınırı aşabilir. Likidasyon, emir sırası ve gerçek geçmiş spread modellenmedi. Gidiş dönüş maliyet varsayımı toplam 24 baz puan (12 komisyon, 4 spread, 6 kayma, 2 fonlama payı). Anlık gözlem gerçek spread kullanır. Fiyat seviyeleri teoriktir. Net K/Z ve düşüş USDT, PF toplam kazanç / mutlak toplam zarar.

Eski 5 dk modelinin 6–31 Aralık 2026 00.40 UTC örneğinde ilk 37 işlem net −1,623 PF 0,233 düşüş 1,829. Ayrı son dönem 8 işlem net −0,327 PF 0,208 düşüş 0,339. İki kat maliyetle son dönem −0,458 PF 0,048 düşüş 0,458. Kârlılık doğrulanmadı.

`node worker/attach.mjs worker/base.mjs` ürettiği worker-built.mjs dosyasını yayın için kullanır. Saatlik ve günlük kapanışlar yalnız aynı kapanış zamanında yeniden kullanılır. Sıradaki kapanışta veri yoksa değerlendirme yapılmaz. GitHub Actions tetiklenmez.

Telegram kurulumu için mevcut bot yöneticisi güvenli ortamında getMe, getWebhookInfo ve getMyCommands durumunu kontrol etsin. Token veya webhook adresini paylaşmayın. URL boş olsa da çalışan getUpdates süreci varsa ikinci alıcı açmayın. Mevcut alıcı varsa yalnız yeni /tara komutunu doğrulanmış POST olarak Worker'a aktarın ve dönen sendMessage yanıtını bir kez işleyin. Mevcut komutları koruyun. Alıcı yoksa önce Worker HTTPS adresini etkinleştirin, ardından setWebhook ile /telegram, secret_token ve max_connections=1 kullanın. Eski ayarların güvenli bir kopyasını saklayın. /durum ve /tara yanıtı doğrulandıktan sonra menüye ekleyin. Geri dönüşte yalnız yeni yönlendirmeyi kaldırın veya eski webhook'u geri yükleyin. Bekleyen güncellemeleri silmeyin.


## 15 dakika sürümü

Gönderim öncesi açık 15 dk mumu yalnız veto için okunur. Bölgeye, ilk hedefe veya ötesine gelmiş aday iptal edilir. 30 dk pencerenin en az 15 dk 30 saniyesi kalmalıdır. Mesajın ulaşma süresi garanti edilmez. Kırılım ve geri çekilme eşikleri kapanışla sabitlenir. /tara sadece Gate SOL_USDT vadeli kontrolüdür. Kraken referansı yalnız iç kayıtta kalır.

6–31 Aralık 2026 01.15 UTC aynı 7200 SOLUSDT mumuyla 5 dk eski sürüm 45 işlemde −1,749 USDT, PF 0,273 ve 2,018 düşüş. 15 dk sürüm 5 dk insan gecikmesiyle 12 işlemde −0,968 USDT, PF 0,055 ve 0,968 düşüş. Ayrı son %30 döneminde eski 9 işlem −0,237, yeni 4 işlem −0,397. Son dönemde çift maliyette risk boyutu da azaldığından dört stop toplamı aynı. 10 dk gecikmede üç işlem −0,299. Kârlılık gösterilmedi. Anlık spread geçmişte sabit tahmin edildi. Geçmiş test giriş bölgesinde merkeze erişmeyen temasları atlar. Hedefe önce mi ulaşıldığı belirsiz ilk temas mumunda işlem açmaz. GitHub zamanlayıcı gecikmeleri nedeniyle canlı gözlemler birebir tekrarlanamaz.
