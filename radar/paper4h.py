"""Pre-declared 4h chart-based paper experiment. Public market data only.
No order endpoints, credentials, or funds. Fixed signal start and evaluation window.
"""
import argparse,json,math
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
TZ=timezone(timedelta(hours=3))
START=datetime(2026,12,28,19,0,tzinfo=TZ)
FINISH=START+timedelta(hours=4)
SYMBOLS=('SOLUSDT','INJUSDT','ZECUSDT','XRPUSDT','TAOUSDT','LTCUSDT','PENDLEUSDT')
ROOT=Path(__file__).resolve().parent
MANIFEST=ROOT/'signals_1900.json'
BASE='https://api.bitget.com/api/v3/market/'
MARGIN=5.
LEV=5
def ms(t):return int(t.timestamp()*1000)
def req(ep,**kw):
    with urlopen(BASE+ep+'?'+urlencode(dict(category='USDT-FUTURES',**kw)),timeout=20) as f:d=json.load(f)
    if d['code']!='00000':raise RuntimeError(d.get('msg'))
    return d['data']
def candles(symbol,interval,start,end,limit,kind='MARKET'):
    q=240 if interval=='4H' else 1
    raw=req('candles',symbol=symbol,interval=interval,type=kind,endTime=ms(end)-1,limit=limit)
    rows={int(x[0]):list(map(float,x[1:7])) for x in raw if ms(start)<=int(x[0])<ms(end)}
    d=pd.DataFrame.from_dict(rows,orient='index',columns=['open','high','low','close','volume','turnover']).sort_index()
    d.index=pd.to_datetime(d.index,unit='ms',utc=True)
    expected=pd.date_range(start.astimezone(timezone.utc),end.astimezone(timezone.utc),freq=f'{q}min',inclusive='left')
    if not d.index.equals(expected):raise ValueError(f'{symbol}/{interval}: data coverage {len(d)}/{len(expected)}')
    if not ((d.low>0)&(d.high>=d[['open','close','low']].max(axis=1))&(d.low<=d[['open','close']].min(axis=1))).all():raise ValueError('invalid OHLC')
    return d
def wilder(x,n):return x.ewm(alpha=1/n,adjust=False,min_periods=n).mean()
def calc(d):
    c=d.close;p=c.shift()
    atr=wilder(pd.concat([d.high-d.low,(d.high-p).abs(),(d.low-p).abs()],axis=1).max(axis=1),14)
    up=d.high.diff();dn=-d.low.diff()
    plus=wilder(up.where((up>dn)&(up>0),0),14)/atr
    minus=wilder(dn.where((dn>up)&(dn>0),0),14)/atr
    adx=wilder(100*(plus-minus).abs()/(plus+minus).replace(0,np.nan),14)
    u=wilder(c.diff().clip(lower=0),14);v=wilder(-c.diff().clip(upper=0),14)
    rsi=(100-100/(1+u/v.replace(0,np.nan))).where(v.ne(0),np.where(u.gt(0),100,50))
    e20=c.ewm(span=20,adjust=False,min_periods=20).mean();e50=c.ewm(span=50,adjust=False,min_periods=50).mean()
    macd=c.ewm(span=12,adjust=False,min_periods=12).mean()-c.ewm(span=26,adjust=False,min_periods=26).mean()
    hist=macd-macd.ewm(span=9,adjust=False,min_periods=9).mean()
    mid=c.rolling(20).mean();sd=c.rolling(20).std(ddof=0)
    bbp=(c-mid+2*sd)/(4*sd.replace(0,np.nan))
    return dict(close=float(c.iloc[-1]),atr=float(atr.iloc[-1]),adx=float(adx.iloc[-1]),rsi=float(rsi.iloc[-1]),
      ema20=float(e20.iloc[-1]),ema50=float(e50.iloc[-1]),macd_hist=float(hist.iloc[-1]),bbp=float(bbp.iloc[-1]),
      last_change=float(c.pct_change().iloc[-1]),support2=float(d.low.iloc[-2:].min()),resistance2=float(d.high.iloc[-2:].max()))
def rounded(price,tick):
    # Use tick multiples and decimal precision from the venue.
    return round(round(price/tick)*tick,max(0,-int(math.floor(math.log10(tick))))+2)
def signal(symbol,f,rule):
    c=f['close'];a=f['atr'];tick=float(rule['priceMultiplier'])
    if not (a>0 and all(np.isfinite(list(f.values())))):raise ValueError('invalid indicator')
    score=2*np.sign(f['ema20']-f['ema50'])+np.sign(c-f['ema20'])+np.sign(f['rsi']-50)+np.sign(f['macd_hist'])
    if f['adx']<20 and (f['bbp']<=.38 or f['bbp']>=.62):
        side=1 if f['bbp']<=.38 else -1;mode='range_reversion'
    else:
        side=1 if (score>0 or (score==0 and f['last_change']>=0)) else -1
        mode='trend_pullback' if f['adx']>=25 else 'mixed_pullback'
    # No second confirmation. First touch of the prospective pullback zone = paper entry.
    if side==1:
        lo=rounded(c-.35*a,tick);hi=rounded(c-.08*a,tick);entry=hi
        distance=.8*a;structure=entry-(f['support2']-.1*a)
        if distance<structure<=1.2*a:distance=structure
    else:
        lo=rounded(c+.08*a,tick);hi=rounded(c+.35*a,tick);entry=lo
        distance=.8*a;structure=(f['resistance2']+.1*a)-entry
        if distance<structure<=1.2*a:distance=structure
    stop=rounded(entry-side*distance,tick);risk=side*(entry-stop)
    if risk<=0 or lo<=0 or hi<=lo:raise ValueError('invalid tick-rounded levels')
    tp1=rounded(entry+side*risk,tick);tp2=rounded(entry+side*2*risk,tick)
    return dict(symbol=symbol,side='LONG' if side==1 else 'SHORT',mode=mode,score=float(score),**f,
        zone_low=lo,zone_high=hi,entry=entry,stop=stop,tp1=tp1,tp2=tp2,risk_pct=risk/entry*100,
        fee=float(rule['takerFeeRate']),exchange_max_leverage=int(float(rule['maxLeverage'])),
        margin=MARGIN,leverage=LEV)
def generate(asof,dest):
    if datetime.now(TZ)<asof:raise ValueError('4h candle not yet closed')
    if no:=asof.astimezone(timezone.utc).hour%4:raise ValueError('not a 4h close')
    rules={r['symbol']:r for r in req('instruments')}
    def get(s):
        try:
            r=rules[s]
            if r['status']!='online' or r['type']!='perpetual':raise ValueError('contract unavailable')
            d=candles(s,'4H',asof-timedelta(hours=4*250),asof,250)
            return signal(s,calc(d),r),None
        except Exception as e:return None,f'{s}: {e}'
    with ThreadPoolExecutor(max_workers=7) as p: res=list(p.map(get,SYMBOLS))
    out=dict(strategy='4h_zone_v1_frozen_before_start',asof=asof.isoformat(),end=(asof+timedelta(hours=4)).isoformat(),
        symbols=list(SYMBOLS),signals=[x for x,e in res if x],errors=[e for x,e in res if e],notes='Independent paper trades; exact zone-edge fill, 50% at TP1, remaining TP2 or stop, 5 USDT margin and 5x each, standard taker fee, no orderbook/slippage model.')
    # Do not overwrite a published signal set.
    dest=Path(dest)
    if dest.exists():raise FileExistsError(str(dest))
    tmp=dest.with_suffix('.tmp');tmp.write_text(json.dumps(out,indent=2));tmp.replace(dest)
    return out
def replay(s,d):
    side=1 if s['side']=='LONG' else -1;e=s['entry'];sl=s['stop'];t1=s['tp1'];t2=s['tp2']
    q=0.;entered=False;real=0.;fee=0.;events=[];entrytime=None
    for t,r in d.iterrows():
        o,h,l,c=map(float,(r.open,r.high,r.low,r.close))
        iso=t.tz_convert('Europe/Istanbul').isoformat()
        entry_bar=False
        if not entered:
            if not (l<=s['zone_high'] and h>=s['zone_low']):continue
            entered=True;entrytime=iso;q=1.;fee+=s['fee'];entry_bar=True
            # fixed edge fill for comparability; no claimed exchange execution.
        if not q:break
        stop_hit=(l<=sl if side==1 else h>=sl)
        if stop_hit:
            px=(min(o,sl) if side==1 else max(o,sl))
            real+=q*side*(px/e-1);fee+=s['fee']*q*px/e
            events.append(dict(time=iso,type='STOP',fraction=q,price=px));q=0;break
        if entry_bar:continue  # never claim favorable excursion before unknown intraminute fill ordering
        if q==1 and (h>=t1 if side==1 else l<=t1):
            real+=.5*side*(t1/e-1);fee+=s['fee']*.5*t1/e;q=.5
            events.append(dict(time=iso,type='TP1',fraction=.5,price=t1))
        if q==.5 and (h>=t2 if side==1 else l<=t2):
            real+=q*side*(t2/e-1);fee+=s['fee']*q*t2/e
            events.append(dict(time=iso,type='TP2',fraction=q,price=t2));q=0;break
    last=float(d.close.iloc[-1]);unreal=q*side*(last/e-1) if entered else 0.
    notion=s['margin']*s['leverage']
    return dict(symbol=s['symbol'],side=s['side'],status=('NO_ENTRY' if not entered else ('OPEN' if q else 'CLOSED')),
        entry_time=entrytime,entry=e if entered else None,open_fraction=q,price=last,events=events,
        realized=real*notion,unrealized=unreal*notion,paid_fees=fee*notion,net=(real+unreal-fee)*notion)
def evaluate(manifest,end):
    j=json.loads(Path(manifest).read_text());start=datetime.fromisoformat(j['asof'])
    end=min(end,datetime.fromisoformat(j['end']))
    if datetime.now(TZ)<end:raise ValueError('end not yet reached')
    if end<=start:raise ValueError('no evaluation window')
    def get(s):
        try:return replay(s,candles(s['symbol'],'1m',start,end,int((end-start).total_seconds()/60)+3)),None
        except Exception as exc:return None,f"{s['symbol']}: {exc}"
    with ThreadPoolExecutor(max_workers=7) as p:res=list(p.map(get,j['signals']))
    out=[r for r,e in res if r];errs=[e for r,e in res if e]
    totals={k:sum(x[k] for x in out) for k in ('realized','unrealized','paid_fees','net')}
    return dict(asof=start.isoformat(),end=end.isoformat(),results=out,errors=errs,signal_errors=j['errors'],totals=totals)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['generate','evaluate']);p.add_argument('--manifest',default=str(MANIFEST));p.add_argument('--asof',default=START.isoformat());p.add_argument('--end',default=FINISH.isoformat())
    z=p.parse_args()
    result=generate(datetime.fromisoformat(z.asof),z.manifest) if z.mode=='generate' else evaluate(z.manifest,datetime.fromisoformat(z.end))
    print(json.dumps(result,indent=2))
