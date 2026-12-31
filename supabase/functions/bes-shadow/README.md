# BES • Supabase gölge taraması
Yalnız SOL/USDT vadeli. Telegram ve emir bağlantısı yok. Gate ve Bitget için kapanmış 5 dk verileri 15 dk mumlara birleştirilir. Saatlik yön, hacim, ATR, maliyet, likidite ve ilk temas kuralları worker/scalp.mjs sürümünden alınmıştır. Açık mum yalnız geç kalmış adayı reddeder. 30 dk giriş süresi, 60 dk azami sanal tutma. Kâr kanıtlanmadı.

Node 24 ile node --test server.test.mjs çalıştırın. Supabase Free üzerinde bes-shadow işlevine index.js yüklenir. Özel doğrulama yalnız bu işlevde geçerlidir. Gateway JWT yerine veritabanındaki tek kullanımlık 60 saniyelik bilet doğrulanır. Bileti veya başlıkları paylaşmayın. cron.sql içindeki adresi kendi projenize göre doğrulayın. Sadece proje sahibi çalıştırır. PostgreSQL bağlantısı Supabase ortamından gelir.

UTC dakika 01/16/31/46. Günde 96 çağrı, en çok 384 borsa isteği. Aynı kapanışa ikinci kayıt yok. Başarısız dönemi sonradan doldurmaz. HTTP 429 için en az 15 dk, diğer HTTP hatalarında en az 1 saat bekler. Kayıtlar 48 saat sonra sonraki çalışmada temizlenir. Sonuç geçmiş kaydıdır, canlı bildirim için tekrar fiyat ve temas denetimi gerekir.
Kontrol: select bucket,started,finished,result from bes_private.runs order by bucket desc limit 3;
Durdurma: select cron.unschedule('bes-shadow-15');
Mevcut GitHub zamanlayıcısı ve tek Telegram dinleyicisi değişmez. Cloudflare bağlantısı ve ortak teslim kilidi devreye alınmadan ikinci gönderici açmayın.
