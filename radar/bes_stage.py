"""Timestamped closed-candle assessments. Input rows: open ms, O,H,L,C,quote volume."""
from math import isfinite
from datetime import datetime,timezone,timedelta
from concurrent.futures import ThreadPoolExecutor
from time import time
M=60000

def closed(rows,step,n,t):
    end=t//step*step
    d=sorted(x for x in rows if end-n*step<=x[0]<end)
    if len(d)!=n:raise ValueError("eksik veri")
    for i,(ts,o,h,l,c,v) in enumerate(d):
        if not (ts==end+(i-n)*step and all(map(isfinite,(o,h,l,c,v))) and
                0<l<=min(o,c)<=max(o,c)<=h and v>=0):raise ValueError("geçersiz mum")
    return d

def fold(rows,count,end):
    d=[x for x in rows if x[0]<end]
    d=d[len(d)%count:]
    out=[]
    for i in range(0,len(d),count):
        q=d[i:i+count]
        out.append([q[0][0],q[0][1],max(x[2] for x in q),min(x[3] for x in q),q[-1][4],sum(x[5] for x in q)])
    return out

def assess(raw,t):
    a=closed(raw['m'],5*M,49,t)
    h=closed(raw['h'],60*M,32,t)
    d=closed(raw['d'],1440*M,70,t)
    q=fold(a,3,t//(15*M)*(15*M))
    f=fold(h,4,t//(240*M)*(240*M))
    day=t//(1440*M)
    w=fold(d,7,(day-(day+3)%7)*1440*M)
    hi=lambda rows:max(x[2] for x in rows)
    lo=lambda rows:min(x[3] for x in rows)
    up=lambda rows:rows[-1][4]>rows[-4][4]
    threshold=hi(d[-21:-1])
    support=lo(d[-21:-1])
    resistance=hi(q[-5:-1])
    base=lo(d[-21:-1])<=.60*hi(d[:-1]) and hi(d[-21:-1])/support<=1.65
    turn=base and d[-1][4]>threshold and w[-1][4]>w[-2][4]
    trend=up(f) and up(h)
    vol=sum(x[5] for x in a[-13:-1])/12
    if vol<=0 or a[-1][5]<=0:raise ValueError('hacim eksik')
    ratio=a[-1][5]/vol
    c=a[-1][4]
    liquid=sum(x[5] for x in h[-24:])>=1e6
    late=c>1.04*resistance or c>1.06*a[-4][4] or c>1.12*a[-13][4]
    strong=trend and ratio>=1.8 and c>resistance and q[-1][4]>resistance
    pull=up(f) and c<a[-4][4] and c>=support
    status='thin' if not liquid else 'late' if late else 'early' if strong else 'pull' if pull else 'unconfirmed'
    return dict(t=t//(5*M)*(5*M),threshold=threshold,support=support,resistance=resistance,
                base=base,turn=turn,status=status,ratio=ratio,c=c,trend=trend)

def price(v):
    from decimal import Decimal
    return format(Decimal(str(v)), 'f').replace('.',',')

def describe(v):
    when=datetime.fromtimestamp(v['t']/1000,timezone(timedelta(hours=3))).strftime('%d.%m %H.%M TSİ')
    dip='Uzun dip dönüş aldı' if v['turn'] else 'Uzun dip adayı, dönüş almadı' if v['base'] else 'Uzun dip yapısı yok'
    label={'conflict':'Teyitsiz · BES yönü veya risk filtresi onaylamadı','early':'Güçlü yükseliş · erken giriş adayı · 4 ve 1 saat yukarı, 15 ve 5 dk direnç üstü','late':'Geç kalınmış · fiyat fazla uzaklaştı',
           'pull':'Geri çekilme · 4 saat yukarı, son 15 dk eksi','thin':'Likidite yetersiz · 24 saatlik hacim düşük',
           'unconfirmed':'Teyitsiz · trend, kırılım veya hacim eksik'}[v['status']]
    return (f"{when} · {label}\n{dip}. Günlük kapanış > {price(v['threshold'])} ve haftalık artış gerekir."
            f"\nDestek {price(v['support'])} · 15 dk direnç {price(v['resistance'])} · 5 dk hacim {v['ratio']:.2f}×")

def load(symbol,source,t):
    import paper4h as p, gate_market,bes_base_radar
    def get(key):
        b,g,n={'m':('5m','5m',49),'h':('1H','1h',32),'d':('1Dutc','1d',70)}[key]
        if source=='Gate':
            rows=gate_market.req('futures/usdt/candlesticks',contract=symbol,interval=g,limit=n+2)
            return key,[[int(x['t'])*1000,*map(float,[x['o'],x['h'],x['l'],x['c'],x['sum']])] for x in rows]
        req=bes_base_radar.req if source=='Spot' else p.req
        rows=req('candles',symbol=symbol,interval=b,type='MARKET',limit=n+2)
        return key,[[int(x[0]),*map(float,x[1:5]),float(x[6])] for x in rows]
    with ThreadPoolExecutor(3) as pool:return assess(dict(pool.map(get,'mhd')),t)

def enrich(report):
    t=int(time()*1000)
    jobs=[]
    for name,scan in [('Bitget',report.get('bitget',{}).get('burst_scan',{})),('Gate',report.get('gate',{})),('Spot',report.get('base',{}))]:
        jobs.extend((name,x) for x in [v for v in scan.get('results',[]) if v.get('status') in ('CANDIDATE','BASE_WATCH')][:3]+[v for v in scan.get('results',[]) if v.get('status')=='LATE_OVERHEATED'][:1])
    def one(job):
        name,x=job
        try:x['stage']=load(x['symbol'],name,t)
        except Exception as e:x['stage_error']=type(e).__name__
    with ThreadPoolExecutor(2) as pool:list(pool.map(one,jobs))
