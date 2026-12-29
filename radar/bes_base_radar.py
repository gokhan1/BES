"""Long base watch candidates; SPOT data only, separate from futures execution.
Rotating shortlist, includes low liquidity as watch but not a trade.
"""
from datetime import datetime,timezone,timedelta
from concurrent.futures import ThreadPoolExecutor
import pandas as pd, numpy as np,json
from urllib.request import urlopen
from urllib.parse import urlencode
import paper4h as p
def req(ep,**kw):
    with urlopen(p.BASE+ep+'?'+urlencode(dict(category='SPOT',**kw)),timeout=20) as f:j=json.load(f)
    if j.get('code')!='00000':raise ValueError('spot API error')
    return j['data']
def signal(d):
    if len(d)<60:raise ValueError('daily history <60')
    c=d.close;latest=float(c.iloc[-1]);recent=d.iloc[-20:];prior=d.iloc[-60:-20]
    near_low=latest/float(d.low.iloc[-90:].min())-1
    r20=float(recent.high.max()/recent.low.min()-1);r40=float(prior.high.max()/prior.low.min()-1)
    drawdown=1-latest/float(d.high.max());e20=c.ewm(span=20,adjust=False).mean().iloc[-1]
    lows_rising=recent.low.iloc[-10:].min()>=recent.low.iloc[:10].min()
    volume_ratio=recent.turnover.iloc[-5:].mean()/prior.turnover.median() if prior.turnover.median()>0 else 0
    score=30*(drawdown>=.40)+25*(r20<=.65 and r20<=r40*.70)+15*(near_low<=.65)+15*lows_rising+15*(volume_ratio>=1.5)
    return dict(score=int(score),status='BASE_WATCH' if score>=65 else 'NO_BASE',drawdown_pct=drawdown*100,range20_pct=r20*100,near_low_pct=near_low*100,
            volume_ratio=float(volume_ratio),ema20=float(e20),support=float(recent.low.min()),resistance=float(recent.high.max()),daily_recovery=bool(latest>e20))
def scan(limit=16):
    now=datetime.now(timezone.utc);rules=req('instruments');ticks=req('tickers')
    allowed={x['symbol'] for x in rules if x.get('quoteCoin')=='USDT' and x.get('status')=='online' and x.get('instrumentType',x.get('symbolType','crypto'))=='crypto'}
    rows=[]
    for x in ticks:
        try:
            s=x['symbol'];turn=float(x['turnover24h']);bid=float(x['bid1Price']);ask=float(x['ask1Price']);ts=int(x['ts'])
            if s not in allowed or s in ('BTCUSDT','ETHUSDT') or turn<50000 or not 0<bid<=ask or (ask-bid)/((ask+bid)/2)>.005 or abs(p.ms(now)-ts)>120000:continue
            rows.append((s,turn))
        except (ValueError,TypeError,KeyError):continue
    rows=sorted(rows)
    # Time-rotated sample; GPS always considered if meets spot liquidity, not forced trade.
    offset=int(now.timestamp()//900)%max(1,len(rows));offset=(offset*limit)%max(1,len(rows))
    chosen=(rows[offset:]+rows[:offset])[:limit]
    if 'GPSUSDT' in dict(rows) and 'GPSUSDT' not in dict(chosen):chosen.append(('GPSUSDT',dict(rows)['GPSUSDT']))
    def one(row):
        s,turn=row
        try:
            raw=req('candles',symbol=s,interval='1D',limit=100,type='MARKET');data={int(x[0]):list(map(float,x[1:7])) for x in raw if int(x[0])+86400000<=p.ms(now)}
            d=pd.DataFrame.from_dict(data,orient='index',columns=['open','high','low','close','volume','turnover']).sort_index()
            if not (d.index.to_series().diff().iloc[1:]==86400000).all():raise ValueError('daily gaps')
            return dict(symbol=s,turnover24h=turn,**signal(d)),None
        except Exception as e:return None,s+': '+type(e).__name__
    with ThreadPoolExecutor(max_workers=4) as pool:rs=list(pool.map(one,chosen))
    return dict(eligible=len(rows),shortlist_count=len(chosen),results=sorted([v for v,e in rs if v],key=lambda x:-x['score']),errors=[e for v,e in rs if e])
