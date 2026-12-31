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
 return Response.json({error:[],result:{spot:Array.from({length:73},(_,i)=>[(end+(i-72)*interval)/1000,1,2,1,1,1,100000]),last:1}})
}
test('secret',async()=>{reset();assert.equal((await webhook(req(1,'/tara','bad'),env)).status,403)})
test('chat',async()=>{reset();assert.equal((await webhook(req(1,'/tara',secret,2),env)).status,403)})
test('manual, duplicate, cooldown',async()=>{
 reset();const r=await (await webhook(req(1),env)).json();assert.match(r.text,/Elle tarama.*Kraken spot/)
 assert.equal(r.method,'sendMessage');assert.equal(calls,3)
 assert.equal((await webhook(req(1),env)).status,204)
 now+=6000;assert.match((await(await webhook(req(2),env)).json()).text,/Bekleme/);assert.equal(calls,3)
})
test('cron boundary',async()=>{reset();now=t+30000;assert.match((await(await webhook(req(1),env)).json()).text,/Otomatik/);assert.equal(calls,0)})
test('parallel',async()=>{reset();await Promise.all([webhook(req(1),env),webhook(req(1),env)]);assert.equal(calls,3)})
test('quota',async()=>{reset();state['bes-cmd']={count:120,day:Math.floor(t/86400000)};assert.equal((await webhook(req(3),env)).status,204)})
test('stale',async()=>{reset();now+=slot;await assert.rejects(stageScan(async url=>(await fetch(url)).json(),'ETHUSD',t))})
test('source backoff',async()=>{reset();state['bes-v1'].cooldown={'api.kraken.com':{until:now+slot}};await webhook(req(1),env);assert.equal(calls,0)})
for(const cmd of ['durum','takip','haber','yardim','radar'])test(cmd,async()=>{reset();assert.equal((await(await webhook(req(1,'/'+cmd),env)).json()).method,'sendMessage')})
