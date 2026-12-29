"""Public Gate Futures adapter; crypto spot-listed USDT contracts only."""
from urllib.request import urlopen
from urllib.parse import urlencode
from datetime import datetime,timezone,timedelta
from concurrent.futures import ThreadPoolExecutor
import json,math,pandas as pd
import bes_burst_radar as b
import bes_burst_radar_v2 as v2
BASE='https://api.gateio.ws/api/v4/'
def req(path,**kw):
    with urlopen(BASE+path+'?'+urlencode(kw),timeout=20) as f:return json.load(f)
def bars(symbol,cut,n=400,interval='5m'):
    raw=req('futures/usdt/candlesticks',contract=symbol,interval=interval,limit=n+1)
    d=pd.DataFrame(raw).rename(columns={'t':'ts','o':'open','h':'high','l':'low','c':'close','v':'volume','sum':'turnover'})
    d.index=pd.to_datetime(d.ts,unit='s',utc=True);d=d.sort_index()
    step=pd.Timedelta(interval if interval!='5m' else '5min')
    if interval=='1h':step=pd.Timedelta(hours=1)
    if interval=='4h':step=pd.Timedelta(hours=4)
    d=d[(d.index>=cut-n*step)&(d.index+step<=cut)].copy()
    for c in ['open','high','low','close','volume','turnover']:d[c]=pd.to_numeric(d[c])
    if not d.index.equals(pd.date_range(cut-n*step,cut,freq=step,inclusive='left')):raise ValueError('incomplete Gate chart')
    if not ((d.low>0)&(d.high>=d[['open','close','low']].max(axis=1))&(d.low<=d[['open','close']].min(axis=1))&(d.turnover>=0)).all():raise ValueError('invalid Gate OHLC')
    return d[['open','high','low','close','volume','turnover']]
def scan(limit=48):
    contracts=req('futures/usdt/contracts');ticks=req('futures/usdt/tickers');spot=req('spot/currency_pairs')
    spot_names={x['id'] for x in spot if x.get('quote')=='USDT' and x.get('trade_status')=='tradable'}
    rules={x['name']:x for x in contracts};now=datetime.now(timezone.utc);ms=int(now.timestamp()*1000);cut=datetime.fromtimestamp(int(now.timestamp()//300)*300,timezone.utc)
    rows=[]
    for t in ticks:
        s=t.get('contract');r=rules.get(s,{})
        if s not in spot_names or s in ('BTC_USDT','ETH_USDT') or r.get('in_delisting'):continue
        try:
            turn=float(t['volume_24h_quote']);ask=float(t['lowest_ask']);bid=float(t['highest_bid']);px=float(t['last']);lo=float(t['low_24h']);hi=float(t['high_24h']);ch=float(t['change_percentage'])
            lev=float(r['leverage_max']);stamp=int(t['cur_time']);stamp=stamp*1000 if stamp<10**11 else stamp
            if not all(math.isfinite(x) for x in (turn,ask,bid,px,lo,hi,ch,lev)) or not (0<bid<=ask and 0<lo<=px<=hi and turn>=1e6 and lev>=5 and abs(ms-stamp)<120000):continue
            spread=(ask-bid)/((ask+bid)/2)*100
            if spread>.2:continue
            rows.append(dict(symbol=s,turnover24h=turn,change24h_pct=ch,range24h_pct=(hi/lo-1)*100,spread_pct=spread,max_leverage=lev,
              launch_time=int(r.get('create_time',0))*1000,funding_rate=float(t.get('funding_rate') or 0),ticker_ts=stamp))
        except (TypeError,ValueError,KeyError,ZeroDivisionError):continue
    chosen=b.shortlist(rows,ms,limit);btc=bars('BTC_USDT',cut)
    def one(x):
        try:
            d=bars(x['symbol'],cut);old=b.core(d,btc);latest=v2.current(d,btc,x)
            late=old['overheated'] or x['change24h_pct']>35 or x['funding_rate']>.0015
            status='LATE_OVERHEATED' if late else 'CANDIDATE' if old['core_trigger'] else 'WATCH' if old['near_breakout_watch'] else 'NO_TRIGGER'
            return dict(**x,**old,status=status,v2_status=latest['status'],exchange='Gate'),None
        except Exception as e:return None,f"{x['symbol']}: {type(e).__name__}: {e}"
    with ThreadPoolExecutor(max_workers=6) as pool:rr=list(pool.map(one,chosen))
    res=sorted([v for v,e in rr if v],key=lambda x:-x['score'])
    return dict(asof=cut.isoformat(),instrument_count=len(contracts),eligible=len(rows),shortlist_count=len(chosen),results=res,errors=[e for v,e in rr if e],candidate_symbols=[v['symbol'] for v in res if v['status']=='CANDIDATE'])
