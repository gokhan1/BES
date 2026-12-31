import worker from './bridge.mjs'
import {manual} from './manual-server.js'
import {market,handle,shortlist} from './manual-server.js'
import assert from 'node:assert/strict'
import test from 'node:test'
for(const g of [true,false])test(g?'Gate':'Bitget',async()=>{
let t=1800000000000
for(const mode of ['fresh','late','old','429','backoff']){
if(mode!=='backoff')t+=3600000
let n=0
const out=await market(g,new AbortController().signal,null,async()=>{
n++
if(mode==='429')return new Response('',{status:429})
const ts=t-(mode==='old'?20000:0)
const data=n===1?[{high_24h:105,low_24h:99,high24h:105,low24h:99,ts,cur_time:ts,askPr:102.42,bidPr:102.38,lowest_ask:102.42,highest_bid:102.38,symbol:'SOLUSDT',contract:'SOL_USDT',usdtVolume:2e6,volume_24h_quote:2e6}]:Array.from({length:50},(_,i)=>{
const u=t+(i-49)*300000,o=i===49?102.4:100+i*.05,h=i===49?(mode==='late'?110:o+.001):o+.18,l=i===49?o-.001:o-.18,v=i===48?60000:15000
return g?{t:u/1000,o,h,l,c:o,sum:v}:[u,o,h,l,o,1,v]}).reverse()
return Response.json(g?data:{code:'00000',data})
},()=>t+1000)
assert.equal(!!out.items.length,mode==='fresh',JSON.stringify(out))
if(mode==='backoff')assert.equal(n,0)
}
})

test('tek kullanım',async()=>{
 let used=false,calls=0
 const sql=async ([q])=>{
 if(!q.includes('set started')||used)return []
 used=true;return [{bucket:Math.floor(Date.now()/900000)*900000}]
 }
 sql.json=x=>x
 const call=(ticket)=>handle(new Request('https://example.org',{method:'POST',headers:{'x-bes-ticket':ticket}}),sql,async()=>{calls++;return {t:Math.floor(Date.now()/900000)*900000}})
 assert.equal((await call('')).status,401)
 const id=crypto.randomUUID()
 assert.deepEqual((await Promise.all([call(id),call(id)])).map(x=>x.status),[200,409])
 assert.equal(calls,2)
})

test('rotasyon ve likidite',()=>{
 const rows=Array.from({length:40},(_,i)=>({symbol:'X'+i+'USDT',ts:0,askPr:10,bidPr:10,high24h:11,low24h:9,usdtVolume:i?2e6:0}))
 const a=shortlist(rows,false,0)
 assert.equal(a.eligible.size,39)
 assert.equal(a.keys.length,12)
 assert.equal(shortlist(rows,false,20000).keys.length,0)
 assert.equal(new Set([...a.keys,...shortlist(rows.map(x=>({...x,ts:900000})),false,900000).keys]).size,21)
})
test('özel /tara',async()=>{
 const kv=new Map(),env={BES_STATE:{get:k=>JSON.parse(kv.get(k)||'null'),put:(k,v)=>kv.set(k,v)},TELEGRAM_CHAT_ID:'12',WEBHOOK_SECRET:'x'.repeat(32),BES_MANUAL:'a'.repeat(64),BES_ANON:'demo'}
 const now=Date.now(),bucket=1800000000000,items=[{id:'a',symbol:'ETH_USDT',candidate:'örnek',t:bucket},{id:'b',symbol:'BTC_USDT',candidate:'ikinci',t:bucket}]
 const mock=async ([q])=>q.includes('from bes_private.limits')?[]:q.includes('select result')?[{result:[{exchange:'Gate',items}]}]:[{}]
 const send=(id,chat=12,secret=env.WEBHOOK_SECRET)=>worker.fetch(new Request('https://example.com/telegram',{method:'POST',headers:{'X-Telegram-Bot-Api-Secret-Token':secret},body:JSON.stringify({update_id:id,message:{from:{id:chat},chat:{type:'private',id:chat},text:'/tara',date:Math.floor(now/1000)}})}),env)
 let calls=0
 global.fetch=async(url,init)=>{calls++;const res=await manual(new Request(url,init),mock,async()=>({t:bucket,items,checked:2}),()=>bucket+60000);return Response.json({...await res.json(),at:Date.now()})}
 assert.equal((await send(1,12,'bad')).status,403)
 assert.equal((await send(2,42)).status,204)
 const answer=await (await send(3)).json()
 assert.match(answer.text,/örnek[\s\S]+ikinci/)
 assert.equal((await send(3)).status,204)
 assert.equal(calls,1)
 assert.equal((await manual(new Request('https://example.com'),mock)).status,403)
})
