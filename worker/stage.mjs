import {scalpPlan,scalpText} from './scalp.mjs'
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
    if(cmd==='yardim')return reply('/tara — Gate vadeli SOL_USDT, 15 dk\n/durum — son tarama\n/radar — vadeli erişimi\n/haber — duyuru kontrolleri\n/takip — izlenenler')
    if(cmd==='takip')return reply('15 dk gir-çık · SOL/USDT vadeli\nBitget otomatik bildirim · Gate elle tarama')
    const age=k=>state.last?.[k]?stamp(state.last[k]):'veri yok'
    if(cmd==='haber')return reply('Son duyuru kontrolleri\nGate '+age('GateNews')+'\nBitget '+age('BitgetNews'))
    const label='SOL/USDT vadeli · 15 dk · '+stamp(now)+'\n'
    const unavailable='Cloudflare üzerinden vadeli veriye erişilemiyor. Aday üretilmedi.'
    const status=label+'Son vadeli veri\nGate '+age('Gate')+'\nBitget '+age('Bitget')
    if(cmd==='durum'||cmd==='radar')return reply(status+(hold>now?'\n'+unavailable:'\nYeni kontrol için /tara'))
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
      return reply(scalpText(p,'Gate vadeli SOL_USDT'))
    }catch{return reply(label+unavailable)}
  }finally{busy=false}
}
export {assess,describe,stageScan,webhook}
