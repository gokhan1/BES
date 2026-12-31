"""BES unified read-only radar. No exchange account/API keys or actual orders.
Telegram deliveries require explicit --send and two GitHub secrets.
"""
import argparse,json,os,hashlib,math,sys,re
from urllib.parse import urlencode
from html import unescape
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor
import paper4h as p
import bes_scanner as normal
import bes_burst_radar as burst
import bes_burst_radar_v2 as v2
import bes_radar_pipeline as pipeline
import bes_candidate_analysis as bes
import bes_chart_analysis as charts
import bes_pattern_engine as patterns
import gate_market,bes_base_radar,bes_news

def bitget():
    now=datetime.now(timezone.utc)
    a=normal.scan(p.req('instruments'),p.req('tickers'),p.ms(now))
    b=burst.scan(64)
    return pipeline.combine(a,b,30)
def safe_run(name,fn):
    try:return fn()
    except Exception as exc:return {'error':f'{name}: {type(exc).__name__}: {str(exc)[:150]}'}
def pattern_preview(s,cut):
    try:
        d=burst.bars5(s,cut,900);btc=burst.bars5('BTCUSDT',cut,900)
        result=patterns.current(d,btc);result['trend4h_history_note']='4h EMA21 needs at least 21 closed 4h candles; direct chart separately used.'
        result['burst_v2']=v2.current(d,btc,dict(symbol=s,change24h_pct=0,funding_rate=0))
        # V2 price-volume preview only; current exchange admission used original radar's ticker gates.
        return dict(symbol=s,**result)
    except Exception as e:return dict(symbol=s,error=type(e).__name__)
def gate_pattern(s,cut):
    try:
        d=gate_market.bars(s,cut,900);btc=gate_market.bars('BTC_USDT',cut,900)
        return dict(symbol=s,**patterns.current(d,btc),note='Pattern preview, not BES trade; long timeframe limited.')
    except Exception as e:return dict(symbol=s,error=type(e).__name__)
from bes_stage import enrich,describe

def gather():
    start=datetime.now(timezone.utc)
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs={n:pool.submit(safe_run,n,f) for n,f in [('bitget',bitget),('gate',gate_market.scan),('base',bes_base_radar.scan),('news',bes_news.scan)]}
        report={n:f.result() for n,f in jobs.items()}
    report['asof']=start.isoformat()
    b=report['bitget'];g=report['gate'];cand=b.get('candidate_symbols',[])
    if cand:
        utc=datetime.now(timezone.utc);closed=utc.replace(hour=utc.hour//4*4,minute=0,second=0,microsecond=0).astimezone(p.TZ)
        bes.ASOF=closed;bes.END=closed+timedelta(hours=4)
        # Disposable file; no pretend forward session started. Never overwrite a published manifest.
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            bes.M=Path(tmp)/'preview.json'
            report['bes_signals']=safe_run('BES',lambda:pipeline.align_burst_sources(b,bes.generate(datetime.now(p.TZ)+timedelta(minutes=8),cand)))
        ranked=list(dict.fromkeys(b['burst_scan']['candidate_symbols']+cand))[:8]
        report['charts']=safe_run('charts',lambda:charts.analyze_symbols(ranked))
        cut=datetime.fromisoformat(b['burst_scan']['asof'])
        with ThreadPoolExecutor(max_workers=4) as pool:report['pattern_context']=list(pool.map(lambda s:pattern_preview(s,cut),ranked[:5]))
    else:report['bes_signals']={'signals':[]};report['charts']={'charts':[]};report['pattern_context']=[]
    if g.get('candidate_symbols'):
        cut=datetime.fromisoformat(g['asof'])
        with ThreadPoolExecutor(max_workers=3) as pool:report['gate_pattern_context']=list(pool.map(lambda s:gate_pattern(s,cut),g['candidate_symbols'][:4]))
    else:report['gate_pattern_context']=[]
    enrich(report)
    return report

def load_state(path):
    if not path.exists():return {}
    try:return json.loads(path.read_text())
    except (ValueError,OSError):return {}
def turkish_headline(n):
    title=n["title"]
    # Preserve known project names, date and technical meaning in common announcements.
    m=re.fullmatch(r"Gate Announces the Delisting of (.+)",title,re.I)
    if m:return f"Gate, {m.group(1)} varlığını listeden çıkaracağını duyurdu."
    if title=="Consensus Layer upgrade for January 7, 2027: temporarily pausing automatic attester slashings":
        return "Ethereum: 7 Ocak 2027 konsensüs katmanı güncellemesiyle otomatik doğrulayıcı cezaları geçici olarak durdurulacak."
    # Send only a public headline, never any credentials, user data or chat information.
    try:
        if len(title.encode("utf-8"))<=500:
            url="https://api.mymemory.translated.net/get?"+urlencode({"q":title,"langpair":"en|tr"})
            with urlopen(url,timeout=8) as f:j=json.load(f)
            tr=unescape(str(j.get("responseData",{}).get("translatedText",""))).strip()
            if int(j.get("responseStatus",0))==200 and tr and tr.casefold()!=title.casefold() and not re.search(r"mymemory warning|query length|limit exceeded|invalid language",tr,re.I):
                # Reject obvious untranslated English sentences; proper nouns remain intact.
                if not re.search(r"\b(the|announces|delisting|temporarily|will be|for the|launches|upgrade for)\b",tr,re.I):
                    return tr+" (otomatik çeviri)"
    except Exception:
        pass
    symbols=re.findall(r"\(([A-Z0-9]{2,12})\)",title)
    subject=", ".join(dict.fromkeys(symbols))
    if not subject:
        subject=", ".join(dict.fromkeys(re.findall(r"\b[A-Z0-9]{3,12}USDT\b",title)))
    # Never repeat original English title when translation is unavailable.
    label=n["category"]
    if re.search(r"delist",title,re.I):label="Listeden çıkarma duyurusu"
    elif re.search(r"unlock",title,re.I):label="Token kilit açılışı"
    elif re.search(r"mainnet|testnet",title,re.I):label="Ana ağ veya test ağı duyurusu"
    elif re.search(r"upgrade|hard fork",title,re.I):label="Ağ güncellemesi"
    elif re.search(r"governance|proposal",title,re.I):label="Yönetişim / öneri duyurusu"
    return f"{label}"+(f": {subject}" if subject else "")+". Ayrıntılı çeviri şu an alınamadı; kaynak bağlantısı aşağıda."
def local_date(iso):
    try:
        d=datetime.fromisoformat(iso).astimezone(timezone(timedelta(hours=3)))
        return d.strftime("%d.%m.%Y %H:%M")+" (Türkiye saati)"
    except (TypeError,ValueError):return "Yayın saati bilinmiyor"
def direction_tr(x):
    return {"bullish":"Yükseliş","bearish":"Düşüş","mixed":"Kararsız","LONG":"LONG (yükseliş)","SHORT":"SHORT (düşüş)"}.get(x,"Belirsiz")
def new_items(report,state,now):
    out=[]
    def emit(key,msg,ttl):
        try:last=float(state.get(key,0))
        except (TypeError,ValueError):last=0
        if now-last>=ttl:out.append((key,msg))
    for n in report.get('news',{}).get('items',[])[:12]:
        key='news:'+n['id']
        try:previous=float(state.get(key,0))
        except (TypeError,ValueError):previous=0
        if now-previous<7*86400:continue
        if len(out)>=5:break
        source={'Ethereum Foundation':'Ethereum Vakfı','Starknet forum':'Starknet topluluk forumu'}.get(n['source'],n['source'])
        emit(key,f"📰 {n['category']} | {source}\n{turkish_headline(n)}\n{local_date(n['published'])}\n{n['url']}",7*86400)
    for exchange,scan in [('Bitget',report.get('bitget',{}).get('burst_scan',{})),('Gate',report.get('gate',{}))]:
        for x in scan.get('results',[]):
            v=x.get('stage')
            if not v or not 0<=now*1000-v['t']<300000:continue
            if x['status'] not in ('CANDIDATE','LATE_OVERHEATED'):continue
            if x['status']=='LATE_OVERHEATED' and v['status']!='late':continue
            s=x['symbol']
            sig=next((q for q in report.get('bes_signals',{}).get('signals',[]) if q['symbol']==s),None) if exchange=='Bitget' else None
            if v['status']=='early' and exchange=='Bitget' and (not sig or sig['side']!='LONG' or not sig.get('A')):
                v=dict(v,status='conflict')
            message=f"📡 {exchange} vadeli · {s}\n"+describe(v)
            if sig:
                message+=f"\nBES {direction_tr(sig['side'])} · {sig['score']}/100 (olasılık değil)"
                if v['status']=='early':
                    a=sig['A']
                    message+=f"\nSanal A {a['entry']} · stop {a['stop']} · hedefler {a['tp1']} / {a['tp2']}"
            emit(f'burst:{exchange}:{s}',message,4*3600)
    for x in [x for x in report.get('base',{}).get('results',[]) if x['status']=='BASE_WATCH'][:3]:
        v=x.get('stage')
        if v and 0<=now*1000-v['t']<300000:
            emit('base:'+x['symbol'],f"🔍 Bitget spot · {x['symbol']}\n"+describe(v),24*3600)
    plan=report.get('scalp')
    if plan and plan.get('text') and 0<=now*1000-plan['t']<870000 and plan['expires']-now*1000>=930000:
        emit('scalp:SOLUSDT',plan['text'],1800)
        if out and out[-1][0]=='scalp:SOLUSDT':out.insert(0,out.pop())
    return out[:9 if out and out[0][0]=='scalp:SOLUSDT' else 8]

def telegram_send(message):
    token=os.environ.get('TELEGRAM_BOT_TOKEN') or os.environ.get('TELEGRAM_TOKEN')
    chat=os.environ.get('TELEGRAM_CHAT_ID') or os.environ.get('CHAT_ID')
    if not token or not chat:return False,'MISSING_SECRETS'
    # Never log credentials, URL, chat id or server error body.
    try:
        req=Request(f'https://api.telegram.org/bot{token}/sendMessage',data=json.dumps(dict(chat_id=chat,text=message,disable_web_page_preview=True)).encode(),headers={'Content-Type':'application/json'},method='POST')
        with urlopen(req,timeout=15) as r:result=json.load(r)
        return bool(result.get('ok')), 'DELIVERED' if result.get('ok') else 'REJECTED'
    except HTTPError as e:return False,f'HTTP_{e.code}'
    except Exception:return False,'NETWORK_ERROR'
def clean(x):
    if isinstance(x,dict):return {k:clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [clean(v) for v in x]
    if hasattr(x,'item'):return clean(x.item())
    if isinstance(x,float) and not math.isfinite(x):return None
    return x
def main():
    cli=argparse.ArgumentParser();cli.add_argument('--scalp',action='store_true');cli.add_argument('--send',action='store_true');cli.add_argument('--test-telegram',action='store_true');cli.add_argument('--state',default='.bes_state/state.json');cli.add_argument('--out',default='bes_radar_report.json');a=cli.parse_args()
    if a.test_telegram:
        if not a.send:raise SystemExit('test requires --send')
        ok,status=telegram_send('✅ BES Radar bağlantı testi. Gerçek emir gönderilmez.');print('Telegram:',status);return 0 if ok else 2
    report=gather()
    if a.scalp or os.getenv('BES_SCALP','watch')=='watch':
        try:
            import bes_scalp
            plan=bes_scalp.live()
            report['scalp']=dict(plan,text=bes_scalp.notice(plan)) if plan and bes_scalp.fresh(plan) else None
        except Exception as exc:report['scalp']={'error':type(exc).__name__}
    path=Path(a.state);state=load_state(path);now=datetime.now(timezone.utc).timestamp();alerts=new_items(report,state,now)
    report['alerts']=[{'key':k,'text':m} for k,m in alerts]
    report['telegram']={'configured':bool((os.environ.get('TELEGRAM_BOT_TOKEN') or os.environ.get('TELEGRAM_TOKEN')) and (os.environ.get('TELEGRAM_CHAT_ID') or os.environ.get('CHAT_ID'))),'sent':0,'results':[]}
    if a.send:
        for key,m in alerts:
            if key=='scalp:SOLUSDT':
                try:
                    if not bes_scalp.fresh(report['scalp']):continue
                except Exception:continue
            ok,status=telegram_send(m)
            report['telegram']['results'].append(status)
            if ok:state[key]=now;report['telegram']['sent']+=1
            elif status=='MISSING_SECRETS':break
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps({k:v for k,v in state.items() if isinstance(v,(float,int)) and now-v<7*86400}))
    Path(a.out).write_text(json.dumps(clean(report),indent=2,allow_nan=False))
    print(json.dumps(dict(bitget=len(report.get('bitget',{}).get('candidate_symbols',[])),gate=len(report.get('gate',{}).get('candidate_symbols',[])),base=len(report.get('base',{}).get('results',[])),news=len(report.get('news',{}).get('items',[])),alerts=len(alerts),telegram=report['telegram'],
      errors={k:report[k].get('error') for k in ('bitget','gate','base','news') if report[k].get('error')}),indent=2))
    if all(report[k].get('error') for k in ('bitget','gate','news')):return 1
    return 0
if __name__=='__main__':sys.exit(main())
