import {assess,webhook,stageScan} from './stage.mjs'
import assert from 'node:assert/strict'
import {test} from 'node:test'
import fs from 'node:fs'
if(process.argv[2]==='parity'){
 const cases=JSON.parse(fs.readFileSync(0,'utf8'))
 console.log(JSON.stringify(cases.map(({raw,t})=>assess(raw,t))))
 process.exit(0)
}
const slot=300000,t=1800000000000,secret='a'.repeat(40)
let now=t+140000
Date.now=()=>now
const req=(id,cmd='/tara',key=secret,chat=1)=>new Request('https://example.org/telegram',{method:'POST',headers:{'X-Telegram-Bot-Api-Secret-Token':key},body:JSON.stringify({update_id:id,message:{text:cmd,date:Math.floor(now/1000),chat:{id:chat}}})})
let state={},calls=0
const env={TELEGRAM_CHAT_ID:'1',WEBHOOK_SECRET:secret,BES_STATE:{get:async k=>state[k],put:async(k,v)=>state[k]=JSON.parse(v)}}
function reset(){now=t+140000;state={'bes-v1':{t}};calls=0}
globalThis.fetch=async url=>{
 const interval=Number(new URL(url).searchParams.get('interval'))*60000
 const end=t-t%interval
 calls++
 if(url.includes('candlesticks'))return Response.json(Array.from({length:50},(_,i)=>({t:(t+(i-49)*slot)/1000,o:10,h:11,l:9,c:10,sum:70000})))
 if(url.includes('tickers'))return Response.json([{contract:'SOL_USDT',lowest_ask:10,highest_bid:10,cur_time:now,volume_24h_quote:2000000}])
 return Response.json({error:[],result:{spot:Array.from({length:73},(_,i)=>[(end+(i-72)*interval)/1000,1,2,1,1,1,100000]),last:1}})
}
test('secret',async()=>{reset();assert.equal((await webhook(req(1,'/tara','bad'),env)).status,403)})
test('chat',async()=>{reset();assert.equal((await webhook(req(1,'/tara',secret,2),env)).status,204)})
test('manual, duplicate, cooldown',async()=>{
 reset();const r=await (await webhook(req(1),env)).json();assert.match(r.text,/vadeli · 15 dk/)
 assert.equal(r.method,'sendMessage');assert.equal(calls,2)
 assert.equal((await webhook(req(1),env)).status,204)
 now+=6000;assert.match((await(await webhook(req(2),env)).json()).text,/Bekleme/);assert.equal(calls,2)
})
test('cron boundary',async()=>{reset();now=t+30000;assert.match((await(await webhook(req(1),env)).json()).text,/Otomatik/);assert.equal(calls,0)})
test('parallel',async()=>{reset();await Promise.all([webhook(req(1),env),webhook(req(1),env)]);assert.equal(calls,2)})
test('quota',async()=>{reset();state['bes-cmd']={count:120,day:Math.floor(t/86400000)};assert.equal((await webhook(req(3),env)).status,204)})
test('stale',async()=>{reset();now+=slot;await assert.rejects(stageScan(async url=>(await fetch(url)).json(),'ETHUSD',t))})
test('source backoff',async()=>{reset();state['bes-v1'].cooldown={'api.gateio.ws':{until:now+slot}};await webhook(req(1),env);assert.equal(calls,0)})
for(const cmd of ['durum','takip','haber','yardim','radar'])test(cmd,async()=>{reset();assert.equal((await(await webhook(req(1,'/'+cmd),env)).json()).method,'sendMessage')})
import {scalpPlan,scalpText} from './scalp.mjs'
import {replay} from './replay.mjs'
const candles=Array.from({length:49},(_,i)=>{
 const p=100+i*.05
 return [t+(i-49)*slot,p,p+.18,p-.18,p,i===48?60000:15000]
})
for(const side of [1,-1])test('yön '+side,()=>{
 const d=side===1?candles:candles.map(([x,o,h,l,c,v])=>[x,200-o,200-l,200-h,200-c,v])
 const p=scalpPlan(d,t,.0004)
 assert.equal(p.side,side);assert.match(scalpText(p,'SOLUSDT'),/15 dk/)
 assert.deepEqual(scalpPlan([...d,[t,1,4,1,2,99]],t,.0004),p)
 assert.equal(scalpPlan(d,t,.002),null)
 assert.equal(scalpPlan(d.slice(1),t,.0004),null)
})
test('ilk temas, stop önceliği ve ücret',()=>{
 const a=candles.concat(Array.from({length:7},(_,i)=>[t+i*slot,102.4,105,99,102,50000]))
 const r=replay(a,1,true)
 assert.equal(r.log[0].why,'SL');assert.equal(r.count,1);assert.ok(r.net<0&&r.net>=-.10001)
 assert.ok(replay(a,2,true).net<=r.net+1e-8)
})
test('önbellek yalnız aynı kapanışta geçerli',async()=>{
 reset();const frames={},get=async url=>(await fetch(url)).json()
 await stageScan(get,'SOLUSD',t,null,frames)
 await stageScan(get,'SOLUSD',t,null,frames)
 assert.equal(calls,3)
 frames.SOLUSD60.end-=3600000
 await stageScan(get,'SOLUSD',t,null,frames)
 assert.equal(calls,4)
})
test('özel sohbet dışına yanıt yok',async()=>{reset();const r=await webhook(req(8,'/tara',secret,3),env);assert.equal(await r.text(),'');assert.equal(calls,0);assert.ok(!state['bes-cmd'])})
test('kendi bot adı',async()=>{reset();await webhook(req(1,'/tara@Bes_00bot'),env);assert.equal(calls,2);assert.equal(state['bes-cmd'].scan,true)})
test('aynı tur özeti',async()=>{reset();now=t+30000;state['bes-v1'].report={stage:{t,text:'Güncel'}};assert.match((await(await webhook(req(3),env)).json()).text,/Otomatik/);assert.equal(calls,0)})
test('15 dk kapanış ve 30 dk süre',()=>{
 const p=scalpPlan(candles,t,.0004)
 assert.equal(p.expires,t+1800000)
 assert.equal(scalpPlan(candles.map(([x,...r])=>[x+slot,...r]),t+slot,.0004),null)
})
test('tek 5 dk hacmi tek başına yetmez',()=>{
 const d=structuredClone(candles)
 d[48][5]=24000
 assert.equal(scalpPlan(d,t,.0004),null)
 assert.ok(scalpPlan(d,t,.0004,true))
})
test('erişim engelinde alternatif spot gönderme',async()=>{
 for(const cmd of ['tara','radar','durum','yardim','takip']){
 reset();state['bes-v1'].cooldown={'api.gateio.ws':{until:now+slot},'api.bitget.com':{until:Number.MAX_SAFE_INTEGER}}
 state['bes-v1'].report={stage:{t,text:'Kraken spot ETHUSD'}}
 const r=await (await webhook(req(5,'/'+cmd),env)).json()
 assert.doesNotMatch(r.text,/Kraken|spot|ETHUSD|5 dk işlem/)
 if(cmd==='tara')assert.match(r.text,/vadeli veriye erişilemiyor/)
 assert.equal(calls,0)
 }
})
