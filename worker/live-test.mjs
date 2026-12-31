import {webhook,stageScan} from './stage.mjs'
const now=Date.now(),t=now-now%300000
const mock=new Map([['bes-v1',{t}]])
const key='local-fixture-only-not-a-bot-secret'
const req=new Request('https://example.org/telegram',{method:'POST',headers:{'X-Telegram-Bot-Api-Secret-Token':key},body:JSON.stringify({update_id:110,message:{chat:{id:33},text:'/tara',date:Math.floor(now/1000)}})})
const env={TELEGRAM_CHAT_ID:'33',WEBHOOK_SECRET:key,BES_STATE:{get:async k=>mock.get(k),put:async(k,v)=>mock.set(k,JSON.parse(v))}}
const result=await(await webhook(req,env)).json()
console.log(result.text)
if(!result.text.startsWith('Elle tarama')){
 const v=await stageScan(async url=>{const r=await fetch(url);if(!r.ok)throw Error(String(r.status));return r.json()},'SOLUSD',t)
 console.log(v.text)
}
