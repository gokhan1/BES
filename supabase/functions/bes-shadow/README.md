# BES • Supabase gölge taraması

SOL/USDT vadeli, Gate ve Bitget. Bu işlev Telegram mesajı veya emir göndermez. 15 dk ana mum kapanmış 5 dk verilerinden oluşur. Saatlik yön, hacim, ATR, maliyet ve ilk temas denetimi worker/scalp.mjs kurallarını kullanır. Açık mum yalnız geç kalmış planı reddeder. Giriş sonu kapanıştan 30 dakika sonra, sanal tutma süresi en çok 60 dakika. Kâr kanıtlanmadı.

## Kurulum

1. Node 24 ile bu dizinde `node --test server.test.mjs` çalıştırın.
2. Supabase Free projesinde bes-shadow işlevine index.js yükleyin. JWT doğrulaması açık kalmalı. Aynı projenin anon public JWT değerini yalnız Vault içinde bes_shadow_anon adıyla saklayın. Servis rolü kullanmayın. Eski JWT desteğinin 2027 başında kaldırılacağı duyuruldu. Geçişten önce uyumluluğu tekrar sınayın.
3. cron.sql hedefini kendi projenizle eşleştirip proje sahibi olarak çalıştırın. İkinci doğrulama olarak 60 saniyelik tek kullanımlık bilet gerekir. Bileti ve istek başlıklarını paylaşmayın. Her iki özel tabloda RLS açıktır.

## İşletim

UTC dakika 01/16/31/46. Günde 96 çağrı, en çok 384 borsa isteği. Kapanış başına tek kayıt. Başarısız dönemi sonradan doldurmaz. HTTP 429 için en az 15 dk, diğer HTTP hatalarında en az 1 saat bekler. Kayıtlar 48 saat sonra sonraki çalışmada temizlenir. Sonuç geçmiş kaydıdır. Yeni bildirim için tekrar fiyat ve temas denetimi gerekir.

    select bucket,started,finished,result from bes_private.runs order by bucket desc limit 3;

Durdurmak için

    select cron.unschedule('bes-shadow-15');

GitHub zamanlayıcısı ve tek Telegram dinleyicisi değişmez. Cloudflare bağlantısı ve ortak teslim kilidi doğrulanmadan ikinci gönderici açmayın.
