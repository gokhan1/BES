const projects={QRL:['QRL · ana ağ','www.theqrl.org/'],CELL:['Cellframe · ana ağ','cellframe.net/'],ABEL:['Abelian · ana ağ','www.pqabelian.io/en'],QANX:['QAN · test ve denetim, açık ana ağ teyitsiz','learn.qanplatform.com/about-us/roadmap'],STRK:['Starknet · L1 hedefi 2027 ilk çeyrek','quantum.starkware.co/roadmap'],ALGO:['Algorand · kısmi uygulama','algorand.co/blog/post-quantum-security-frequently-asked-questions'],BNB:['BNB Chain · Hooke yükseltmesi','docs.bnbchain.org/announce/hooke-bsc/'],NAORIS:['NaoX (Naoris) · L1 yol haritası · hedef 2027 ilk çeyrek','www.naox.org/roadmap'],QTC:['Quantus · sembol çakışması','www.quantus.com/tokens/wrapped/sol/'],MINIMA:['Minima · hash tabanlı imzalar','minima.global/technology'],ZAMA:['Zama · FHE gizliliği, zincirin tamamını kapsamaz','www.zama.org/post/zama-post-quantum-roadmap']}
// Setup once: create table bes_private.pilot_milestones(key text primary key, body text not null, created timestamptz default now(), bucket bigint); alter table bes_private.pilot_milestones enable row level security; revoke all on bes_private.pilot_milestones from public,anon,authenticated;
function phases(s,page){if(!page)return null;const raw=page.split(/<body[^>]*>/i)[1]?.split(/<\/body>/i)[0]?.replace(/<(script|style)\b[^>]*>[\s\S]*?<\/\1>/gi,'').replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim();if(!raw||raw.length<250||!(s==='STRK'?/Starknet L1/i:/NaoX/i).test(raw))return null;const found=[];for(const line of raw.split(/[.!]\s+|[.!]$/)){const t=line.trim().replace(s==='STRK'?/^Starknet L1 /i:/^(?:NaoX|Naoris Protocol)(?: L1)? /i,'');if(t===line.trim())continue;const m=t.match(/^(public testnet|public mainnet|mainnet|source code) (is now live|has launched|is live|has been published|has been released)$/i);if(m)found.push(/code/i.test(m[1])?'Kaynak kodu yayımlandı':/testnet/i.test(m[1])?'Açık test ağı başladı':'Ana ağ başladı')}return [...new Set(found)]}
function pilotText(s,events,ok,url){return s+' · Resmî proje · '+(!ok?'Kaynak eksik, yeni teyit yok':events.length?events.join(', '):'Yeni aşama teyit edilmedi')+'\n'+url}
function freshPilot(first,stages,known){return first||!stages?[]:stages.filter(x=>!known.includes(x))}
const pilotUrls=["https://l1.starknet.io/L1/","https://starknet.io/L1/blog/inside-starknet-l1-a-post-quantum-settlement-layer-for-blockchains","https://www.naox.org/roadmap"]
async function official(sql){
 const pages=await Promise.all(pilotUrls.map(async(url,i)=>{try{const r=await fetch(url,{signal:AbortSignal.timeout(4200),redirect:'error'});return r.ok?phases(i===2?'NAORIS':'STRK',await r.text()):null}catch{return null}}))
 const reports=[]
 for(const [s,indices] of [['STRK',[0,1]],['NAORIS',[2]]]){
 const ok=indices.every(i=>pages[i]!==null),url=pilotUrls[indices[0]]
 if(ok)await sql.begin(async tx=>{
 const first=await tx`insert into bes_private.pilot_milestones(key,body,bucket) values(${'base:'+s},${JSON.stringify(indices.map(i=>pages[i]))},0) on conflict do nothing returning key`
 for(const i of indices)for(const item of freshPilot(first.length,pages[i],[]))await tx`insert into bes_private.pilot_milestones(key,body) values(${s+':'+item},${pilotText(s,[item],true,pilotUrls[i])}) on conflict do nothing`
 })
 const [last]=await sql`select body from bes_private.pilot_milestones where key like ${s+':%'} and created>now()-interval '24 hours' order by created desc limit 1`
 reports.push(ok&&last?last.body:pilotText(s,[],ok,url))
 }
 return reports
}
async function pilotRows(sql,bucket){return sql`update bes_private.pilot_milestones set bucket=${bucket} where (bucket is null or bucket=${bucket}) and created>now()-interval '8 hours' returning body`}
async function mutants(sql){const pilot=official(sql).catch(()=>["Resmî proje kaynakları okunamadı."]);const now=Date.now(),t=now-now%H,signal=AbortSignal.timeout(12500),gate='https://api.gateio.ws/api/v4/',bit='https://api.bitget.com/api/v2/',blocked=new Set(),hot=[],blocks=[],news=[];let valid=0
 async function read(url,o={}){try{const host=new URL(url).host;if(blocked.has(host))return [];const r=await fetch(url,{...o,signal,redirect:'error'});if(!r.ok){if([403,429].includes(r.status))blocked.add(host);return []}const j=await r.json();return Array.isArray(j)?j:j.symbols||j.data?.list||j.data||[]}catch{return []}}
 const minInfo=await read('https://api.mexc.com/api/v3/exchangeInfo?symbol=MINIMAUSDT');const identities=await read(gate+'spot/currencies');const feeds=await Promise.all([gate+'spot/tickers',bit+'spot/market/tickers',gate+'futures/usdt/tickers',bit+'mix/market/tickers?productType=USDT-FUTURES','https://api.mexc.com/api/v3/ticker/24hr'].map(u=>read(u)))
 const names=['Gate spot','Bitget spot','Gate vadeli','Bitget vadeli','MEXC spot'];const stamp=x=>new Date(x+10800000).toISOString().slice(0,16).replace('T',' ')
 async function one(s){if(s==='QTC')return 'QTC/USDT · Quantus · Kimlik eşleşmedi, fiyat kapalı\nhttps://www.quantus.com/tokens/wrapped/sol/';const [phase,link]=projects[s],id=s+'USDT',pair=s+'_USDT',list=[];for(let i=0;i<feeds.length;i++){const x=Array.isArray(feeds[i])&&feeds[i].find(a=>(a.currency_pair||a.contract||a.symbol)===(i===0||i===2?pair:id));if(!x)continue;if(s==='MINIMA'&&i===4&&Array.isArray(minInfo)&&minInfo.some(y=>y.symbol==='MINIMAUSDT'&&y.baseAsset==='MINIMA'&&/^Minima$/i.test(y.fullName))){}else if(['MINIMA','NAORIS','ZAMA'].includes(s)){const meta=Array.isArray(identities)&&identities.find(y=>y.currency===s);if(!meta||!({MINIMA:/^Minima$/i,NAORIS:/Naoris|NaoX/i,ZAMA:/^Zama/i})[s].test(meta.name))continue}const p=+(x.last??x.lastPr??x.lastPrice),v=+(x.quote_volume??x.volume_24h_quote??x.usdtVolume??x.quoteVolume),d=x.change_percentage!=null?+x.change_percentage:100*Number(x.change24h??x.priceChangePercent);if(!(p>0&&v>0&&Number.isFinite(d))||x.ts&&Math.abs(+x.ts-now)>180000)continue;list.push({i,p,v,d})}
 const best=f=>list.filter(f).sort((a,b)=>b.v-a.v)[0],spot=best(x=>x.i<2||x.i===4),future=best(x=>x.i===2||x.i===3),pick=spot||future;let b=s+'/USDT · '+phase+'\nhttps://'+link
 for(const x of [spot,future])if(x)b+='\n'+names[x.i]+' '+x.p+' · '+x.d.toFixed(2)+'% · '+Math.round(x.v).toLocaleString('tr-TR')+' USDT'+(x.v<100000?' düşük hacim':'')
 if(!pick)return b+'\nFiyat doğrulanamadı';const i=pick.i,u=[gate+'spot/candlesticks?currency_pair='+pair+'&interval=4h',bit+'spot/market/candles?symbol='+id+'&granularity=4h',gate+'futures/usdt/candlesticks?contract='+pair+'&interval=4h',bit+'mix/market/candles?symbol='+id+'&productType=USDT-FUTURES&granularity=4H','https://api.mexc.com/api/v3/klines?symbol='+id+'&interval=4h'][i];const raw=await read(u+'&limit=260');if(!Array.isArray(raw))return b;const a=raw.map(x=>i===0?[x[0]*1000,+x[5],+x[3],+x[4],+x[2],+x[1]]:i===2?[x.t*1000,+x.o,+x.h,+x.l,+x.c,+x.sum]:[...x.slice(0,5),x[i===4?7:6]].map(Number)).filter(x=>x[0]<t).sort((x,y)=>x[0]-y[0]);if(a.length<90||a.some(([z,o,h,l,c,v],j)=>z!==t-(a.length-j)*H||!(l>0&&l<=Math.min(o,c)&&h>=Math.max(o,c)&&v>=0)))return b+'\n4 saat teyitsiz';const c=a.at(-1)[4],avg=a.slice(-21,-1).reduce((s,x)=>s+x[5],0)/20;if(!avg)return b;const ratio=a.at(-1)[5]/avg;valid++;if(ratio>=1.5&&c>a.at(-2)[4]&&pick.v>=100000)hot.push(s);const k=a.length-t%86400000/H,w=k-6*((new Date(t).getUTCDay()+6)%7),trend=(j,n)=>a[j-1][4]>a[j-n-1][4]?'↑':a[j-1][4]<a[j-n-1][4]?'↓':'→',last=a.slice(-42);return b+'\n'+names[i]+' 4sa '+ratio.toFixed(2)+'× · Gün '+trend(k,6)+' Hafta '+trend(w,42)+'\n7g dip '+Math.min(...last.map(x=>x[3]))+' · Dönüş için 4sa > '+Math.max(...a.slice(-6).map(x=>x[2]))+levels4(a,c)}
 const syms=Object.keys(projects);for(let i=0;i<syms.length;i+=3)blocks.push(...await Promise.all(syms.slice(i,i+3).map(one)))
 const bg=await read(bit.replace('/v2/','/v3/')+'public/annoucements?language=en_US&annType=latest_news&limit=20');const rows=await read(gate+'ann/list_article',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({page:'1',size:'50',lang:'en',pinned:0,timer:'2'})});const both=[...(Array.isArray(rows)?rows:[]),...(Array.isArray(bg)?bg.filter(x=>/^https:\/\/(www\.)?bitget\.com\//.test(x.annUrl)).map(x=>({id:x.annId,title:x.annTitle,created_t:Number(x.createdTime)/1000,link:x.annUrl})):[])];for(const x of both){const title=String(x.title),date=1000*Number(x.release_timestamp||x.created_t);if(!(date<=now&&now-date<604800000)||!/^\d+$/.test(x.id))continue;const known=syms.find(s=>s!=='QTC'&&title.split(/[^A-Za-z0-9]+/).includes(s));if(known||/post.quantum|quantum.resistant|quantum.safe|ML.DSA|SLH.DSA/i.test(title))news.push((known?(x.link?'Bitget ':'Gate ')+known+'/USDT':'İnceleme · kimlik teyitsiz')+' '+stamp(date)+' '+title.slice(0,80)+'\n'+(x.link||'https://www.gate.com/announcements/article/'+x.id))}
 const officialLines=await pilot,priority=hot.filter(s=>officialLines.some(x=>x.startsWith(s+' ·')&&/başladı|yayımlandı/.test(x)));const alert=hot.length>=2?'Kuantum izleme · Hacimli yükseliş '+hot.sort().join(', ')+' · /mutantlar':'';let body='Mutantlar · '+stamp(now)+' TSİ · 24sa değişim ve hacim\nHacimli yükseliş '+hot.length+'/'+valid+' · 4sa artış ≥1,5× hacim · 24sa ≥100 bin USDT · Giriş sinyali değildir.';body+='\nResmî gelişme + hacim + fiyat artışı · '+(priority.join(', ')||'eşleşme yok, yalnız izle');for(const line of blocks.concat(officialLines,news.length?news.slice(0,2).map(x=>'Borsa duyurusu · '+x):['Borsa duyurularında eşleşme yok. İncelenen başlık '+both.length+'.']))if(html(body+'\n\n'+line).length<3800)body+='\n\n'+line;await sql`insert into bes_private.mutants(id,created,body,alert) values(1,now(),${body},${alert}) on conflict(id) do update set created=now(),body=excluded.body,alert=excluded.alert`;return 'MINIMA '+(minInfo[0]?.fullName||'teyitsiz')+' kimlik '+(Array.isArray(identities)?identities.filter(y=>['MINIMA','NAORIS','ZAMA'].includes(y.currency)).map(y=>y.name).join(','):'-')+' grafik '+valid+' · kaynak '+feeds.map(x=>x.length||0).join('/')+' · hareket '+hot.length}
function html(s){return s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replace(/\b([A-Z0-9]{1,24}\/USDT)\b/g,'<b>$1</b>').replaceAll(' · TP1 ','\nTP1 ').replaceAll(' · TP2 ','\nTP2 ')}
const H=14400000
function levels4(a,c){const hi=new Set(),lo=new Set();for(let i=2;i<a.length-2;i++){const h=a[i][2],l=a[i][3],n=[a[i-2],a[i-1],a[i+1],a[i+2]];if(h>c&&n.every(x=>x[2]<h))hi.add(h);if(l<c&&n.every(x=>x[3]>l))lo.add(l)}const f=(s,d)=>[...s].sort((x,y)=>d*(x-y)).slice(0,2).join(' / ')||'teyit yok';return '\nDestek '+f(lo,-1)+'\nDirenç '+f(hi,1)}
function early(a,px){const last=a.at(-1),c=last[4],box=a.slice(-7,-1),prev=a.slice(-25,-7),avg=(b,f)=>b.reduce((s,x)=>s+f(x),0)/b.length,span=x=>x[2]-x[3],hi=Math.max(...box.map(x=>x[2])),lo=Math.min(...box.map(x=>x[3])),width=hi-lo,v=last[5]/avg(prev,x=>x[5]),day=a.filter(x=>(x[0]+14400000)%86400000===0),side=Math.sign(day.at(-1)[4]-day.at(-2)[4]),edge=side>0?hi:lo,dist=side*(edge-c),zone=edge-side*width*.35,invalid=edge-side*width*.6;if(!(side&&width>0&&avg(box,span)<.8*avg(prev,span)&&v>=1.2&&isFinite(v)&&last[5]>box.at(-1)[5]&&side*(c-box.at(-1)[4])>0&&dist>0&&dist<=width*.35&&side*(edge-px)>0&&side*(px-zone)>=0&&Math.abs(px-invalid)/px<.025&&last[2]<=hi&&last[3]>=lo))return;return {side,edge,zone,invalid,v}}
function turn(d,s){const c=d.at(-1)[4],prior=d.slice(-21,-1),older=d.slice(-60,-21),ext=(b,k)=>Math.max(...b.map(x=>k*x[k>0?2:3])),line=s*ext(prior,s),bad=-s*ext(prior,-s),move=s*(d.at(-21)[4]/d.at(-60)[4]-1),vol=d.at(-1)[6]/(prior.reduce((n,x)=>n+x[6],0)/20),lift=ext(prior.slice(-10),-s)<=ext(prior.slice(0,10),-s),mom=s*(c-d.at(-4)[4])>0,base=move<=-.2&&lift&&ext(prior,1)+ext(prior,-1)<ext(older,1)+ext(older,-1);if(!base||!isFinite(vol)||s*(c-bad)<=0)return;return {line,bad,vol,mom,ok:s*(c-line)>0&&vol>=1.5&&mom}}
const dt4=n=>new Date(n+10800000).toISOString().slice(0,16).replace('T',' ')+' TSİ',fmt4=x=>+x.toPrecision(7)
function turnText(sym,d,s,k,px,now){const up=s>0,c=d.at(-1)[4],valid=k.ok&&s*(px-k.line)>0;return sym+'/USDT · Bitget vadeli · '+(up?'Dip LONG':'Tepe SHORT')+' · '+px+' · '+dt4(now)+'\n'+(valid?'Günlük dönüş teyitli · geri test bekle':'Erken aday · teyit bekle, giriş yok')+'\nUzun '+(up?'düşüş':'yükseliş')+' sonrası daralma · 3 günlük ivme '+(k.mom?'uyumlu':'zayıf')+' · hacim '+k.vol.toFixed(2)+'×\nGünlük kapanış '+(up?'> ':'< ')+k.line+' ve hacim ≥1,5× (20 gün) · son kapanış '+c+'\nGeçersiz '+(up?'altı ':'üstü ')+(valid?k.line:k.bad)+levels4(d,px)}
async function bar4(g,get,clock,key,eligible){const now=clock(),t=now-now%Q,end=now-now%H;const r=await get(g?'https://api.gateio.ws/api/v4/futures/usdt/candlesticks?interval=4h&limit=100&contract='+key:'https://api.bitget.com/api/v2/mix/market/candles?productType=USDT-FUTURES&granularity=4H&limit=100&symbol='+key,{redirect:'error'});if(!r.ok){if([403,429].includes(r.status))hold.set(g?'Gate':'Bitget',now+3600000);return {t}}
 const j=await r.json(),raw=g?j:j.data;if(!Array.isArray(raw))return {t};const a=raw.map(x=>g?[x.t*1000,+x.o,+x.h,+x.l,+x.c,+x.sum]:[...x.slice(0,5),x[6]].map(Number)).filter(x=>x[0]<end).sort((x,y)=>x[0]-y[0]);if(a.length<50||a.some(([u,o,h,l,c,v],i)=>u!==end-(a.length-i)*H||!(l>0&&l<=Math.min(c,o)&&h>=Math.max(c,o)&&v>=0)))return {t}
 const v={t,bid:a.at(-1)[4],symbol:key},row=eligible.get(key),px=+(g?row.highest_bid:row.bidPr),k=early(a,px);if(k)v.candidate=key.replace(/_?USDT$/,'/USDT')+' · '+(g?'Gate':'Bitget')+' vadeli · '+px+' · '+dt4(now)+'\nErken aday '+(k.side>0?'LONG':'SHORT')+' · tetik bekle · günlük yön uyumlu\n4sa sıkışma · hacim '+k.v.toFixed(2)+'× · izleme alanı '+fmt4(Math.min(k.zone,k.edge))+'–'+fmt4(Math.max(k.zone,k.edge))+'\n4sa kapanış '+(k.side>0?'> ':'< ')+k.edge+' ve hacim ≥1,5× (önceki 18 mum) · kırılımı kovalama\nGeçersiz '+(k.side>0?'altı ':'üstü ')+fmt4(k.invalid)+levels4(a,k.edge);return v}
async function four(sql){const now=Date.now(),bucket=now-now%H,signal=AbortSignal.timeout(9500),v=await Promise.all([true,false].map(g=>market(g,signal,null,fetch,Date.now,bar4))),m=new Map();for(const x of v)if(!x.reason)for(const p of x.items)m.set(p.symbol.replace('_',''),p.candidate);if(Date.now()-bucket>=H)throw Error();const rows=await sql`select body from bes_private.bulletins where received>=to_timestamp(${bucket}/1000.0) and created>now()-interval '4 hours' order by received desc limit 5`;const [theme]=await sql`select alert from bes_private.mutants where id=1 and created>=to_timestamp(${bucket}/1000.0) and alert<>''`;if(theme)rows.unshift({body:theme.alert});rows.unshift(...await pilotRows(sql,bucket).catch(()=>[]));let body='BES · 4 saat · '+new Date(bucket+10800000).toISOString().slice(0,16).replace('T',' ')+' TSİ\nİzleme · Deneysel · '+v.map(x=>x.exchange+' '+x.checked+(x.reason?' kısmi':'')).join(' / ');for(const x of [...m.values()].slice(0,5).concat(rows.map(x=>x.body)))if(html(body+'\n\n'+x).length<3700)body+='\n\n'+x;if(!m.size&&!rows.length)body+=v.some(x=>x.checked)?'\nYeni izleme adayı yok.':'\nGüncel veri doğrulanamadı.';await sql`insert into bes_private.four(bucket,body) values(${bucket},${body}) on conflict(bucket) do update set body=excluded.body,finished=now()`;return {body,bucket,count:m.size+rows.length}}
function checks(){const a=Array.from({length:112},(_,i)=>[i*Q,10,11,9,10,50000]);a[25][2]=13;a[40][2]=12;a[55][3]=7;a[72][3]=8;a[111][2]=99;const t=112*Q,b=closed([...a,[t,10,100,1,12,1]],t),[u,l]=pivots(b,10);return [b.length===112,u.length===2&&u[0][0]===12&&u[1][0]===13,l.length===2&&l[0][0]===8&&l[1][0]===7,closed(a.slice(0,-1),t).length===0,closed(a.filter((_,i)=>i!==71),t).length===0,frames(a,16).length===7,frames(a,4).length===28,!scalpPlan(a,t,.002),!scalpPlan(a,t,0)].filter(Boolean).length}
async function quick(sql,test=false){
 const now=Date.now(),t=now-now%Q,signal=AbortSignal.timeout(6000)
 const data=await Promise.all([true,false].map(async g=>{const exchange=g?'Gate':'Bitget';const [paused]=await sql`select 1 from bes_private.limits where venue=${exchange} and until_at>now()`;if(paused)return {exchange,reason:'bekleme',items:[]};const v=await market(g,signal);if(hold.get(exchange)>now)await sql`insert into bes_private.limits values(${exchange},to_timestamp(${hold.get(exchange)}/1000.0)) on conflict(venue) do update set until_at=greatest(bes_private.limits.until_at,excluded.until_at)`;return v}))
 const info=data.map(v=>v.exchange+' '+(v.checked||0)+' grafik'+(v.reason?' ('+v.reason+')':'')).join(' · ')
 if(Date.now()-t>=865000)return info+'\nYeni kapanış bekleniyor.'
 const items=new Map();for(const v of data)if(!v.reason&&v.t===t)for(const x of v.items)if(x.t===t)items.set(x.symbol.replace('_',''),x.candidate)
 if(test)return info+' · aday '+items.size
 if(!items.size)return info+'\n'+(data.some(v=>v.checked)?'Gir-çık yok. Saatlik yön, hacim, ilk temas ve maliyeti karşılayan iki pivot birlikte teyit edilmedi.':'Güncel grafik doğrulanamadı.')
 const [claimed]=await sql`update bes_private.manual set notified=${t} where id=1 and (notified is null or notified<${t}) returning id`
 return info+'\n'+(claimed?[...items.values()].slice(0,5).join('\n\n'):'Aynı kapanış daha önce bildirildi.')
}
const Q=900000
function closed(rows,t){const a=rows.filter(x=>x[0]<t);return a.length>=96&&a.every(([u,o,h,l,c,v],i)=>u===t-(a.length-i)*Q&&[o,h,l,c,v].every(Number.isFinite)&&l>0&&l<=Math.min(o,c)&&h>=Math.max(o,c)&&v>=0)?a:[]}
function frames(rows,n){const out=[];for(let i=0;i+n<=rows.length;i++){if(rows[i][0]%(Q*n))continue;const a=rows.slice(i,i+n);out.push([a[0][0],a[0][1],Math.max(...a.map(x=>x[2])),Math.min(...a.map(x=>x[3])),a.at(-1)[4]])}return out}
function pivots(rows,ref,daily=[]){const up=new Map(),down=new Map();for(const [label,a] of [['15dk',rows],['1sa',frames(rows,4)],['4sa',frames(rows,16)],['1g',daily]])for(let i=2;i<a.length-2;i++){const b=[a[i-2],a[i-1],a[i+1],a[i+2]],h=a[i][2],l=a[i][3];if(h>ref&&b.every(x=>x[2]<h))up.set(h,label);if(l<ref&&b.every(x=>x[3]>l))down.set(l,label)}return [[...up].sort((a,b)=>a[0]-b[0]),[...down].sort((a,b)=>b[0]-a[0])]}
function report(a,d=[]){if(!a.length)return 'Seviyeler doğrulanamadı';const c=a.at(-1)[4],[u,l]=pivots(a,c,d),fmt=b=>b.slice(0,2).map(([v,z])=>v+' ('+z+' '+(100*(v/c-1)).toFixed(2)+'%)').join(' / ')||'teyit yok';return '15 dk kapanış '+c+' · Destek '+fmt(l)+' · Direnç '+fmt(u)}
async function dipLevels(sym,d,now,read){try{const j=await read('https://api.bitget.com/api/v2/mix/market/candles?productType=USDT-FUTURES&granularity=15m&limit=320&symbol='+sym+'USDT');return report(closed(j.data.map(x=>[...x.slice(0,5),x[6]].map(Number)).sort((a,b)=>a[0]-b[0]),now-now%Q),d)}catch{return 'Gün içi seviyeler doğrulanamadı'}}
function burst(a){const r=a.at(-1),b=a.slice(-13,-1),v=b.map(x=>x[5]).sort((x,y)=>x-y),m=(v[5]+v[6])/2;if(!m)return null;const c=r[4],gain=c/a.at(-2)[4]-1,hour=c/a.at(-5)[4]-1,volume=r[5]/m,resistance=Math.max(...a.slice(-5,-1).map(x=>x[2]));if(volume>=1.8&&gain>=.005&&gain<=.06&&hour>=.008&&hour<=.12&&c>resistance&&c<=resistance*1.04&&(c-r[3])/(r[2]-r[3])>=.65)return {gain,volume,resistance,levels:report(a),confirm:r[2]}}
// Zipp is secondary news only. No price or order logic consumes it.
async function zFeed(load=fetch){
 try{const r=await load('https://zippfeed.com/api/v1/news/latest?lang=tr-TR&limit=30',{signal:AbortSignal.timeout(3500),redirect:'error'})
 if(r.ok){const j=await r.json();if(Array.isArray(j.items))return j.items.slice(0,30)}}catch{}
 return []
}
function zKey(s){return s.toLocaleLowerCase('tr').replace(/[^\p{L}\d]/gu,'')}
function zPick(items,now,prior=[]){
 const out=[],seen=prior.map(x=>zKey(x.body)),ids=new Set()
 for(const x of items){
 const ts=Date.parse(x?.published_at),p=x?.importance
 if(x?.language!=='tr-TR'||!Number.isSafeInteger(x.id)||!(ts<=now&&now-ts<14400000)||!Number.isInteger(p)||p<80||p>100)continue
 const clean=s=>typeof s==='string'?s.replace(/[\s\u0000-\u001f\u202a-\u202e\u2066-\u2069]+/g,' ').trim():''
 const title=clean(x.title),src=clean(x.source?.name),link=clean(x.url),t=title.toLocaleLowerCase('tr')
 if(!src||src.length>55||title.length<15||title.length>200||!/^https:\/\/zippfeed\.com\/tr-TR\/a\/[a-z0-9-]{3,180}$/.test(link)||/https?:|www\.|t\.me\/|tahmin|söylenti|iddia|beklenti|olabilir|kampanya|bonus|ödül|hisse|endeks|forex|altın|gümüş|\?/.test(t+' '+src.toLowerCase()))continue
 if(!/hack|saldırı|güvenlik açığı|çalındı|istismar|para çekim.*durdur|kilit açıl|ana ağ|mainnet|hard fork|protokol güncelle|iflas|yaptırım|lisans aldı|yasa(klandı|laştı)|etf.*onaylandı|dava açtı/.test(t))continue
 const syms=[...new Set((Array.isArray(x.tags)?x.tags:[]).filter(s=>typeof s==='string'&&/^[#$][A-Z0-9]{2,16}$/.test(s)).map(s=>s.slice(1)).filter(s=>coins.has(s)))].slice(0,3)
 if(!syms.length)continue
 const id='zipp:'+x.id,key=zKey(title),url=clean(x.source.url).split(/[?#]/)[0]
 if(ids.has(id)||seen.some(s=>s.includes(key))||prior.some(y=>url.length>15&&y.body.includes(url)))continue
 ids.add(id);seen.push(key);prior=[...prior,{body:url}]
 const body='Zipp · '+src+' · önem '+p+'/100 · '+new Date(ts+10800000).toISOString().slice(0,16).replace('T',' ')+' TSİ\n'+syms.join(', ')+' · '+title+'\nBirincil kaynaktan teyit gerekli · '+link
 out.push({id,body,ts,p})
 }
 return out.sort((a,b)=>b.p-a.p||b.ts-a.ts).slice(0,2)
}
async function zCheck(){
 const n=Date.now(),a={language:'tr-TR',id:1,importance:85,published_at:new Date(n).toISOString(),tags:['$BTC'],source:{name:'A & B'},title:'Bitcoin ağında güvenlik açığı <test>',url:'https://zippfeed.com/tr-TR/a/test'}
 const pick=(d={})=>zPick([{...a,...d}],n),b=pick()[0]?.body||'',live=await zFeed()
 const tests=[b.includes('85/100')&&b.includes('TSİ')&&b.includes('teyit gerekli'),html(b).includes('&lt;test&gt;')&&html(b).includes('&amp;'),!pick({published_at:new Date(n-14400000).toISOString()}).length,!pick({published_at:new Date(n+1).toISOString()}).length,!pick({importance:79}).length,!pick({title:'Bitcoin fiyatı yükseldi',sentiment:'BULLISH'}).length,!pick({url:'https://example.com'}).length,!pick({tags:[]}).length,zPick([a,{...a,id:2}],n).length===1,!zPick([a],n,[{body:b}]).length,!(await zFeed(async()=>{throw Error()})).length,!(await zFeed(async()=>({ok:false}))).length]
 return tests.filter(Boolean).length+'/12 · Türkçe '+live.filter(x=>x.language==='tr-TR').length+' · uygun '+zPick(live,n).length
}
// Setup: create table bes_private.dip_watch(sym text primary key, born float8 not null, first_px float8 not null, resistance float8 not null, daily float8 not null, pivots jsonb not null, state text default 'watch', note text); alter table bes_private.dip_watch enable row level security; revoke all on bes_private.dip_watch from public,anon,authenticated;
// Enable after preview: select cron.schedule('bes-dip-watch','2,17,32,47 * * * *',$$select bes_private.dispatch('watch-'||(floor(extract(epoch from now())/900)*900000)::bigint::text)$$);
// Rollback: select cron.unschedule('bes-dip-watch'); restore BES-mutantlar-pilot.js at 25e2338.
function dipBreak(w,rows,now){const q=900000,t=now-now%q,p=w.resistance,h=t-t%3600000,day=t-t%86400000;if(now-t>300000||t-q<w.born||now-w.born>=86400000||!(w.first_px>0&&w.first_px<p))return;const a=rows.filter(x=>x[0]<t).slice(-21);if(a.length!==21||a.some((x,i)=>x[0]!==t-(21-i)*q||!(x[4]>0&&x[6]>=0&&Number.isFinite(x[6]))))return;const get=u=>a.find(x=>x[0]===u-q)?.[4],c=get(t),avg=a.slice(0,20).reduce((s,x)=>s+x[6],0)/20,v=a[20][6]/avg;if(!(avg>0&&v>=1.5&&get(t-q)<=p&&c>p&&c<=p*1.02&&get(h)>get(h-3600000)))return;return {t,c,v,day:rows.find(x=>x[0]===day-q)?.[4]}}
async function registerDip(sql,sym,d,first,daily){
 if(!(first>0&&Number.isFinite(first)))return
 const peaks=d.filter((x,i)=>i>=2&&i<d.length-2&&[-2,-1,1,2].every(j=>x[2]>d[i+j][2])).map(x=>x[2]);const pivots=[...new Set([...peaks,daily])].filter(x=>x>first).sort((a,b)=>a-b);if(!pivots.length)return
 const born=Date.now();await sql`insert into bes_private.dip_watch as w(sym,born,first_px,resistance,daily,pivots) values(${sym},${born},${first},${pivots[0]},${daily},${sql.json(pivots)}) on conflict(sym) do update set born=excluded.born,first_px=excluded.first_px,resistance=excluded.resistance,daily=excluded.daily,pivots=excluded.pivots,state='watch',note=null where w.born<=excluded.born-86400000`
}
async function dipTick(sql,send){
 const now=Date.now(),signal=AbortSignal.timeout(8000),ts=n=>new Date(n+10800000).toISOString().slice(0,16).replace('T',' ')+' TSİ'
 const jobs=send?await sql`select * from bes_private.dip_watch where born>${now-86400000} and state='watch' order by born limit 18`:[{sym:'FARTCOIN',born:1798769640000,first_px:.0596,resistance:.05991},{sym:'POPCAT',born:1798769640000,first_px:.02607,resistance:.02623}]
 let checked=0,alerts=0,stop=false;const log=[]
 async function one(w){const r=await fetch('https://api.bitget.com/api/v2/mix/market/candles?productType=USDT-FUTURES&granularity=15m&limit=100&symbol='+w.sym+'USDT'+(send?'':'&endTime=1798821000000'),{signal,redirect:'error'});if(!r.ok){if([403,429].includes(r.status))stop=true;return}
 const j=await r.json(),a=j.data.map(x=>x.map(Number)).sort((a,b)=>a[0]-b[0]);if(!send){const results=a.filter(x=>x[0]>=w.born&&x[0]+900000<=1798821000000&&dipBreak(w,a,x[0]+900000));log.push(w.sym+' '+a.length+' mum '+results.length+' teyit');return}
 const n=Date.now(),live=a.at(-1);if(live[0]!==n-n%900000||Math.abs(n-j.requestTime)>30000)return;checked++
 const k=dipBreak(w,a,n),p=w.resistance;if(!k||!(live[4]>p&&live[4]<=1.02*p))return
 const next=w.pivots.find(x=>x>Math.max(live[4],k.c)*1.003),body=w.sym+'/USDT · Bitget vadeli · Uzun dip kırılımı\nAday '+ts(w.born)+' · ilk fiyat '+w.first_px+'\n'+ts(k.t)+' · 15 dk kapanış '+k.c+' > '+p+' · hacim '+k.v.toFixed(2)+'× · saatlik yükseliş\nGünlük dönüş > '+w.daily+' · '+(k.day>w.daily?'teyitli':'teyit yok')+'\nSonraki direnç '+(next||'belirlenemedi')+' · 15 dk kapanış '+p+' altındaysa geçersiz\nYükselişi kovalama. İzleme uyarısı, gerçek emir değil.'
 const won=await sql`update bes_private.dip_watch set state='pending',note=${body} where sym=${w.sym} and born=${w.born} and state='watch' returning sym`;if(!won.length)return
 const result=await send(body);if(result?.message_id){alerts++;await sql`update bes_private.dip_watch set state='sent' where sym=${w.sym} and born=${w.born}`}}
 for(let i=0;i<jobs.length&&!stop&&!signal.aborted;i+=3){await Promise.allSettled(jobs.slice(i,i+3).map(one));if(i+3<jobs.length)await new Promise(done=>setTimeout(done,350))}
 return send?'dip '+checked+'/'+jobs.length+' teslim '+alerts:log.join(' · ')
}
async function digest(sql){
 const feed=zFeed()
 const now=Date.now(),day=86400000,slot=Math.floor(now/H),pool=[...coins],signal=AbortSignal.timeout(8500)
 let news=0,daily=0,found=0,sources=0
 const save=async(id,kind,body,ts)=>{const rows=await sql`insert into bes_private.bulletins(id,kind,body,created) values(${id},${kind},${body},to_timestamp(${ts}/1000.0)) on conflict do nothing returning id`;found+=rows.length;return rows.length}
 const read=async(url,o={})=>{const r=await fetch(url,{...o,signal,redirect:'error'});if(!r.ok){if(r.status===400&&url.includes('/candles?'))return {data:null};throw Error()}return r.json()}
 const articles=async(g)=>{const types=['coin_listings','symbol_delisting','security','latest_news','product_updates'];const j=g?await read('https://api.gateio.ws/api/v4/ann/list_article',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({page:'1',size:'50',lang:'en',pinned:0,timer:'2'})}):await read('https://api.bitget.com/api/v3/public/annoucements?language=en_US&annType='+types[slot%5]+'&limit=10');const rows=j.data?.list||j.data;if(!Array.isArray(rows)||!rows.length)return;sources++;for(const x of rows){news++;const title=String(g?x.title:x.annTitle),ts=g?1000*Number(x.release_timestamp||x.created_t):Number(x.createdTime),url=g?'https://www.gate.com/announcements/article/'+x.id:x.annUrl
 if(!(now>=ts&&now-ts<day)||!/^https:\/\/(www\.)?(gate|bitget)\.com\//.test(url)||/stock|tradfi|forex|index|ETF|bonus|giveaway|reward|coupon|maintenance|competition|VIP|copy trading|dividend|gold|silver/i.test(title))continue
 const cat=/delist|exploit|security|unlock/i.test(title)?'Risk veya arz':/listing|list .*trading/i.test(title)?'Listeleme':/mainnet|testnet|upgrade|hard fork|migration|governance|tokenomics/i.test(title)?'Protokol gelişmesi':'';if(!cat)continue
 const symbols=[...new Set(title.match(/\b[A-Z0-9]{2,18}\b/g)||[])].map(s=>s.replace(/USDT$/,'')).filter(s=>coins.has(s));if(!symbols.length)continue
 await save('news:'+url,'haber',(g?'Gate':'Bitget')+' · '+cat+' · '+symbols.map(x=>x+'/USDT').join(', ')+' · '+new Date(ts+10800000).toISOString().slice(0,16)+' TSİ\n'+url,ts)}}
 const dip=async()=>{for(let i=0;i<6&&daily<3&&!signal.aborted;i++){const sym=pool[(slot*3+i)%pool.length];const j=await read('https://api.bitget.com/api/v2/mix/market/candles?productType=USDT-FUTURES&granularity=1Dutc&limit=101&symbol='+sym+'USDT');if(j.code==='429'||j.code==='40010')break;if(!Array.isArray(j.data))continue
 const d=j.data.map(r=>r.map(Number)).filter(r=>r[0]+day<=now).sort((a,b)=>a[0]-b[0]).slice(-100);if(d.length<60||d.some((r,n)=>r[0]!==Math.floor(now/day)*day-(d.length-n)*day||!(r[2]>=r[4]&&r[4]>=r[3]&&r[3]>0&&r[6]>=0)))continue;daily++

 const live=j.data.find(x=>+x[0]===now-now%day),px=+live?.[4];if(!(px>0&&Math.abs(Date.now()-j.requestTime)<30000))continue
 for(const s of [1,-1]){const k=turn(d,s);if(!k||s*(px-k.bad)<=0)continue;const added=await save((s>0?'dip:':'top:')+sym+':'+d.at(-1)[0],'dip',turnText(sym,d,s,k,px,now),now);if(added&&s>0&&!k.ok)await registerDip(sql,sym,d,px,k.line).catch(()=>{})}}}
 await Promise.allSettled([articles(true),articles(false),dip()]);
 try{const items=await feed;if(items.length){const prior=await sql`select body from bes_private.bulletins where kind='haber' and created>now()-interval '24 hours'`;for(const x of zPick(items,Date.now(),prior))await save(x.id,'haber',x.body,x.ts);sources++;news+=items.length}}catch{}
 return 'kaynak '+sources+' haber '+news+' günlük '+daily+' yeni '+found
}
// Closed 15m futures rows only. No order interface.
function scalpPlan(hist,t,spread){if(!(spread>=0&&spread<=.001)||t%Q||hist.length<96)return null
 const bars=hist.slice(-16),n=15,c=bars[n][4],h=frames(hist,4),moveHour=h.at(-1)[4]-h.at(-2)[4]
 const mean=bars.slice(n-12,n).reduce((s,x)=>s+x[5],0)/12
 if(mean<30000||bars[n][5]<1.4*mean)return null
 let atr=0
 for(let i=n-13;i<=n;i++)atr+=(Math.max(bars[i][2],bars[i-1][4])-Math.min(bars[i][3],bars[i-1][4]))/14
 const cost=.0012+spread+.0006+.0002
 if(atr<c*cost||atr>.02*c)return null
 for(const side of [1,-1]){
  if(side*moveHour<=0||side*(c-bars[14][4])<=0||side*(c-bars[14][4])>2*atr||side*(c-bars[11][4])>4*atr)continue
  const edge=x=>side*x[side===1?2:3],level=Math.max(...bars.slice(n-12,n).map(edge))
  const zone=Math.max(...bars.slice(0,n-12).map(edge)),p=side*c
  if(p-level>.6*atr)continue
  const pull=p>level,e=pull?level:level+.1*atr
  if(Math.abs(e-p)>atr||zone>e&&zone-e<2*atr||(!pull&&level-p<.05*atr))continue
  if(Math.abs(e-p)<=.05*atr)continue
  const entry=side*e,stop=entry-side*atr
  const targets=pivots(hist,entry)[side===1?0:1];if(targets.length<2)continue
  const [[tp1],[tp]]=targets;if(side*(tp1-entry)<Math.max(atr,c*cost+.05*atr)||side*(tp-entry)<2*atr)continue
  const rr=(side*(tp1-entry)-c*cost-.05*atr)/(1.05*atr+c*cost);if(rr<1||side*(tp1-entry)>3*atr||side*(tp-entry)>5*atr)continue
  return {rr,t,side,kind:pull?'geri çekilme':'kırılım',entry,stop,tp1,tp,cost,atr,expires:t+1800000}
 }
 return null
}
function scalpText(p,s){
 const price=x=>+x.toPrecision(7)
 const stamp=x=>new Date(x+10800000).toISOString().slice(0,16).replace('T',' ')+' TSİ'
 const w=p.atr*.05
 return '⚡ Gir-çık · '+s+' · 15 dk · '+(p.side===1?'Yükseliş (LONG)':'Düşüş (SHORT)')+' · '+p.kind+'\nFiyat '+p.bid+' · net ödül/risk '+p.rr.toFixed(2)+' · tetik bekle\n'+stamp(p.t)+' · ilk temas '+price(p.entry-w)+'–'+price(p.entry+w)+'\nStop '+price(p.stop)+' · TP1 '+p.tp1+' · TP2 '+p.tp+'\nGiriş sonu '+stamp(p.expires)+' · en çok 60 dk\nSaatlik yön uyumlu · hacim ≥1,4× · deneysel, test zararda.'
}
const hold=new Map(),slot=900000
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
 const raw=await get((g?'candlesticks':'candles')+q+(g?'&interval=15m':'&granularity=15m')+'&limit=320')
 const rows=raw.map(x=>g?[x.t*1000,+x.o,+x.h,+x.l,+x.c,+x.sum]:[...x.slice(0,5),x[6]].map(Number)).sort((a,b)=>a[0]-b[0])
 const a=quotes.get(symbol)
 const ask=+(g?a.lowest_ask:a.askPr),bid=+(g?a.highest_bid:a.bidPr),ts=g?(a.cur_time<1e11?a.cur_time*1000:+a.cur_time):+a.ts
 const end=clock(),age=end-ts
 if((g?a.contract:a.symbol)!==symbol||!(age>=0&&age<15000&&end-t<870000&&bid>0&&ask>=bid&&(g?a.volume_24h_quote:a.usdtVolume)>=1e6))return no('tazelik veya likidite')
 const recent=rows.filter(x=>x[0]>=t)
 if(recent.length!==1+Math.floor((end-t)/slot)||recent.some(([u,o,h,l,c],i)=>u!==t+i*slot||!(h>=Math.max(o,c)&&l<=Math.min(o,c)&&l>0)))return no('eksik mum')
 const hist=closed(rows,t)
 if(!hist.length)return no('eksik mum')
 const p=scalpPlan(hist,t,2*(ask-bid)/(ask+bid))
 if(!p)return {...no('aday yok'),bid,ask,age,burst:burst(hist)}
 const hi=Math.max(ask,...recent.map(x=>x[2])),lo=Math.min(bid,...recent.map(x=>x[3])),w=.05*p.atr
 if((p.side===1?hi>=p.tp1:lo<=p.tp1)||((p.side===1)===(p.kind==='geri çekilme')?lo<=p.entry+w:hi>=p.entry-w))return no('temas geçti')
 return {symbol,exchange,t,bid,ask,age,candidate:scalpText({...p,bid},exchange+' vadeli '+symbol.replace(/_?USDT$/,'/USDT')),id:exchange+'-'+symbol+'-'+t}
 }catch(e){return no(/^HTTP \d+$/.test(e.message)?e.message:'veri eksik')}
}
// Tüm fiyatları süz, üç hareketli ve dokuz dönüşümlü sözleşmeyi incele.
const coins=new Set('BTC ETH SOL XRP DOGE BNB TRX ADA AVAX DOT LTC BCH LINK SUI TON HBAR NEAR ICP FIL ATOM ETC UNI AAVE COMP CRV MKR SKY ARB OP STRK ZK POL MATIC LDO PENDLE RUNE INJ SEI APT FET RENDER TAO ONDO ENA WLD JUP JTO PYTH PENGU WIF PEPE SHIB FLOKI BONK 1000PEPE 1000BONK 1000SHIB 1000FLOKI 1000SATS 1000RATS SAND MANA AXS GALA IMX ILV ZEC XMR DASH XLM ALGO KAS VET THETA EGLD IOTA STX TIA DYM ZRO W ORDI LRC DYDX GMX SNX CAKE SUSHI 1INCH ENS YFI BAT GRT CHZ MINA KAVA LPT QNT AR AKT HNT BLUR NOT TRUMP BOME MEME MEW TURBO BRETT POPCAT NEIRO PNUT FARTCOIN PUMP HYPE HYPER RIVER BLESS BERA IP KAITO VIRTUAL AERO MORPHO EIGEN ETHFI ZETA JASMY CFX S NEIROETH XTZ APE COW SPX6900'.split(' '))
export function shortlist(rows,g,now){
 const eligible=new Map()
 for(const a of rows){
  const key=g?a.contract:a.symbol
  if(typeof key!=='string'||!coins.has(key.replace(/_?USDT$/,'')))continue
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
export async function market(g,signal,wanted,read=fetch,clock=Date.now,scanner=scan){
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
   const v=await scanner(g,get,clock,key,eligible)
   if(v.t===t&&(v.bid||v.reason==='temas geçti'))out.checked++
   if(!wanted&&v.t===t&&v.burst)(out.early??=[]).push({symbol:key,...v.burst})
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
 if(auto&&(now-bucket<240000||now-bucket>=360000))return new Response(null,{status:204})
 if(!auto&&(!Number.isSafeInteger(id)||id<1))return new Response(null,{status:400})
 const reply=text=>Response.json({text,at:clock()},{headers:{'Cache-Control':'no-store'}})
 // Aynı turda tek otomatik deneme. Manuel komut sayacı ayrıdır.
 if(req.headers.get('x-bes-mode')==='gircik'&&!auto){
 const [ok]=await sql`insert into bes_private.quick(id,at_time) values(1,now()) on conflict(id) do update set at_time=now() where bes_private.quick.at_time<now()-interval '2 minutes' returning id`
 if(!ok)return reply('Gir-çık için iki dakika bekle.')
 const text=await quick(sql);await sql`update bes_private.quick set result=${text.slice(0,95)} where id=1`;return reply(text)
 }
 const [lock]=auto?await sql`update bes_private.manual set auto_bucket=${bucket} where id=1 and (auto_bucket is null or auto_bucket<${bucket}) and (notified is null or notified<${bucket}) returning id`:await sql`insert into bes_private.manual(id,last_id,at_time) values(1,${id},now()) on conflict(id) do update set last_id=excluded.last_id,at_time=excluded.at_time where bes_private.manual.last_id<excluded.last_id and bes_private.manual.at_time<now()-interval '5 minutes' returning id`
 if(!lock)return new Response(null,{status:204})
 const [record]=await sql`select result,finished from bes_private.runs where bucket=${bucket} and finished>now()-interval '15 minutes'`
 if(!record||now-bucket>=865000)return reply('Yeni kapanış taraması bekleniyor.')
 const deadline=AbortSignal.timeout(4500),notes=[],texts=new Map()
 for(const original of record.result){
  const {exchange,seen,liquid,checked}=original
  // GitHub 15 dk otomatik SOL bildirimini korur.
  const items=auto&&req.headers.get('x-bes-only')!=='1'?original.items?.filter(x=>x.symbol.replace('_','')!=='SOLUSDT'):original.items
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
// Frozen last 30% chronological holdout. No fit. 5 bp spread, 12 fee, 6 slip, 2 reserve. Stop first.
async function enginesTest(sql){const result=[]
for(const symbol of ['BTC','ETH','SOL']){try{const j=await (await fetch('https://api.bitget.com/api/v2/mix/market/candles?productType=USDT-FUTURES&granularity=15m&limit=1000&symbol='+symbol+'USDT',{signal:AbortSignal.timeout(4000),redirect:'error'})).json(),now=Date.now(),a=closed(j.data.map(x=>[...x.slice(0,5),x[6]].map(Number)).sort((x,y)=>x[0]-y[0]),now-now%Q);let count=0,net=0,plans=0
 for(let i=Math.max(112,Math.ceil(.7*a.length));i+6<a.length;i++){const p=scalpPlan(a.slice(i-112,i),a[i][0],.0005);if(!p)continue;plans++;let fill=false
 for(let k=i;k<i+2;k++){const x=a[k];if(p.side>0?x[2]>=p.tp1:x[3]<=p.tp1)break;if(x[3]<=p.entry&&x[2]>=p.entry){fill=true;let exit=a[k+3][4];for(const y of a.slice(k,k+4)){if(p.side>0?y[3]<=p.stop:y[2]>=p.stop){exit=p.stop;break}if(y!==x&&(p.side>0?y[2]>=p.tp1:y[3]<=p.tp1)){exit=p.tp1;break}}net+=p.side*(exit/p.entry-1)-p.cost;count++;i=k+3;break}}}
 result.push(symbol+' '+a.length+'/'+plans+'/'+count+'/'+(100*net).toFixed(2))}catch{result.push(symbol+' eksik')}}
 return checks()+'/9 · '+result.join(' · ')+' · '+await quick(sql,true)}
async function job(req,sql){
 const nonce=req.headers.get('x-bes-job')
 if(req.method!=='POST'||! /^[0-9a-f-]{36}$/.test(nonce))return new Response(null,{status:403})
 const [row]=await sql`update bes_private.delivery set started=now() where nonce=${nonce}::uuid and started is null and created>now()-interval '60 seconds' returning job`
 if(!row)return new Response(null,{status:409})
 if(row.job.startsWith('levelcheck-')){const d=await dipLevels('PUMP',[],Date.now(),async url=>{const r=await fetch(url,{redirect:'error',signal:AbortSignal.timeout(4500)});if(!r.ok)throw Error();return r.json()});await sql`update bes_private.delivery set status=${d} where job=${row.job}`;return Response.json({ok:true})}
 if(row.job.startsWith('engines-test-')){const result=await enginesTest(sql);await sql`update bes_private.delivery set status=${result} where job=${row.job}`;return Response.json({ok:true})}
 if(row.job.startsWith('mut-')){const result=await mutants(sql);await sql`update bes_private.delivery set status=${result} where job=${row.job}`;return Response.json({ok:true})}
 if(row.job.startsWith('zippcheck-')){const result=await zCheck();await sql`update bes_private.delivery set status=${result} where job=${row.job}`;return Response.json({ok:true})}
 if(row.job.startsWith('pivotcheck-')){const result=checks()+'/9 · '+await quick(sql,true);await sql`update bes_private.delivery set status=${result} where job=${row.job}`;return Response.json({ok:true})}
 if(row.job.startsWith('digest-')){const result=await digest(sql);await sql`update bes_private.delivery set status=${result} where job=${row.job}`;return Response.json({ok:true})}
 const chat=Deno.env.get('TELEGRAM_CHAT_ID')?.trim(),matches=Deno.env.get('TELEGRAM_BOT_TOKEN')?.match(/(?<![\w-])\d{5,15}:[a-zA-Z0-9_-]{35}(?![\w-])/g),token=matches?.length===1?matches[0]:null
 const api=async(method,body={})=>{
 const r=await fetch('https://api.telegram.org/bot'+token+'/'+method,{method:'POST',redirect:'error',signal:AbortSignal.timeout(4500),headers:{'content-type':'application/json'},body:JSON.stringify(body)})
 const j=await r.json();if(!r.ok||!j.ok)throw Error();return j.result
 }
 let status='ayar'
 try{
 const validChat=x=>/^\d+$/.test(x),validToken=x=>/^\d+:[a-zA-Z0-9_-]{25,}$/.test(x)
 if(!validChat(chat)||!validToken(token)){
 status=validChat(token)&&validToken(chat)?'ters':(!validChat(chat)?'sohbet biçimi ':'')+(!validToken(token)?'bot biçimi':'');throw Error()
 }
 status='bot';const me=await api('getMe');if(!me.is_bot||me.username.toLowerCase()!=='bes_00bot')throw Error()
 status='sohbet';const c=await api('getChat',{chat_id:chat});if(c.type!=='private'||String(c.id)!==chat)throw Error()
 status='webhook';const info=await api('getWebhookInfo')
 const prior='https://bes-radar-test.fizik4371.workers.dev/telegram'
 const dest='https://hamkqgzlyzpuxzptfzdj.supabase.co/functions/v1/bes-telegram'
 if(row.job==='menu-mut-1'&&info.url===dest){
 const scope={type:'chat',chat_id:chat};const old=await api('getMyCommands',{scope});const priorCommands=old.length?old:await api('getMyCommands');const cmds=new Map(priorCommands.map(x=>[x.command,x]));for(const [command,description] of Object.entries({mutantlar:'Kuantum projeleri radarı',gircik:'15 dk vadeli gir-çık tara',tara:'4 saatlik son kapanış',durum:'Tarama durumu',radar:'Radar kapsamı',haber:'Resmî duyurular',takip:'Dip ve dirençler',yardim:'Komutlar'}))cmds.set(command,{command,description});status='menu-pending';await api('setMyCommands',{scope,commands:[...cmds.values()]});const result=await api('getMyCommands',{scope});if(result.some(x=>x.command==='mutantlar')&&priorCommands.every(x=>result.some(y=>y.command===x.command)))status='menu-ok '+result.length
 }
 if(row.job==='dipreview-1')status=await dipTick(sql,null)
 if(row.job==='watch-'+(Date.now()-Date.now()%900000)&&info.url===dest)status=await dipTick(sql,text=>api('sendMessage',{chat_id:chat,text:html(text),parse_mode:'HTML'}))
 if(row.job.startsWith('four-')&&info.url===dest){const f=await four(sql);status=f.body.split('\n')[1]+' · '+f.count;if(row.job==='four-'+f.bucket&&Date.now()-f.bucket<900000&&f.count){status='pending';const sent=await api('sendMessage',{chat_id:chat,text:html(f.body),parse_mode:'HTML',disable_web_page_preview:true});if(sent.message_id)status='four-sent'}}
 if(row.job.startsWith('push-')&&info.url===dest){
 const bucket=Math.floor(Date.now()/900000)*900000
 status='expired'
 if(row.job==='push-'+bucket&&Date.now()-bucket<360000){
 const [k]=await sql`select decrypted_secret as value from vault.decrypted_secrets where name='bes_manual'`
 const [sole]=await sql`select 1 from cron.job where jobname='bes-brief-15' and active`
 const r=await manual(new Request(dest,{method:'POST',headers:{'x-bes-bridge':k.value,'x-bes-only':'1','x-bes-auto':String(bucket)}}),sql)
 status='locked'
 if(r.status===200){const data=await r.json();status='no-plan'
 if(data.bucket===bucket&&data.plans?.length&&Date.now()-data.at<5000&&Date.now()-bucket<360000){
 status='send-pending';const res=await api('sendMessage',{chat_id:chat,parse_mode:'HTML',text:html('BES · 15 dk · Deneysel\n'+data.plans.slice(0,5).join('\n\n'))});if(res.message_id&&String(res.chat.id)===chat)status='sent'
 }}
 }
 }
 if(row.job==='route-1'&&info.url===prior&&!info.pending_update_count){
 status='probe';const [k]=await sql`select decrypted_secret as value from vault.decrypted_secrets where name='bes_direct_hook'`
 if(!/^[a-f0-9]{64}$/.test(k.value))throw Error()
 const p=await fetch(dest,{method:'POST',redirect:'error',headers:{'x-telegram-bot-api-secret-token':k.value,'content-type':'application/json'},body:'{}',signal:AbortSignal.timeout(5000)})
 if(p.status!==204)throw Error()
 status='route-pending';await api('setWebhook',{url:dest,secret_token:k.value,allowed_updates:['message'],drop_pending_updates:false,max_connections:2})
 if((await api('getWebhookInfo')).url===dest)status='direct-ok'
 }
 if(row.job.startsWith('read-route-'))status=info.url===dest?(info.last_error_date>Date.now()/1000-180?'direct-error':'direct-active'):'other'
 if(row.job==='test-4'){
 status='teslim belirsiz';const res=await api('sendMessage',{chat_id:chat,text:'BES · Supabase bağlantı testi. Bu bir işlem sinyali değildir.'})
 if(res.message_id&&String(res.chat.id)===chat)status=info.url===prior?'sent-old-confirmed':'sent-check-route'
 }
 }catch{}
 await sql`update bes_private.delivery set status=${status} where job=${row.job}`
 return Response.json({status})
}
if(typeof Deno!=='undefined'){
 const {default:postgres}=await import('npm:postgres@3.4.5')
 const sql=postgres(Deno.env.get('SUPABASE_DB_URL'),{prepare:false,max:1,idle_timeout:5,connect_timeout:6})
 Deno.serve(req=>(req.headers.has("x-bes-job")?job(req,sql):req.method==="POST"&&req.headers.has("x-bes-bridge")?manual(req,sql):handle(req,sql)).catch(()=>new Response(null,{status:503})))
}
