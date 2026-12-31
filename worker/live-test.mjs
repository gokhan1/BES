import {webhook} from './stage.mjs'
const now=Date.now(),t=now-now%300000
const mock=new Map([['bes-v1',{t,cooldown:{'api.gateio.ws':{until:t+3600000}}}]])
const key='local-fixture-only-not-a-bot-secret'
const req=new Request('https://example.org/telegram',{method:'POST',headers:{'X-Telegram-Bot-Api-Secret-Token':key},body:JSON.stringify({update_id:110,message:{chat:{id:33},text:'/tara',date:Math.floor(now/1000)}})})
const env={TELEGRAM_CHAT_ID:'33',WEBHOOK_SECRET:key,BES_STATE:{get:async k=>mock.get(k),put:async(k,v)=>mock.set(k,JSON.parse(v))}}
const result=await(await webhook(req,env)).json()
console.log(result.text)
if(!result.text.includes('vadeli veriye erişilemiyor')||/Kraken|spot/.test(result.text))throw Error('kapsam')
