// Closed 5m futures rows only. No order interface.
function scalpPlan(rows,t,spread){
 if(!Number.isFinite(spread)||spread<0||spread>.001||t%300000)return null
 const a=rows.filter(r=>r[0]<t).slice(-49)
 if(a.length!==49||a.some(([ts,o,h,l,c,v],i)=>ts!==t+(i-49)*300000||![o,h,l,c,v].every(Number.isFinite)||!(l>0&&l<=Math.min(o,c)&&h>=Math.max(o,c)&&v>=0)))return null
 const c=a[48][4],j=48-t%3600000/300000,k=48-t%900000/300000
 const mean=a.slice(36,48).reduce((s,x)=>s+x[5],0)/12
 if(mean<10000||a[48][5]<1.4*mean)return null
 let atr=0
 for(let i=35;i<49;i++)atr+=(Math.max(a[i][2],a[i-1][4])-Math.min(a[i][3],a[i-1][4]))/14
 const cost=.0012+spread+.0006+.0002
 if(atr<c*cost||atr>.02*c)return null
 for(const side of [1,-1]){
  const move=(u,v)=>side*(a[u][4]-a[v][4])
  if(move(j,j-12)<=0||move(k,k-3)<=0||move(48,47)<=0||move(48,45)>2*atr||move(48,36)>4*atr)continue
  const edge=x=>side*x[side===1?2:3],level=Math.max(...a.slice(36,48).map(edge))
  const zone=Math.max(...a.slice(0,36).map(edge)),p=side*c
  if(p-level>.6*atr)continue
  const pull=p>level,e=pull?level:level+.1*atr
  if(Math.abs(e-p)>atr||zone>e&&zone-e<2*atr||(!pull&&level-p<.05*atr))continue
  const entry=side*e,stop=entry-side*atr,tp=entry+side*2*atr
  return {t,side,kind:pull?'geri çekilme':'kırılım',entry,stop,tp,cost,atr,expires:t+600000}
 }
 return null
}
function scalpText(p,s){
 const price=x=>+x.toPrecision(7)
 return '⚡ Sanal gir-çık · '+s+' · '+(p.side===1?'LONG':'SHORT')+' · '+p.kind+'\n'+new Date(p.t+10800000).toISOString().slice(0,16).replace('T',' ')+' TSİ · ilk temas 10 dk · süre en çok 30 dk\nGiriş '+price(p.entry)+' · stop '+price(p.stop)+' · hedef '+price(p.tp)+' · tahmini maliyet %'+(100*p.cost).toFixed(2)
}
export {scalpPlan,scalpText}
