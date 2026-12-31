// Apply to the BES test Worker version 161319cb only.
import fs from 'node:fs'
const original=fs.readFileSync(process.argv[2],'utf8')
const addon=fs.readFileSync(new URL('stage.mjs',import.meta.url),'utf8')
if(original.split('').reduce((a,c)=>(Math.imul(a,31)+c.charCodeAt(0))>>>0,0)!==3855903653)throw Error('Unexpected base version')
const result=original.replace('const v=core(await reference(pair),await reference(\'XBTUSD\'))',`const five=await reference(pair)
  const v=core(five,await reference('XBTUSD'))`).replace("delete cooldown['api.kraken.com']",`delete cooldown['api.kraken.com']
  try{report.stage=await stageScan(get,pair,t,five)}catch{report.stage=null}`).replace('export default {scheduled}',addon.replace('export {assess,describe,stageScan,webhook}','export default {scheduled,fetch:webhook}'))
fs.writeFileSync('worker-built.mjs',result)
