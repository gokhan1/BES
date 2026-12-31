create table if not exists bes_private.manual(id int primary key check(id=1),last_id bigint not null,at_time timestamptz not null,notified bigint);
alter table bes_private.manual enable row level security;
revoke all on bes_private.manual from public,anon,authenticated;
do $$
begin
 if not exists(select 1 from vault.secrets where name='bes_manual') then
 perform vault.create_secret(replace(gen_random_uuid()::text||gen_random_uuid()::text,'-',''),'bes_manual');
 end if;
end $$;
