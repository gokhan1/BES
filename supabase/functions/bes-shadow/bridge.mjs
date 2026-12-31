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
 return '⚡ '+s+' · 15 dk · '+(p.side===1?'Yükseliş':'Düşüş')+' · '+p.kind+'\n'+stamp(p.t)+' · ilk temas '+price(p.entry-w)+'–'+price(p.entry+w)+'\nStop '+price(p.stop)+' · hedefler '+price(p.entry+p.side*p.atr)+' / '+price(p.tp)+'\nGiriş sonu '+stamp(p.expires)+' · en çok 60 dk\nSaatlik yön uyumlu · hacim ≥1,4× · deneysel, test zararda.'
}
const M=300000,B='https://api.bitget.com/api/v3/',G='https://api.gateio.ws/api/v4/',F=G+'futures/usdt/'
const list=['HYPER','WIF','RIVER','BLESS','ZEC','SOL','HYPE','UNI']
function ok(x,why='invalid'){if(!x)throw Error(why)}
function bars(raw,g,t){
 const d=raw.map(x=>g?[x.t*1000,+x.o,+x.h,+x.l,+x.c,+x.sum]:[+x[0],+x[1],+x[2],+x[3],+x[4],+x[6]]).filter(x=>x[0]<t&&x[0]>=t-49*M).sort((a,b)=>a[0]-b[0])
 ok(d.length===49,'coverage')
 ok(d.every(([ts,o,h,l,c,v],i)=>ts===t+(i-49)*M&&[o,h,l,c,v].every(Number.isFinite)&&l>0&&l<=Math.min(o,c)&&h>=Math.max(o,c)&&v>=0))
 return d
}
function core(a,b){
 const d=a.slice(-49),c=d[48][4],r=c/d[45][4]-1,h=c/d[36][4]-1,u=h-(b.at(-1)[4]/b.at(-13)[4]-1)
 const hi=x=>Math.max(...x.map(y=>y[2])),lo=x=>Math.min(...x.map(y=>y[3])),range=x=>hi(x)/lo(x)-1
 const p=d.slice(34,46),q=d.slice(46),z=c/hi(p)-1,k=range(p),m=d.slice(10,46).map(x=>x[5]).sort((x,y)=>x-y)
 const base=(m[17]+m[18])/2,v=base?q.reduce((s,x)=>s+x[5],0)/3/base:0
 const top=(c-lo(q))/Math.max(hi(q)-lo(q),1e-15)>=.65
 const score=30*Math.min(v/3,1)+25*Number(z>0)+20*Math.min(Math.max(u,0)/.04,1)+15*Number(k<=.06&&k<range(d.slice(0,34))*.8)+10*Number(top)
 const hot=r>.06||h>.12||z>.04
 return {score:+score.toFixed(2),c,v,hot,watch:v>=1.4&&z>=-.015&&z<=0&&r>0&&u>0&&!hot,hit:v>=1.8&&z>0&&r>=.005&&r<=.06&&h>=.008&&h<=.12&&u>=.005&&top&&!hot&&score>=65}
}
async function market(get,g,x,t,watch){
 const s=x+(g?'_':'')+'USDT',b='BTC'+(g?'_':'')+'USDT',url=B+'market/',param='?category=USDT-FUTURES&symbol='
 async function bit(path,s,more=''){
  const j=await get(url+path+param+s+more)
  ok(j.code==='00000'&&j.data.length<60)
  return j.data
 }
 const [r,y,spot]=g?[await get(F+'contracts/'+s),(await get(F+'tickers?contract='+s))[0],await get(G+'spot/currency_pairs/'+s)]:[(await bit('instruments',s))[0],(await bit('tickers',s))[0]]
 ok(g?r.name===s&&y.contract===s&&spot.id===s:r.symbol===s&&y.symbol===s)
 const stamp=g?+y.cur_time:+y.ts,age=Date.now()-(stamp<1e11?stamp*1000:stamp)
 ok(g?Math.abs(age)<120000:age>=-10000&&age<=120000,'stale')
 const [ask,bid,px,l,h,turn,lev,ch,fund]=(g?[y.lowest_ask,y.highest_bid,y.last,y.low_24h,y.high_24h,y.volume_24h_quote,r.leverage_max,y.change_percentage,y.funding_rate]:[y.ask1Price,y.bid1Price,y.lastPrice,y.lowPrice24h,y.highPrice24h,y.turnover24h,r.maxLeverage,y.price24hPcnt*100,y.fundingRate]).map(Number)
 ok([ask,bid,px,l,h,turn,lev,ch,fund].every(Number.isFinite)&&bid>0&&ask>=bid&&l>0&&l<=px&&px<=h)
 const tradable=g?!r.in_delisting&&spot.trade_status==='tradable'&&spot.quote==='USDT':r.category==='USDT-FUTURES'&&r.type==='perpetual'&&r.status==='online'&&(r.instrumentType??r.symbolType)==='crypto'&&r.isRwa!=='YES'
 if(!tradable||turn<1e6||lev<5||2*(ask-bid)/(ask+bid)>.002)return {s,status:'FILTER'}
 async function chart(k){return bars(await(g?get(F+'candlesticks?interval=5m&limit=51&contract='+k):bit('candles',k,'&interval=5m&limit=51&type=MARKET')),g,t)}
 const rows=await chart(s),v=core(rows,await chart(b))
 if(watch&&t%900000===0&&!v.hot&&ch<=35&&Math.abs(fund)<=.0015){
  const plan=scalpPlan(rows,t,2*(ask-bid)/(ask+bid))
  if(plan)v.scalp={...plan,text:scalpText(plan,(g?'Gate':'Bitget')+' vadeli '+s)}
 }
 return {s,...v,status:v.hot||ch>35||fund>.0015?'HOT':v.hit?'CANDIDATE':v.watch?'WATCH':'NONE'}
}
async function news(get,g,t){
 const j=await get(g?G+'ann/list_article':B+'public/annoucements?language=en_US&annType=latest_news&limit=10',g?{page:'1',size:'10',lang:'en',pinned:0,timer:'2'}:null)
 ok(g?j.code===0:j.code==='00000')
 const out=[]
 for(const x of j.data.list??j.data){
  const id=g?x.id:x.annId,title=String(g?x.title:x.annTitle),ts=g?(x.release_timestamp||x.created_t)*1000:+x.createdTime
  const link=g?'https://www.gate.com/announcements/article/'+id:x.annUrl
  if(!(ts<=t&&ts>t-86400000&&id&&/^https:\/\/(www\.)?(gate\.com|bitget\.com)\//.test(link))||/dividend|stock|ETF|competition|giveaway|reward|maintenance|deposit and withdrawal|copy trading|campaign|bonus|airdrop|VIP|coupon|price prediction/i.test(title))continue
  const cat=/delist|security|unlock|exploit/i.test(title)?'Risk ve arz':/listing|list .*trading/i.test(title)?'Listeleme':/mainnet|upgrade|hard fork|migration|governance|partnership|testnet|tokenomics|roadmap|proposal|merged mining|chain launch/i.test(title)?'Protokol':''
  if(cat)out.push(['n'+g+id,'BES • '+cat+' • '+(g?'Gate':'Bitget')+'\n'+title.slice(0,150)+'\n'+link,604800000])
 }
 return out
}
async function scheduled(event,env){
 const t=Math.floor(event.scheduledTime/M)*M,i=t/M,kv=env.BES_STATE
 ok(Date.now()-t>=0&&Date.now()-t<M)
 const state=kv?await kv.get('bes-v1','json')||{}:{}
 if(state.t>=t)return
 let calls=0
 const frames=state.frames||{},cooldown=state.cooldown||{},cache=state.cache||{},good=state.good||{}
 const gateHold=Number(await kv?.get('bes-gate-hold'))
 if(gateHold>Date.now()&&gateHold>(cooldown['api.gateio.ws']?.until||0))cooldown['api.gateio.ws']={until:gateHold,delay:3600000,code:gateHold===Number.MAX_SAFE_INTEGER?403:429}
 async function reference(pair){
  const j=await get('https://api.kraken.com/0/public/OHLC?pair='+pair+'&interval=5&since='+(t/1000-15000))
  ok(j.error.length===0)
  const rows=Object.values(j.result).find(Array.isArray)
  return bars(rows.slice(0,-1).map(r=>[r[0]*1000,r[1],r[2],r[3],r[4],0,r[5]*r[6]]),false,t)
 }
 async function get(url,body){
  ok(calls<13)
  const host=new URL(url).hostname
  if(cooldown[host]?.until>Date.now())throw Error('backoff')
  const meta=url.startsWith(F+'contracts/')||url.startsWith(G+'spot/')
  if(meta&&cache[url]?.until>t)return cache[url].value
  const label=host==='api.kraken.com'?'Kraken':url.startsWith(B)?url.split('?')[0].split('/').at(-1):url.startsWith(G)?url.slice(G.length).split('?')[0].split('/').slice(0,3).join('/'):'delivery'
  try{
  calls++
  const res=await fetch(url,{redirect:'error',signal:AbortSignal.timeout(10000),...body&&{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)}})
  if(!res.ok){
   report.errors[label]=res.status
   if(res.status===429||res.status===403){
    const retry=res.headers?.get('retry-after'),now=Date.now()
    const wait=Number.isFinite(Number(retry))?Number(retry)*1000:Date.parse(retry)-now
    const delay=res.status===403?Number.MAX_SAFE_INTEGER-now:Math.min(3600000,(cooldown[host]?.delay||M)*2)
    cooldown[host]={delay,until:now+Math.max(delay,wait||0),code:res.status}
    const msg=(await res.text()).slice(0,2000)
    report.reason=/restrict.{0,20}(country|region)|geo.block|blocked.{0,20}country/i.test(msg)?'region':/rate.limit|too many requests/i.test(msg)?'rate':'unspecified'
   }
   throw Error('http')
  }
  const data=await res.json()
  if(meta)cache[url]={until:t+3600000,value:label.startsWith('spot')?{id:data.id,quote:data.quote,trade_status:data.trade_status}:{name:data.name,in_delisting:data.in_delisting,leverage_max:data.leverage_max}}
  return data
  }catch(e){report.errors[label]??=e.name==='SyntaxError'?'json':'network';throw Error('source')}
 }
 const report={errors:{},t,missed:state.t?(t-state.t)/M-1:null,kv:!!kv},seen=state.seen??{},last=state.last??{},items=[]
 for(const k in seen)if(seen[k]<=t)delete seen[k]
 report.cooldown=cooldown
 for(const g of [false,true]){
  const host=g?'api.gateio.ws':'api.bitget.com'
  if(cooldown[host]?.until>Date.now()){report[g?'Gate':'Bitget']={status:'BACKOFF'};continue}
  const source=g?'Gate':'Bitget',x=list[(i+(g?4:0))%list.length]
  try{
   const v=await market(get,g,x,t,env.SCALP==='watch')
   report[source]=v;last[source]=t;if('c' in v&&v.c){good[source]={t,s:v.s,c:v.c};delete cooldown[host]}
   if(v.status==='CANDIDATE'&&'score' in v)items.push([source+v.s,'BES • Erken hareket adayı '+source+' '+v.s+'\nPuan '+v.score+'/100 • fiyat '+v.c+' • hacim '+v.v.toFixed(2)+'x\nİşlem sinyali değildir. Puan olasılık göstermez.',14400000])
  }catch(e){report[source]={x,status:'ERROR',reason:['coverage','stale','source'].includes(e.message)?e.message:'invalid'}}
 }
 const pair=['SOLUSD','ETHUSD','XRPUSD'][i%3]
 try{
  const five=await reference(pair)
  const v=core(five,await reference('XBTUSD'))
  report.Kraken={pair,...v,kind:'SPOT_WATCH_ONLY'}
  last.Kraken=t;good.Kraken={t,s:pair,c:v.c};delete cooldown['api.kraken.com']
  try{report.stage=await stageScan(get,pair,t,five,frames)}catch{report.stage=null}
 }catch{report.Kraken={pair,status:'ERROR'}}
 report.good=good
 const channel=i%2?'GateNews':'BitgetNews'
 if(!(cooldown[i%2?'api.gateio.ws':'api.bitget.com']?.until>Date.now()))try{items.push(...await news(get,!!(i%2),t));last[channel]=t}catch{report[channel]='ERROR'}
 const test=env.MODE==='test',send=kv&&env.TELEGRAM_BOT_TOKEN&&env.TELEGRAM_CHAT_ID
 let batch=test?(state.tested?[]:[['test','BES • Telegram bağlantı testi başarılı. Gerçek emir gönderilmez.',604800000]]):items.filter(([k])=>!seen[k]).slice(0,3)
 report.delivery='off'
 if(send&&(test||env.MODE==='live')&&batch.length&&Date.now()-t<M){
  if(test)await kv.put('bes-v1',JSON.stringify({...state,tested:true}))
  try{
   const j=await get('https://api.telegram.org/bot'+env.TELEGRAM_BOT_TOKEN+'/sendMessage',{chat_id:env.TELEGRAM_CHAT_ID,text:batch.map(x=>x[1]).join('\n\n')+'\n'+new Date(t).toISOString(),disable_web_page_preview:true})
   ok(j.ok)
   for(const [k,,ttl] of batch)seen[k]=t+Number(ttl)
   report.delivery='sent'
  }catch{report.delivery='error'}
 }
 report.calls=calls;report.last=last;report.candidates=items.length
 if(kv&&!(test&&send&&batch.length))await kv.put('bes-v1',JSON.stringify({frames,cooldown,cache,good,t,last,seen,tested:state.tested||false,report}))
 console.log(report.calls,report.stage?.status,report.delivery)
 return report
}
// OHLC rows [open time ms, open, high, low, close, quote turnover].
const minute=60000, slot=300000
function closed(rows,step,n,t){
  const end=Math.floor(t/step)*step
  const d=rows.filter(x=>x[0]>=end-n*step&&x[0]<end).sort((a,b)=>a[0]-b[0])
  if(d.length!==n||!d.every(([ts,o,h,l,c,v],i)=>ts===end+(i-n)*step&&[o,h,l,c,v].every(Number.isFinite)&&l>0&&l<=Math.min(o,c)&&Math.max(o,c)<=h&&v>=0))throw Error('eksik mum')
  return d
}
const hi=d=>Math.max(...d.map(x=>x[2])),lo=d=>Math.min(...d.map(x=>x[3]))
const sum=d=>d.reduce((a,x)=>a+x[5],0)
function fold(rows,n,end){
  const d=rows.filter(x=>x[0]<end),out=[]
  for(let i=d.length%n;i<d.length;i+=n){
    const a=d.slice(i,i+n)
    out.push([a[0][0],a[0][1],hi(a),lo(a),a.at(-1)[4],sum(a)])
  }
  return out
}
function assess(raw,t){
  const a=closed(raw.m,slot,49,t),h=closed(raw.h,60*minute,32,t),d=closed(raw.d,1440*minute,70,t)
  const day=Math.floor(t/86400000)
  const q=fold(a,3,t-t%900000),f=fold(h,4,t-t%14400000),w=fold(d,7,(day-(day+3)%7)*86400000)
  const up=x=>x.at(-1)[4]>x.at(-4)[4]
  const threshold=hi(d.slice(-21,-1)),support=lo(d.slice(-21,-1)),resistance=hi(q.slice(-5,-1))
  const base=support<=.60*hi(d.slice(0,-1))&&threshold/support<=1.65
  const turn=base&&d.at(-1)[4]>threshold&&w.at(-1)[4]>w.at(-2)[4]
  const trend=up(f)&&up(h),vol=sum(a.slice(-13,-1))/12
  if(vol<=0||a.at(-1)[5]<=0)throw Error('hacim eksik')
  const ratio=a.at(-1)[5]/vol,c=a.at(-1)[4],liquid=sum(h.slice(-24))>=1e6
  const late=c>1.04*resistance||c>1.06*a.at(-4)[4]||c>1.12*a.at(-13)[4]
  const strong=trend&&ratio>=1.8&&c>resistance&&q.at(-1)[4]>resistance
  const pull=up(f)&&c<a.at(-4)[4]&&c>=support
  const status=!liquid?'thin':late?'late':strong?'early':pull?'pull':'unconfirmed'
  return {t:t-t%slot,threshold,support,resistance,base,turn,status,ratio,c,trend}
}
const stamp=t=>new Date(t+10800000).toISOString().slice(0,16).replace('T',' ')+' TSİ'
function describe(v){
  const dip=v.turn?'Uzun dip dönüş aldı':v.base?'Uzun dip adayı, dönüş almadı':'Uzun dip yapısı yok'
  const label={early:'Güçlü yükseliş · erken giriş adayı · 4 ve 1 saat yukarı, 15 ve 5 dk direnç üstü',late:'Geç kalınmış · fiyat fazla uzaklaştı',pull:'Geri çekilme · 4 saat yukarı, son 15 dk eksi',thin:'Likidite yetersiz · 24 saatlik hacim düşük',unconfirmed:'Teyitsiz · trend, kırılım veya hacim eksik'}[v.status]
  return stamp(v.t)+' · '+label+'\n'+dip+'. Günlük kapanış > '+v.threshold+' ve haftalık artış gerekir.\nDestek '+v.support+' · 15 dk direnç '+v.resistance+' · 5 dk hacim '+v.ratio.toFixed(2)+'×'
}
async function stageScan(get,pair,t,m=null,frames={}){
  async function frame(interval,n){
    const key=pair+interval,end=t-t%(interval*60000)
 if(frames[key]?.end===end)return frames[key].rows
 const url='https://api.kraken.com/0/public/OHLC?pair='+pair+'&interval='+interval+'&since='+(t/1000-(n+2)*interval*60)
    const j=await get(url)
    if(j.error.length)throw Error('kaynak')
    const rows=Object.values(j.result).find(Array.isArray).slice(0,-1).map(r=>[r[0]*1000,+r[1],+r[2],+r[3],+r[4],r[5]*r[6]])
 const checked=closed(rows,interval*minute,n,t)
 frames[key]={end,rows:checked}
 return checked
  }
  const v=assess({m:m||await frame(5,49),h:await frame(60,32),d:await frame(1440,70)},t)
  if(Date.now()-v.t>=slot||Date.now()<v.t)throw Error('bayat')
  return {pair,...v,text:'Kraken spot · '+pair+' · '+v.c+'\n'+describe(v)}
}
let busy=false
async function webhook(req,env){
  const deny=()=>new Response(null,{status:403}),empty=()=>new Response(null,{status:204})
  const kv=env.BES_STATE,secret=env.WEBHOOK_SECRET,chat=env.TELEGRAM_CHAT_ID
  if(req.method!=='POST'||new URL(req.url).pathname!=='/telegram'||!kv||!chat||!secret||secret.length<32)return deny()
  const header=req.headers.get('X-Telegram-Bot-Api-Secret-Token')
  if(!header||header.length>256)return deny()
  const digest=async s=>new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s)))
  const [a,b]=await Promise.all([digest(header),digest(secret)])
  if(a.reduce((v,x,i)=>v|(x^b[i]),0))return deny()
  const u=await req.json().catch(()=>null),msg=u?.message
  if(!msg||msg.from?.is_bot||String(msg.chat?.id)!==String(chat)||!Number.isSafeInteger(u.update_id))return empty()
  const match=/^\/(tara|durum|radar|takip|haber|yardim)(?:@(\w+))?\s*$/.exec(msg.text||'')
  if(!match||(match[2]&&match[2].toLowerCase()!==(env.BOT_USERNAME||'Bes_00bot').toLowerCase()))return empty()
  const now=Date.now(),phase=now%slot,t=now-phase
  if(!Number.isInteger(msg.date)||Math.abs(now-msg.date*1000)>120000||busy)return empty()
  busy=true
  try{
    const prev=await kv.get('bes-cmd','json')||{}
    if(prev.id>=u.update_id&&now-prev.at<86400000||now-prev.at<4000)return empty()
    const day=Math.floor(now/86400000),count=prev.day===day?prev.count:0
    if(count>=120)return empty()
    const state=await kv.get('bes-v1','json')||{},cmd=match[1]
    const reply=text=>Response.json({method:'sendMessage',chat_id:chat,text,disable_web_page_preview:true})
    const hold=state.cooldown?.['api.gateio.ws']?.until||0
    const blocked=phase<100000||phase>240000||state.t!==t
    const ready=cmd==='tara'&&!blocked&&now>=hold&&now>=(prev.until||0)
    const next={command:cmd,scan:ready,day,count:count+1,id:u.update_id,at:now,until:ready?now+slot:prev.until}
    await kv.put('bes-cmd',JSON.stringify(next))
    if(cmd==='yardim')return reply('/tara — Gate ve Bitget vadeli, 15 dk\n/durum — son tarama\n/radar — vadeli erişimi\n/haber — duyuru kontrolleri\n/takip — izlenenler')
    if(cmd==='takip')return reply('15 dk gir-çık · Gate ve Bitget USDT vadeli\nDönen likit pariteler · /tara')
    const age=k=>state.last?.[k]?stamp(state.last[k]):'veri yok'
    if(cmd==='haber')return reply('Son duyuru kontrolleri\nGate '+age('GateNews')+'\nBitget '+age('BitgetNews'))
    const label='Gate ve Bitget USDT vadeli · 15 dk · '+stamp(now)+'\n'
    const unavailable='Cloudflare üzerinden vadeli veriye erişilemiyor. Aday üretilmedi.'
    const status=label+'Son vadeli veri\nGate '+age('Gate')+'\nBitget '+age('Bitget')
    if(cmd==='durum'||cmd==='radar')return reply(status+(hold>now?'\n'+unavailable:'\nYeni kontrol için /tara'))
    if(cmd==='tara'&&env.BES_MANUAL&&env.BES_ANON){
      if(msg.chat.type!=='private'||String(msg.from.id)!==String(chat))return empty()
      try{
        const response=await fetch('https://hamkqgzlyzpuxzptfzdj.supabase.co/functions/v1/bes-shadow',{method:'POST',redirect:'error',signal:AbortSignal.timeout(7500),headers:{Authorization:'Bearer '+env.BES_ANON,'x-bes-bridge':env.BES_MANUAL,'x-bes-update':String(u.update_id)}})
        if(response.status===204)return empty()
        if(response.status!==200)throw Error()
        const data=await response.json()
        if(!Number.isSafeInteger(data.at)||Math.abs(Date.now()-data.at)>8000||typeof data.text!=='string'||data.text.length>3000)throw Error()
        return reply(label+data.text)
      }catch{return reply(label+'Vadeli veri doğrulanamadı. Aday üretilmedi.')}
    }
    if(hold>now||now<Number(await kv.get('bes-gate-hold')))return reply(label+unavailable)
    if(!ready)return reply(label+(blocked?'Otomatik tur sürüyor veya güncel kayıt yok. Sonra tekrar dene.':'Bekleme süresi dolmadı.'))
    try{
      const deadline=AbortSignal.timeout(6500)
      const get=async path=>{
        const r=await fetch('https://api.gateio.ws/api/v4/futures/usdt/'+path,{redirect:'error',signal:deadline})
        if(!r.ok){
          if([403,429].includes(r.status)){
            const retry=r.headers.get('Retry-After')
            const until=r.status===403?Number.MAX_SAFE_INTEGER:Math.max(now+3600000,now+Number(retry||0)*1000||Date.parse(retry)||0)
            await kv.put('bes-gate-hold',String(until))
          }
          throw Error('kaynak')
        }
        return r.json()
      }
      const end=t-t%900000
      const raw=await get('candlesticks?contract=SOL_USDT&interval=5m&limit=54')
      const rows=raw.map(x=>[x.t*1000,+x.o,+x.h,+x.l,+x.c,+x.sum])
      const hist=closed(rows,slot,49,end)
      const recent=closed(rows,slot,1+(t-end)/slot,t+slot)
      const [ticker]=await get('tickers?contract=SOL_USDT')
      const a=+ticker.lowest_ask,b=+ticker.highest_bid,time=+ticker.cur_time
      const ageMs=Date.now()-(time<1e11?time*1000:time)
      if(ticker.contract!=='SOL_USDT'||!(ageMs>=0&&ageMs<15000&&a>=b&&b>0&&ticker.volume_24h_quote>=1e6&&Date.now()-end<870000))throw Error('gecikme')
      const p=scalpPlan(hist,end,2*(a-b)/(a+b))
      const no=()=>reply(label+'Gate · Güncel giriş fırsatı yok.')
      if(!p)return no()
      const high=Math.max(a,hi(recent)),low=Math.min(b,lo(recent)),e=p.entry,w=p.atr*.05
      if((p.side===1?high>=e+p.atr:low<=e-p.atr)||((p.side===1)===(p.kind==='geri çekilme')?low<=e+w:high>=e-w))return no()
      if(await kv.get('bes-gate-plan')===String(end))return reply(label+'Bu plan daha önce bildirildi.')
      await kv.put('bes-gate-plan',String(end))
      return reply(scalpText(p,'Gate ve Bitget vadeli'))
    }catch{return reply(label+unavailable)}
  }finally{busy=false}
}
export default {scheduled,fetch:webhook}


