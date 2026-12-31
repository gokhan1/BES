// Closed 5m futures rows only. No order interface.
function scalpPlan(rows,t,spread,legacy=false){
 if(!legacy&&t%900000)return null
 if(!Number.isFinite(spread)||spread<0||spread>.001||t%300000)return null
 const a=rows.filter(r=>r[0]<t).slice(-49)
 if(a.length!==49||a.some(([ts,o,h,l,c,v],i)=>ts!==t+(i-49)*300000||![o,h,l,c,v].every(Number.isFinite)||!(l>0&&l<=Math.min(o,c)&&h>=Math.max(o,c)&&v>=0)))return null
 const q=[]
 for(let i=1;i<=46;i+=3){
  const [u,v,w]=a.slice(i,i+3)
  q.push([u[0],u[1],Math.max(u[2],v[2],w[2]),Math.min(u[3],v[3],w[3]),w[4],u[5]+v[5]+w[5]])
 }
 const bars=legacy?a:q,n=bars.length-1
 const c=a[48][4],j=48-t%3600000/300000,k=48-t%900000/300000
 const mean=bars.slice(n-12,n).reduce((s,x)=>s+x[5],0)/12
 if(mean<(legacy?10000:30000)||bars[n][5]<1.4*mean)return null
 let atr=0
 for(let i=n-13;i<=n;i++)atr+=(Math.max(bars[i][2],bars[i-1][4])-Math.min(bars[i][3],bars[i-1][4]))/14
 const cost=.0012+spread+.0006+.0002
 if(atr<c*cost||atr>.02*c)return null
 for(const side of [1,-1]){
  const move=(u,v)=>side*(a[u][4]-a[v][4])
  if(move(j,j-12)<=0||move(k,k-3)<=0||move(48,47)<=0||move(48,45)>2*atr||move(48,36)>4*atr)continue
  const edge=x=>side*x[side===1?2:3],level=Math.max(...bars.slice(n-12,n).map(edge))
  const zone=Math.max(...bars.slice(0,n-12).map(edge)),p=side*c
  if(p-level>.6*atr)continue
  const pull=p>level,e=pull?level:level+.1*atr
  if(Math.abs(e-p)>atr||zone>e&&zone-e<2*atr||(!pull&&level-p<.05*atr))continue
  if(!legacy&&Math.abs(e-p)<=.05*atr)continue
  const entry=side*e,stop=entry-side*atr,tp=entry+side*2*atr
  return {t,side,kind:pull?'geri çekilme':'kırılım',entry,stop,tp,cost,atr,expires:t+(legacy?600000:1800000)}
 }
 return null
}
function scalpText(p,s){
 const price=x=>+x.toPrecision(7)
 return '⚡ Sanal gir-çık · '+s+' · '+(p.side===1?'LONG':'SHORT')+' · '+p.kind+'\n'+new Date(p.t+10800000).toISOString().slice(0,16).replace('T',' ')+' TSİ · 15 dk kapanış · ilk temas 30 dk · süre en çok 60 dk\nGiriş '+price(p.entry)+' · stop '+price(p.stop)+' · hedef '+price(p.tp)+' · tahmini maliyet %'+(100*p.cost).toFixed(2)
}
export {scalpPlan,scalpText}
