create extension if not exists pg_cron;
create extension if not exists pg_net;
create schema if not exists bes_private;
revoke all on schema bes_private from public,anon,authenticated;
create table if not exists bes_private.runs(bucket bigint primary key,ticket uuid unique default gen_random_uuid(),created timestamptz default now(),started timestamptz,finished timestamptz,result jsonb,request_id bigint);
create table if not exists bes_private.limits(venue text primary key,until_at timestamptz);
alter table bes_private.runs enable row level security;
alter table bes_private.limits enable row level security;
create or replace function bes_private.tick() returns boolean language plpgsql set search_path='' as $$
declare k bigint:=floor(extract(epoch from now())/900)*900000; token uuid; rid bigint;
begin
 delete from bes_private.runs where created<now()-interval '48 hours';
 if extract(epoch from now())*1000-k>=840000 then return false; end if;
 insert into bes_private.runs(bucket) values(k) on conflict do nothing returning ticket into token;
 if token is null then return false; end if;
 select net.http_post(url:='https://hamkqgzlyzpuxzptfzdj.supabase.co/functions/v1/bes-shadow',headers:=jsonb_build_object('Content-Type','application/json','Authorization','Bearer '||(select decrypted_secret from vault.decrypted_secrets where name='bes_shadow_anon'),'x-bes-ticket',token::text),body:='{}'::jsonb,timeout_milliseconds:=40000) into rid;
 update bes_private.runs set request_id=rid where bucket=k;
 return true;
end $$;
revoke all on function bes_private.tick() from public,anon,authenticated;
select cron.schedule('bes-shadow-15','1,16,31,46 * * * *','select bes_private.tick()');
