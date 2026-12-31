import {manual} from './manual-server.js'
import {readFileSync} from 'node:fs'
const source=readFileSync(new URL('./bridge.mjs',import.meta.url),'utf8')
const {deliver}=await import('data:text/javascript;base64,'+Buffer.from(source+'\nexport {deliver}').toString('base64'))
import test from 'node:test'
import assert from 'node:assert/strict'
const bucket=1800000000000,t=bucket+300000,env={BES_AUTO_15:'non_sol',TELEGRAM_CHAT_ID:'42',TELEGRAM_BOT_TOKEN:'fake',BES_MANUAL:'a'.repeat(64),BES_ANON:'fake'}
function setup(mode){
 let lock=false,claimed=false
 const sends=[],items=['SOL_USDT','ETH_USDT'].map(symbol=>({t:bucket,symbol,id:symbol,candidate:'⚡ Gate vadeli '+symbol.replace('_','/')+' · 15 dk · test'}))
 const db=async([q])=>{
  if(q.includes('auto_bucket')){if(lock)return [];lock=true}
  if(q.includes('set notified')){if(claimed)return [];claimed=true}
  if(q.includes('limits'))return []
  if(q.includes('select result'))return [{result:[{items,exchange:'Gate'}]}]
  return [{}]
 }
 const get=async(url,o)=>{
  if(url.includes('telegram.org')){sends.push(JSON.parse(o.body));if(mode==='timeout')throw Error();return Response.json({ok:true})}
  const res=await manual(new Request(url,o),db,async(g,d,keys)=>({items:mode==='empty'?[]:items.filter(x=>keys.includes(x.symbol)),checked:1}),()=>t)
  return res
 }
 return {sends,get,auto:()=>deliver(t,env,get,()=>t),cmd:()=>get('https://example.com',{headers:{'x-bes-update':'2','x-bes-bridge':env.BES_MANUAL}})}
}
test('tek otomatik, SOL hariç, izinli sohbet',async()=>{
 const a=setup();await Promise.all([a.auto(),a.auto()]);assert.equal(a.sends.length,1);assert.equal(a.sends[0].chat_id,'42');assert.match(a.sends[0].text,/ETH/);assert.doesNotMatch(a.sends[0].text,/SOL/);assert.match((await (await a.cmd()).json()).text,/tekrar/)
})
test('manuel önce',async()=>{const a=setup();await a.cmd();await a.auto();assert.equal(a.sends.length,0)})
test('eşzamanlı',async()=>{const a=setup();const [res]=await Promise.all([a.cmd(),a.auto()]);assert.equal(Number((await res.json()).text.includes('ETH'))+a.sends.length,1)})
test('boş',async()=>{const a=setup('empty');await a.auto();assert.equal(a.sends.length,0)})
test('belirsiz teslim',async()=>{const a=setup('timeout');assert.equal(await a.auto(),'error');await a.auto();assert.equal(a.sends.length,1)})
test('geç, SOL veya grup',async()=>{for(const [id,time] of [['42',t],['-42',t],['42',t+80000]]){
 let n=0;await deliver(t,{...env,TELEGRAM_CHAT_ID:id},async()=>{n++;return Response.json({bucket,at:t,plans:['⚡ Bitget vadeli SOL/USDT · 15 dk · test']})},()=>time);assert.equal(n,id==='42'&&time===t?1:0)
}})
test('ayar yoksa ağ çağrısı yok',async()=>{
 assert.equal(await deliver(t,{...env,BES_AUTO_15:undefined},()=>assert.fail(),()=>t),'off')
})
