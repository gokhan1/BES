import {manual} from './manual-server.js'
import worker from './bridge.mjs'
import test from 'node:test'
import assert from 'node:assert/strict'
test('özel /tara',async()=>{
 const kv=new Map(),env={BES_STATE:{get:k=>JSON.parse(kv.get(k)||'null'),put:(k,v)=>kv.set(k,v)},TELEGRAM_CHAT_ID:'12',WEBHOOK_SECRET:'x'.repeat(32),BES_MANUAL:'a'.repeat(64),BES_ANON:'demo'}
 const now=Date.now(),bucket=now-now%900000
 const mock=async ([q])=>q.includes('from bes_private.limits')?[]:q.includes('select result')?[{result:[{exchange:'Gate',candidate:'örnek'}]}]:[{}]
 const send=(id,chat=12,secret=env.WEBHOOK_SECRET)=>worker.fetch(new Request('https://example.com/telegram',{method:'POST',headers:{'X-Telegram-Bot-Api-Secret-Token':secret},body:JSON.stringify({update_id:id,message:{from:{id:chat},chat:{type:'private',id:chat},text:'/tara',date:Math.floor(now/1000)}})}),env)
 let calls=0
 global.fetch=async(url,init)=>{calls++;return manual(new Request(url,init),mock,async()=>({t:bucket,candidate:'örnek'}),()=>now)}
 assert.equal((await send(1,12,'bad')).status,403)
 assert.equal((await send(2,42)).status,204)
 const answer=await (await send(3)).json()
 assert.match(answer.text,/örnek|kapanış kaydı/)
 assert.equal((await send(3)).status,204)
 assert.equal(calls,1)
 assert.equal((await manual(new Request('https://example.com'),mock)).status,403)
})
