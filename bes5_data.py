"""Public historical USDT futures; no credentials or exchange orders."""
import json,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np,pandas as pd
from bes4_data import request,CATEGORY,funding
Q=900000
DAY=86400000
# Frozen research watch list: frequency of TA archive signals dated before 2026-12-01.
# The archive is not required by this program and is not published.
WATCH=tuple(x+'USDT' for x in 'BASED EDGE AIGENSYN AZTEC ROBO GENIUS BILL RE ZKP SKR ESP TRIA INX OPN CFG PHAROS ARX PRL GRVT BATON ZEC MAGMA APR RAVE GWEI NIGHT SPACE BIRB ELSA OPG SLX CHIP STAR DOS PONS GANG JCT ARB BEAT FOGO WLFI MANTRA BREV FIGHT BSB PIEVERSE SPORTFUN AERO CAP MARSCOIN CT BAT NEAR Q AGT ZCAT KIMCHI DNA AKE AXIS'.split())
def candles(sym,kind,start,end):
    rows={};cursor=end
    while cursor>start:
        n=min(1000,(cursor-start)//Q+1)
        try:data=request('candles',category=CATEGORY,symbol=sym,interval='15m',type=kind,endTime=cursor-1,limit=n)
        except Exception:data=[]
        if not data:
            data=request('history-candles',category=CATEGORY,symbol=sym,interval='15m',type=kind,endTime=cursor,limit=100)
        if not data:raise RuntimeError('no candles')
        lo=min(int(x[0]) for x in data)
        if lo>=cursor:raise RuntimeError('no pagination progress')
        for x in data:
            ts=int(x[0])
            if start<=ts<end and ts+Q<=end:rows[ts]=[float(y) for y in x[1:7]]
        cursor=lo
        time.sleep(.12)
    d=pd.DataFrame.from_dict(rows,orient='index',columns=['open','high','low','close','volume','turnover']).sort_index()
    d.index=pd.to_datetime(d.index,unit='ms',utc=True)
    expected=pd.date_range(pd.to_datetime(start,unit='ms',utc=True),periods=(end-start)//Q,freq='15min')
    if not d.index.equals(expected): raise RuntimeError(f'candle coverage {len(d)}/{len(expected)}')
    if not ((d.low>0)&(d.high>=d[['low','open','close']].max(axis=1))&(d.low<=d[['low','open','close']].min(axis=1))).all():raise RuntimeError('invalid OHLC')
    return d
def config(cache,start,end,count=32):
    p=Path(cache);p.mkdir(parents=True,exist_ok=True)
    f=p/'instruments.json'
    if not f.exists():
        allrules=request('instruments',category=CATEGORY)
        f.write_text(json.dumps({x['symbol']:x for x in allrules}))
    rules=json.loads(f.read_text())
    def eligible(s):
        x=rules.get(s)
        return x and x.get('status')=='online' and x.get('type')=='perpetual' and x.get('symbolType')=='crypto' and int(x.get('launchTime') or 0)<=start
    universe=[s for s in WATCH if eligible(s)][:count]
    return rules,universe
def read_candle(p,sym,kind,start,end):
    f=p/f'{sym}_{kind}.csv'
    if f.exists():return pd.read_csv(f,index_col=0,parse_dates=True)
    d=candles(sym,kind,start,end);d.to_csv(f);return d
def collect(cache,days,end,count=32):
    p=Path(cache);start=end-days*DAY;warm=start-3*DAY
    rules,universe=config(cache,warm,end,count)
    def item(s):
        try:
            market=read_candle(p,s,'MARKET',warm,end)
            if s=='BTCUSDT':return s,market,None,None,None,None
            mark=read_candle(p,s,'MARK',warm,end)
            f=p/f'{s}_fund.csv'
            if f.exists():fund=pd.read_csv(f,index_col=0,parse_dates=True).iloc[:,0]
            else:
                fund=funding(s,start,end);fund.to_csv(f)
            t=p/f'{s}_tier.json'
            if t.exists():tier=json.loads(t.read_text())
            else:
                tier=next(x for x in request('position-tier',category=CATEGORY,symbol=s) if str(x['tier'])=='1');t.write_text(json.dumps(tier))
            return s,market,mark,fund,tier,None
        except Exception as exc:return s,None,None,None,None,str(exc)
    with ThreadPoolExecutor(max_workers=8) as pool:
        items=list(pool.map(item,['BTCUSDT']+universe))
    valid={s:(market,mark,fund,tier) for s,market,mark,fund,tier,err in items if err is None}
    errors={s:err for s,_,_,_,_,err in items if err is not None}
    if 'BTCUSDT' not in valid:raise RuntimeError('benchmark unavailable')
    if len(valid)<11:raise RuntimeError(f'insufficient coins: {errors}')
    return rules,valid,errors,universe
if __name__=='__main__':
    import argparse
    a=argparse.ArgumentParser();a.add_argument('--days',type=int,default=26);a.add_argument('--end',default='2026-12-27');a.add_argument('--count',type=int,default=32);a.add_argument('--cache',default='cache');z=a.parse_args()
    end=int(pd.Timestamp(z.end,tz='UTC').timestamp()*1000);p=f'{z.cache}_{end}_{z.days}'
    rules,valid,errors,universe=collect(p,z.days,end,z.count)
    print('valid',list(valid),'errors',errors,'selected',universe)
