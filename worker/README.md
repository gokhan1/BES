# BES aşama değerlendirmesi ve elle tarama

Python tarafında `python radar/bes_live_radar.py --out report.json` ile gönderimsiz taranır. Mevcut haberler ve zamanlama korunur. Yeni alan ilk üç normal aday ve bir aşırı hareket için hesaplanır. Mevcut aday listelerinin dışındaki pariteler sınıflandırılmaz. Kaynak gecikirse yeni fiyat bildirimi atlanır.

Her kapanıştan önceki 70 günlük, 32 saatlik ve 49 beş dakikalık eksiksiz OHLC ve işlem tutarı gerekir. Saatler UTC hizalıdır. Pazartesi başlayan haftalar, 4 saat ve 15 dakika yalnız tamamlanan gruplardan hesaplanır. Son 20 günlük aralık, son kapanan günü içermez. Bu aralığın en düşük fiyatı önceki 69 günün zirvesinden en az %40 aşağıdaysa ve en yüksek/en düşük oranı en fazla 1,65 ise uzun dip adayıdır. Son gün bu aralığın zirvesini kesin olarak aşmalı ve son tam hafta bir önceki haftadan yüksek kapanmalıdır. Bu eşikler deneysel gözlem kurallarıdır.

Son 24 kapanmış saatte en az 1 milyon kotasyon hacmi gerekir. 4 saatlik ve 1 saatlik kapanışlar üç dönem öncesinden yüksek, son 5 dakikalık hacim önceki 12 mum ortalamasının en az 1,8 katı ve son 15 ve 5 dakika kapanışları önceki dört çeyrek saatin direncini geçmiş olmalıdır. Dirençten %4, 15 dakikada %6 veya saatte %12 üstü geç kalınmış sayılır. Geri çekilmede 4 saat artı, 15 dakikalık getiri eksi ve fiyat destek üstünde olmalıdır. Koşullar olasılık, garanti veya emir değildir.

## Worker

`stage.mjs` ek modüldür. `node worker/attach.mjs /path/to/161319cb.mjs` yalnız beklenen eski sürümle birleştirir. Mevcut KV, erişim engelleri ve 5 dakikalık Cron korunur. Kraken USD spottur. SOL, ETH ve XRP sırasıyla döner. Otomatik tarama her turda bir pariteye bakar ve KV'de report.stage tutar. Elle tarama bir sonraki paritenin o andaki son kapalı mumlarını yeniden çeker. Otomatik bildirim kuyruğuna girmez. Worker MODE=dry kalır. GitHub üretim bildirimleri ayrı devam eder.

Webhook kapalı başlatılır. Mevcut bot ile getMe, getWebhookInfo, getMyCommands ve polling sorumlusu doğrulanmadan alıcı değiştirilmemelidir. Webhook'u değiştirme veya menüye otomatik yazma bu kodun parçası değildir. Var olan alıcı varsa oradan güvenli yönlendirme yapılır. Cloudflare bes-radar-test → Settings → Runtime variables and secrets bölümünde Production Secret olarak TELEGRAM_CHAT_ID ve güçlü, benzersiz WEBHOOK_SECRET (en az 32 karakter) tanımlanmalıdır. BOT_USERNAME bot adına hitap edilen komutlar içindir. GitHub secret'larını taşımayın. Token sohbetlere, kodlara ya da loglara konmaz. Telegram webhook yanıtı sendMessage yöntemini içerir, doğrudan yanıt için Worker bot token'ına gerek yoktur. Ayrı bildirimler için TELEGRAM_BOT_TOKEN gerekir. Yalnız güvenli test tamamlandıktan sonra HTTPS /telegram adresi ve komut menüsü etkinleştirilir. Webhook secret başlığı eşleşmeli, max_connections=1 olmalıdır. Eski alıcı ve ayarlar güvenli şekilde yedeklenmelidir.

Tek izinli sohbet, en fazla 120 komut/gün, 4 saniyelik komut ve 5 dakikalık tarama beklemesi. Son otomatik tarama bu zaman diliminde bitmediyse veya döngünün ilk 100 saniyesi ya da son 60 saniyesindeyse tarama başlamaz. İki dakikadan eski güncellemeler reddedilir. Güncelleme numarası işlem öncesi kaydedilir. KV bölgesel gecikmede kesin tek teslim sağlamaz. Başarısız yanıtın yeniden gönderilmesindense tekrar engelleme önceliklidir. Tercihen tek özel sohbet kullanın. Telegram komutları /tara, /durum, /takip, /haber (kaynak zamanları), /radar, /yardim.

## Doğrulama

    python -m unittest discover -s radar
    node --test worker/test.mjs
    node worker/live-test.mjs

Son komut Telegram'a bağlanmaz. Yerel sahte kimlik doğrulama ve açık Kraken API'sini kullanır. Üretim anahtarlarını gerektirmez.
