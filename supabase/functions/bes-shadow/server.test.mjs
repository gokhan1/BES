import {scan,handle} from './index.js'
import assert from 'node:assert/strict'
import test from 'node:test'
for(const g of [true,false])test(g?'Gate':'Bitget',async()=>{
let t=1800000000000
for(const mode of ['fresh','late','old','429','backoff']){
if(mode!=='backoff')t+=3600000
let n=0
const out=await scan(g,async()=>{
n++
if(mode==='429')return new Response('',{status:429})
const ts=t-(mode==='old'?20000:0)
const data=n===2?[{ts,cur_time:ts,askPr:102.42,bidPr:102.38,lowest_ask:102.42,highest_bid:102.38,symbol:'SOLUSDT',contract:'SOL_USDT',usdtVolume:2e6,volume_24h_quote:2e6}]:Array.from({length:50},(_,i)=>{
const u=t+(i-49)*300000,o=i===49?102.4:100+i*.05,h=i===49?(mode==='late'?110:o+.001):o+.18,l=i===49?o-.001:o-.18,v=i===48?60000:15000
return g?{t:u/1000,o,h,l,c:o,sum:v}:[u,o,h,l,o,1,v]}).reverse()
return Response.json(g?data:{code:'00000',data})
},()=>t+1000)
assert.equal(!!out.candidate,mode==='fresh',JSON.stringify(out))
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

