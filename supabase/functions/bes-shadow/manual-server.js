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
 const stamp=x=>new Date(x+10800000).toISOString().slice(0,16).replace('T',' ')+' TSİ'
 const w=p.atr*.05
 return '⚡ '+s+' · 15 dk · '+(p.side===1?'Yükseliş (LONG)':'Düşüş (SHORT)')+' · '+p.kind+'\n'+stamp(p.t)+' · ilk temas '+price(p.entry-w)+'–'+price(p.entry+w)+'\nStop '+price(p.stop)+' · hedefler '+price(p.entry+p.side*p.atr)+' / '+price(p.tp)+'\nGiriş sonu '+stamp(p.expires)+' · en çok 60 dk\nSaatlik yön uyumlu · hacim ≥1,4× · deneysel, test zararda.'
}
const hold=new Map(),slot=300000
export async function scan(g,read=fetch,clock=Date.now,symbol,quotes){
 const exchange=g?'Gate':'Bitget',now=clock(),t=now-now%900000
 const no=reason=>({symbol,exchange,t,reason,candidate:null})
 if(now-t>=870000||hold.get(exchange)>now)return no('bekleme')

 const base=g?'https://api.gateio.ws/api/v4/futures/usdt/':'https://api.bitget.com/api/v2/mix/market/'
 const q=g?'?contract='+symbol:'?symbol='+symbol+'&productType=USDT-FUTURES'
 async function get(path){
 const r=await read(base+path,{signal:AbortSignal.timeout(6000),redirect:'error'})
 if(!r.ok){
 const h=r.headers.get('retry-after')||''
 hold.set(exchange,now+Math.max(+h*1000||Date.parse(h)-now||0,r.status===429?900000:3600000))
 throw Error('HTTP '+r.status)}
 const j=await r.json()
 if(!g&&j.code!=='00000')throw Error()
 return g?j:j.data
 }
 try{
 const raw=await get((g?'candlesticks':'candles')+q+(g?'&interval=5m':'&granularity=5m')+'&limit=54')
 const rows=raw.map(x=>g?[x.t*1000,+x.o,+x.h,+x.l,+x.c,+x.sum]:[...x.slice(0,5),x[6]].map(Number)).sort((a,b)=>a[0]-b[0])
 const a=quotes.get(symbol)
 const ask=+(g?a.lowest_ask:a.askPr),bid=+(g?a.highest_bid:a.bidPr),ts=g?(a.cur_time<1e11?a.cur_time*1000:+a.cur_time):+a.ts
 const end=clock(),age=end-ts
 if((g?a.contract:a.symbol)!==symbol||!(age>=0&&age<15000&&end-t<870000&&bid>0&&ask>=bid&&(g?a.volume_24h_quote:a.usdtVolume)>=1e6))return no('tazelik veya likidite')
 const recent=rows.filter(x=>x[0]>=t)
 if(recent.length!==1+Math.floor((end-t)/slot)||recent.some(([u,o,h,l,c],i)=>u!==t+i*slot||!(h>=Math.max(o,c)&&l<=Math.min(o,c)&&l>0)))return no('eksik mum')
 const hist=rows.filter(r=>r[0]<t).slice(-49)
 if(hist.length!==49||hist.some(([ts,o,h,l,c,v],i)=>ts!==t+(i-49)*slot||![o,h,l,c,v].every(Number.isFinite)||!(l>0&&l<=Math.min(o,c)&&h>=Math.max(o,c)&&v>=0)))return no('eksik mum')
 const p=scalpPlan(rows,t,2*(ask-bid)/(ask+bid))
 if(!p)return {...no('aday yok'),bid,ask,age}
 const hi=Math.max(ask,...recent.map(x=>x[2])),lo=Math.min(bid,...recent.map(x=>x[3])),w=.05*p.atr
 if((p.side===1?hi>=p.entry+p.atr:lo<=p.entry-p.atr)||((p.side===1)===(p.kind==='geri çekilme')?lo<=p.entry+w:hi>=p.entry-w))return no('temas geçti')
 return {symbol,exchange,t,bid,ask,age,candidate:scalpText(p,exchange+' vadeli '+symbol.replace(/_?USDT$/,'/USDT')),id:exchange+'-'+symbol+'-'+t}
 }catch(e){return no(/^HTTP \d+$/.test(e.message)?e.message:'veri eksik')}
}
// Tüm fiyatları süz, üç hareketli ve dokuz dönüşümlü sözleşmeyi incele.
export function shortlist(rows,g,now){
 const eligible=new Map()
 for(const a of rows){
  const key=g?a.contract:a.symbol
  if(!(g?/^[A-Z0-9]{1,25}_USDT$/:/^[A-Z0-9]{1,25}USDT$/).test(key))continue
  const ask=+(g?a.lowest_ask:a.askPr),bid=+(g?a.highest_bid:a.bidPr)
  const ts=g?(a.cur_time<1e11?a.cur_time*1000:+a.cur_time):+a.ts
  const volume=+(g?a.volume_24h_quote:a.usdtVolume)
  const range=(+(g?a.high_24h:a.high24h)- +(g?a.low_24h:a.low24h))/bid
  if(now>=ts&&now-ts<15000&&volume>=1e6&&bid>0&&ask>=bid&&2*(ask-bid)/(ask+bid)<=.001&&range>0&&Number.isFinite(range))
   eligible.set(key,{...a,score:Math.min(range,.35)*Math.log(volume)})
 }
 const ranked=[...eligible.keys()].sort((a,b)=>eligible.get(b).score-eligible.get(a).score)
 const rest=ranked.slice(3).sort(),start=Math.floor(now/900000)*9%(rest.length||1)
 return {eligible,keys:ranked.slice(0,3).concat(rest.slice(start),rest.slice(0,start)).slice(0,12)}
}
export async function market(g,signal,wanted,read=fetch,clock=Date.now){
 const exchange=g?'Gate':'Bitget',now=clock(),t=now-now%900000
 const out={exchange,t,seen:0,liquid:0,checked:0,items:[]}
 if(hold.get(exchange)>now)return {...out,reason:'bekleme'}
 const get=(url,opts)=>read(url,{...opts,signal})
 try{
 const r=await get(g?'https://api.gateio.ws/api/v4/futures/usdt/tickers':'https://api.bitget.com/api/v2/mix/market/tickers?productType=USDT-FUTURES',{redirect:'error'})
 if(!r.ok){
  const h=r.headers.get('retry-after')
  hold.set(exchange,now+Math.max(+h*1000||Date.parse(h)-now||0,r.status===429?900000:3600000))
  return {...out,reason:'HTTP '+r.status}
 }
 const json=await r.json(),rows=g?json:json.code==='00000'?json.data:null
 if(!Array.isArray(rows)||!rows.length)throw Error()
 const {eligible,keys}=shortlist(rows,g,clock())
 out.seen=rows.length
 out.liquid=eligible.size
 const queue=wanted?wanted.filter(k=>eligible.has(k)).slice(0,3):keys
 async function lane(){
  while(queue.length&&!signal.aborted&&!(hold.get(exchange)>clock())&&clock()-now<12000){
   const key=queue.shift()
   const v=await scan(g,get,clock,key,eligible)
   if(v.t===t&&(v.bid||v.reason==='temas geçti'))out.checked++
   if(v.t===t&&v.candidate)out.items.push(v)
   if(v.reason==='veri eksik'||v.reason?.startsWith('HTTP')){out.reason=v.reason;break}
  }
 }
 await Promise.all([lane(),lane()])
 if(signal.aborted||clock()-now>=15000)return {...out,items:[],reason:'süre doldu'}
 return out
 }catch{return {...out,items:[],reason:'veri eksik'}}
}
export async function handle(req,sql,run=market){
 if(req.method!=='POST')return new Response(null,{status:405})
 const ticket=req.headers.get('x-bes-ticket')||''
 if(!/^[a-f0-9-]{36}$/.test(ticket))return new Response(null,{status:401})
 const [claim]=await sql`update bes_private.runs set started=now() where ticket=cast(${ticket} as uuid) and started is null and created>now()-interval '60 seconds' returning bucket`
 if(!claim)return new Response(null,{status:409})
 const deadline=AbortSignal.timeout(20000)
 const results=[]
 for(const g of [true,false]){
 const name=g?'Gate':'Bitget'
 const [blocked]=await sql`select 1 from bes_private.limits where venue=${name} and until_at>now()`
 if(blocked){results.push({exchange:name,reason:'bekleme'});continue}
 const v=await run(g,deadline)
 const until=hold.get(name)||0
 if(until>Date.now()+60000||v.reason==='veri eksik'){
 const ms=v.reason==='veri eksik'?Date.now()+900000:until
 await sql`insert into bes_private.limits values(${name},to_timestamp(${ms}/1000.0)) on conflict(venue) do update set until_at=greatest(bes_private.limits.until_at,excluded.until_at)`
 }
 if(v.t!==Number(claim.bucket)||Date.now()-v.t>=870000)results.push({exchange:name,reason:'süre doldu'})
 else results.push(v)
 }
 await sql`update bes_private.runs set finished=now(),result=${sql.json(results)} where bucket=${claim.bucket}`
 return Response.json({saved:true})
}
// Separate, optional POST mode. Requires gateway JWT plus a dedicated secret.
export async function manual(req,sql,run=market,clock=Date.now){
 const auth=req.headers.get('x-bes-bridge')||''
 if(!/^[a-f0-9]{64}$/.test(auth))return new Response(null,{status:403})
 const [valid]=await sql`select 1 from vault.decrypted_secrets where name='bes_manual' and decrypted_secret=${auth}`
 if(!valid)return new Response(null,{status:403})
 const id=Number(req.headers.get('x-bes-update')),now=clock(),bucket=now-now%900000
 const auto=req.headers.get('x-bes-auto')===String(bucket)
 if(auto&&(now-bucket<300000||now-bucket>=360000))return new Response(null,{status:204})
 if(!auto&&(!Number.isSafeInteger(id)||id<1))return new Response(null,{status:400})
 const reply=text=>Response.json({text,at:clock()},{headers:{'Cache-Control':'no-store'}})
 // Aynı turda tek otomatik deneme. Manuel komut sayacı ayrıdır.
 const [lock]=auto?await sql`update bes_private.manual set auto_bucket=${bucket} where id=1 and (auto_bucket is null or auto_bucket<${bucket}) and (notified is null or notified<${bucket}) returning id`:await sql`insert into bes_private.manual(id,last_id,at_time) values(1,${id},now()) on conflict(id) do update set last_id=excluded.last_id,at_time=excluded.at_time where bes_private.manual.last_id<excluded.last_id and bes_private.manual.at_time<now()-interval '5 minutes' returning id`
 if(!lock)return new Response(null,{status:204})
 const [record]=await sql`select result,finished from bes_private.runs where bucket=${bucket} and finished>now()-interval '15 minutes'`
 if(!record||now-bucket>=865000)return reply('Yeni kapanış taraması bekleniyor.')
 const deadline=AbortSignal.timeout(4500),notes=[],texts=new Map()
 for(const original of record.result){
  const {exchange,seen,liquid,checked}=original
  // GitHub 15 dk otomatik SOL bildirimini korur.
  const items=auto?original.items?.filter(x=>x.symbol.replace('_','')!=='SOLUSDT'):original.items
  if(!items)continue
  notes.push(exchange+' · '+seen+' fiyat, '+liquid+' likit, '+checked+' grafik'+(original.reason?' · kısmi':''))
  if(!items.length||deadline.aborted)continue
  const [paused]=await sql`select 1 from bes_private.limits where venue=${exchange} and until_at>now()`
  if(paused){notes.push(exchange+' beklemede');continue}
  const v=await run(exchange==='Gate',deadline,items.map(x=>x.symbol))
  if(deadline.aborted)return reply('Süre doldu, aday üretilmedi.')
  const until=hold.get(exchange)||0
  if(until>clock()||v.reason==='veri eksik'){
   const ms=Math.max(until,clock()+900000)
   await sql`insert into bes_private.limits values(${exchange},to_timestamp(${ms}/1000.0)) on conflict(venue) do update set until_at=greatest(bes_private.limits.until_at,excluded.until_at)`
  }
  if(v.reason||v.checked<items.length)notes.push(exchange+' · kısmi teyit')
  for(const x of v.items){
   const key=x.symbol.replace('_','')
   if(x.t===bucket&&!texts.has(key)&&items.some(y=>y.id===x.id&&y.candidate===x.candidate))texts.set(key,x.candidate)
  }
 }
 const info=notes.join('\n')||'Yeni çoklu tarama bekleniyor.'
 if(!texts.size||clock()-bucket>=865000)return reply(info+'\nTeyitli yeni aday yok.')
 const [claimed]=await sql`update bes_private.manual set notified=${bucket} where id=1 and (notified is null or notified<${bucket}) returning id`
 if(auto)return claimed?Response.json({at:clock(),bucket,plans:[...texts.values()]},{headers:{'Cache-Control':'no-store'}}):new Response(null,{status:204})
 return reply(info+'\n'+(claimed?[...texts.values()].join('\n\n'):'Aynı kapanış tekrar gönderilmedi.'))
}
if(typeof Deno!=='undefined'){
 const {default:postgres}=await import('npm:postgres@3.4.5')
 const sql=postgres(Deno.env.get('SUPABASE_DB_URL'),{prepare:false,max:1,idle_timeout:5,connect_timeout:6})
 Deno.serve(req=>(req.method==="POST"&&req.headers.has("x-bes-bridge")?manual(req,sql):handle(req,sql)).catch(()=>new Response(null,{status:503})))
}
