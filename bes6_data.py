"""Public Bitget historical data only. No account, secrets or order endpoints."""
import argparse,json,threading,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
from bes4_data import request,CATEGORY,funding
from bes5_data import Q,DAY,WATCH

# Fixed research panel, selected before running returns. Current-listed assets only.
# The three higher exchange leverage caps are included for coverage, not performance.
SYMBOLS=tuple(s+'USDT' for s in 'BASED EDGE AZTEC ROBO GENIUS BILL RE ZKP SKR ESP TRIA INX OPN ZEC APR CHIP'.split())
FIELDS=['open','high','low','close','volume','turnover']
_LOCK=threading.Lock()
_last=0.

def paced(endpoint,**kw):
    global _last
    with _LOCK:
        wait=max(0,.10-(time.monotonic()-_last))
        if wait:time.sleep(wait)
        _last=time.monotonic()
    return request(endpoint,**kw)

def verify(d,start,end):
    expected=pd.date_range(pd.to_datetime(start,unit='ms',utc=True),periods=(end-start)//Q,freq='15min')
    if not d.index.equals(expected):raise ValueError(f'coverage {len(d)}/{len(expected)}')
    if not ((d.low>0)&(d.high>=d[['low','open','close']].max(axis=1))&(d.low<=d[['open','close']].min(axis=1))&(d.volume>=0)&(d.turnover>=0)).all():raise ValueError('invalid candle')
    return d

def historical(sym,kind,start,end):
    rows={};cur=end
    while cur>start:
        # Existing historical endpoint works beyond current-candle window.
        # Current endpoint can provide 1000 per request for the recent portion.
        recent=cur>=int(pd.Timestamp.now(tz='UTC').timestamp()*1000)-30*DAY
        a=0
        if recent:
            try:a=paced('candles',category=CATEGORY,symbol=sym,interval='15m',type=kind,endTime=cur-1,limit=1000)
            except Exception:a=0
        if not a:a=paced('history-candles',category=CATEGORY,symbol=sym,interval='15m',type=kind,endTime=cur,limit=100)
        if not a:raise ValueError(f'{sym} {kind}: empty {cur}')
        nxt=min(int(x[0]) for x in a)
        if nxt>=cur:raise ValueError('pagination stalled')
        for x in a:
            ts=int(x[0])
            if start<=ts<end:rows[ts]=list(map(float,x[1:7]))
        cur=nxt
    d=pd.DataFrame.from_dict(rows,orient='index',columns=FIELDS).sort_index()
    d.index=pd.to_datetime(d.index,unit='ms',utc=True)
    return verify(d,start,end)

def read_or_fetch(path,sym,kind,start,end,seed=None):
    f=path/f'{sym}_{kind}.csv'
    if f.exists():return verify(pd.read_csv(f,index_col=0,parse_dates=True),start,end)
    d=None
    if seed:
        sf=Path(seed)/f.name
        if sf.exists():
            old=pd.read_csv(sf,index_col=0,parse_dates=True)
            old=old.loc[(old.index>=pd.to_datetime(start,unit='ms',utc=True))&(old.index<pd.to_datetime(end,unit='ms',utc=True))]
            if len(old):
                left=int(old.index[0].timestamp()*1000);right=int(old.index[-1].timestamp()*1000)+Q
                pieces=[]
                if left>start:pieces.append(historical(sym,kind,start,left))
                pieces.append(verify(old,left,right))
                if right<end:pieces.append(historical(sym,kind,right,end))
                d=pd.concat(pieces)
    if d is None:d=historical(sym,kind,start,end)
    verify(d,start,end);d.to_csv(f);return d

def collect(cache,days,end,seed=None,symbols=SYMBOLS,allow_partial=False):
    p=Path(cache);p.mkdir(parents=True,exist_ok=True);start=end-days*DAY;warm=start-7*DAY
    rf=p/'instruments.json'
    if not rf.exists():
        if seed and (Path(seed)/rf.name).exists():rf.write_text((Path(seed)/rf.name).read_text())
        else:rf.write_text(json.dumps({x['symbol']:x for x in paced('instruments',category=CATEGORY)}))
    rules=json.loads(rf.read_text())
    def get(s):
        try:
            if s!='BTCUSDT':
                r=rules[s]
                if r['status']!='online' or r['type']!='perpetual' or int(r.get('launchTime') or 0)>warm:raise ValueError('not eligible')
            m=read_or_fetch(p,s,'MARKET',warm,end,seed)
            if s=='BTCUSDT':return s,(m,None,None,None),None
            k=read_or_fetch(p,s,'MARK',warm,end,seed)
            f=p/f'{s}_fund.csv'
            if not f.exists():funding(s,start,end).to_csv(f)
            fund=pd.read_csv(f,index_col=0,parse_dates=True).iloc[:,0]
            st=pd.to_datetime(start,unit='ms',utc=True);en=pd.to_datetime(end,unit='ms',utc=True)
            if fund.empty or fund.index[0]>st or en-fund.index[-1]>pd.Timedelta(hours=8) or fund.index.to_series().diff().dropna().gt(pd.Timedelta(hours=8)).any():raise ValueError('funding coverage')
            t=p/f'{s}_tier.json'
            if not t.exists():
                if seed and (Path(seed)/t.name).exists():t.write_text((Path(seed)/t.name).read_text())
                else:t.write_text(json.dumps(next(x for x in paced('position-tier',category=CATEGORY,symbol=s) if str(x['tier'])=='1')))
            tier=json.loads(t.read_text())
            print(s,'verified',len(m),'candles',len(fund),'funding',flush=True)
            return s,(m,k,fund,tier),None
        except Exception as e:
            print(s,'ERROR',repr(e),flush=True);return s,None,str(e)
    with ThreadPoolExecutor(max_workers=8) as ex:res=list(ex.map(get,('BTCUSDT',*symbols)))
    valid={s:v for s,v,e in res if e is None};errors={s:e for s,v,e in res if e}
    if 'BTCUSDT' not in valid or len(valid)<2 or (errors and not allow_partial):raise ValueError(f'data incomplete: {errors}')
    return rules,valid,errors

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--days',type=int,default=60);a.add_argument('--end',default='2026-12-27');a.add_argument('--cache',default='cache60');a.add_argument('--seed');a.add_argument('--allow-partial',action='store_true');z=a.parse_args()
    _,v,e=collect(z.cache,z.days,int(pd.Timestamp(z.end,tz='UTC').timestamp()*1000),z.seed,allow_partial=z.allow_partial)
    print('verified',len(v)-1,'altcoins; errors',e,flush=True)
