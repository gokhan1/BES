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
async function market(get,g,x,t){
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
 const v=core(await chart(s),await chart(b))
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
 const cooldown=state.cooldown||{},cache=state.cache||{},good=state.good||{}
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
   const v=await market(get,g,x,t)
   report[source]=v;last[source]=t;if('c' in v&&v.c){good[source]={t,s:v.s,c:v.c};delete cooldown[host]}
   if(v.status==='CANDIDATE'&&'score' in v)items.push([source+v.s,'BES • Erken hareket adayı '+source+' '+v.s+'\nPuan '+v.score+'/100 • fiyat '+v.c+' • hacim '+v.v.toFixed(2)+'x\nİşlem sinyali değildir. Puan olasılık göstermez.',14400000])
  }catch(e){report[source]={x,status:'ERROR',reason:['coverage','stale','source'].includes(e.message)?e.message:'invalid'}}
 }
 const pair=['SOLUSD','ETHUSD','XRPUSD'][i%3]
 try{
  const v=core(await reference(pair),await reference('XBTUSD'))
  report.Kraken={pair,...v,kind:'SPOT_WATCH_ONLY'}
  last.Kraken=t;good.Kraken={t,s:pair,c:v.c};delete cooldown['api.kraken.com']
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
 if(kv&&!(test&&send&&batch.length))await kv.put('bes-v1',JSON.stringify({cooldown,cache,good,t,last,seen,tested:state.tested||false,report}))
 console.log(JSON.stringify(report))
 return report
}
export default {scheduled}
