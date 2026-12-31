# 15 dakikalık gir-çık bildirimleri
Varsayılan olarak kapalı. Önce manual.sql, ardından auto.sql gerekir. Supabase işlevi manual-server.js, Cloudflare Worker bridge.mjs kullanır. Önce node --test wide.test.mjs auto.test.mjs çalıştırın.

GitHub yalnız SOL için otomatik gir-çık gönderdiği sürece BES_AUTO_15 değeri non_sol seçilebilir. Bu ayar açıkken, kapanıştan beş dakika sonra tek otomatik kontrol yapılır. Gate ve Bitget SOL otomatik kontrolden çıkarılır. Haber, taban ve patlama bildirimleri başka sinyal türleridir. GitHub kapsamını değiştirmeden önce BES_AUTO_15 ayarını kapatın. GitHub ortak veritabanı kilidine bağlı değildir.

Aynı kapanışın manuel ve zamanlı planları bes_private.manual.notified alanını paylaşır. İlk kazanan tek mesaj hakkını alır. Daha sonra başka aday da gönderilmez. Teslim belirsizse tekrar yoktur. Otomatik deneme auto_bucket alanında izlenir. onaylı sohbet dışına gönderim yoktur. Geri dönüş için BES_AUTO_15 kaldırılır. Diğer sırlar ve webhook korunur.
