-- Manuel işlemin son Telegram güncellemesi ve bekleme zamanı korunur.
alter table bes_private.manual add column if not exists auto_bucket bigint;
