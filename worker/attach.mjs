// Apply to the BES test Worker version 161319cb only.
import fs from 'node:fs'
const original=fs.readFileSync(process.argv[2],'utf8')
const addon=fs.readFileSync(new URL('stage.mjs',import.meta.url),'utf8')
if(original.split('').reduce((a,c)=>(Math.imul(a,31)+c.charCodeAt(0))>>>0,0)!==3855903653)throw Error('Unexpected base version')
const scalp=fs.readFileSync(new URL('scalp.mjs',import.meta.url),'utf8').split('export {scalpPlan')[0]
const result=scalp+original
 .replace('async function market(get,g,x,t)','async function market(get,g,x,t,watch)')
 .replace('const v=core(await chart(s),await chart(b))',`const rows=await chart(s),v=core(rows,await chart(b))
 if(watch&&!v.hot&&ch<=35&&Math.abs(fund)<=.0015){
  const plan=scalpPlan(rows,t,2*(ask-bid)/(ask+bid))
  if(plan)v.scalp={...plan,text:scalpText(plan,(g?'Gate':'Bitget')+' vadeli '+s)}
 }`)
 .replace('await market(get,g,x,t)',"await market(get,g,x,t,env.SCALP==='watch')")
 .replace('const cooldown=state.cooldown','const frames=state.frames||{},cooldown=state.cooldown')
 .replace('{cooldown,cache,good,t','{frames,cooldown,cache,good,t')
 .replace('console.log(JSON.stringify(report))','console.log(report.calls,report.stage?.status,report.delivery)')
 .replace('const v=core(await reference(pair),await reference(\'XBTUSD\'))',`const five=await reference(pair)
  const v=core(five,await reference('XBTUSD'))`).replace("delete cooldown['api.kraken.com']",`delete cooldown['api.kraken.com']
  try{report.stage=await stageScan(get,pair,t,five,frames)}catch{report.stage=null}`).replace('export default {scheduled}',addon.replace('export {assess,describe,stageScan,webhook}','export default {scheduled,fetch:webhook}'))
fs.writeFileSync('worker-built.mjs',result)
