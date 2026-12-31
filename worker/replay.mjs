import {scalpPlan,scalpText} from './scalp.mjs'
import fs from 'node:fs'
export function replay(a,mult=1,legacy=false,delay=1){
 const window=legacy?2:6,hold=legacy?6:12,span=window+hold-1
 let cash=20,peak=cash,dd=0,day,start,n,profits=0,loss=0,log=[]
 for(let i=49;i+span<=a.length;i++){
  const t=a[i][0],d=Math.floor(t/86400000)
  if(d!==day){day=d;start=cash;n=0}
  const risk=Math.min(.1,cash*.005,.6+cash-start)
  if(risk<.01||n>=6||t%86400000>86400000-span*300000)continue
  const p=scalpPlan(a.slice(i-49,i),t,.0004,legacy)
  if(!p)continue
  const {side,entry,stop,tp,atr}=p
  const cost=p.cost*mult,q=Math.min(risk/(atr+cost*entry),cash*.20*5/entry)
  let b=i
  if(legacy){
   while(b<i+2&&(a[b][3]>entry||a[b][2]<entry))b++
   if(b===i+2){i++;continue}
  }else{
   const above=(side===1)===(p.kind==='geri çekilme')
   for(;b<i+window;b++){
    const [,o,h,l]=a[b]
    const reached=side===1?h>=entry+atr:l<=entry-atr
    const touched=above?l<=entry+.05*atr:h>=entry-.05*atr
    if(reached||touched){
     if(reached||b<i+delay||l>entry||h<entry||(above?o<entry-.05*atr:o>entry+.05*atr))b=i+window
     break
    }
   }
   if(b===i+window){i+=window-1;continue}
  }
  let exit,why
  for(let j=b;j<b+hold;j++){
   const [,o,h,l,c]=a[j]
   i=j
   if(side===1?l<=stop:h>=stop){exit=side===1?Math.min(o,stop):Math.max(o,stop);why='SL';break}
   if(j>b&&(side===1?h>=tp:l<=tp)){exit=tp;why='TP';break}
   exit=c;why='süre'
  }
  const net=q*(side*(exit-entry)-entry*cost)
  cash+=net;n++;peak=Math.max(peak,cash);dd=Math.max(dd,peak-cash)
  profits+=Math.max(net,0);loss+=Math.max(-net,0)
  log.push({t,fill:a[b][0],close:a[i][0]+300000,side,entry,exit,why,net,cash})
 }
 return {count:log.length,net:cash-20,pf:loss?profits/loss:null,dd,log}
}
if(process.argv[1]?.endsWith('/replay.mjs')){
 const {rows,t,spread,symbol}=JSON.parse(fs.readFileSync(0,'utf8'))
 if(t){
  const p=scalpPlan(rows,t,spread)
  console.log(JSON.stringify(p&&{...p,text:scalpText(p,symbol)}))
 }else{
  if(rows.some((r,i)=>i&&r[0]-rows[i-1][0]!==300000))throw Error('coverage')
  const split=Math.floor(rows.length*.7)
  console.log(JSON.stringify({legacy:replay(rows,1,true),legacyHold:replay(rows.slice(split),1,true),all:replay(rows),lag10:replay(rows.slice(split),1,false,2),first:replay(rows.slice(0,split)),hold:replay(rows.slice(split)),double:replay(rows.slice(split),2)}))
 }
}
