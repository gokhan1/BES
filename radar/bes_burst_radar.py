"""BES Early Momentum / Burst Radar. Public data; watch candidates only.
Does not create orders or change BES confidence/SL/TP/leverage.
A core price/volume trigger is independently reproducible using closed 5m bars.
"""
import argparse,json,math
from datetime import datetime,timezone,timedelta
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
import paper4h as p

def bars5(sym,end,n=96):
    start=end-timedelta(minutes=5*n)
    raw=p.req('candles',symbol=sym,interval='5m',type='MARKET',endTime=p.ms(end)-1,limit=n+1)
    rows={int(x[0]):list(map(float,x[1:7])) for x in raw if p.ms(start)<=int(x[0])<p.ms(end)}
    d=pd.DataFrame.from_dict(rows,orient='index',columns=['open','high','low','close','volume','turnover']).sort_index()
    d.index=pd.to_datetime(d.index,unit='ms',utc=True)
    exp=pd.date_range(start.astimezone(timezone.utc),end.astimezone(timezone.utc),freq='5min',inclusive='left')
    if not d.index.equals(exp):raise ValueError(f'{sym}: coverage {len(d)}/{n}')
    if not ((d.low>0)&(d.high>=d[['open','close','low']].max(axis=1))&(d.low<=d[['open','close']].min(axis=1))&(d.turnover>=0)).all():raise ValueError('invalid OHLC')
    return d

def core(d,btc):
    if len(d)<49 or len(btc)<13:raise ValueError('history too short')
    c=float(d.close.iloc[-1]);r15=c/float(d.close.iloc[-4])-1;r60=c/float(d.close.iloc[-13])-1
    b60=float(btc.close.iloc[-1]/btc.close.iloc[-13]-1);relative=r60-b60
    recent=d.iloc[-3:];prior=d.iloc[-15:-3];older=d.iloc[-49:-15]
    base=float(d.turnover.iloc[-39:-3].median());vr=float(recent.turnover.mean()/base) if base>0 else 0.
    resistance=float(prior.high.max());distance=c/resistance-1
    prior_range=float(prior.high.max()/prior.low.min()-1);older_range=float(older.high.max()/older.low.min()-1)
    compression=prior_range<=.06 and prior_range<older_range*.8
    candle_location=(c-float(recent.low.min()))/max(float(recent.high.max()-recent.low.min()),1e-15)
    # Explicit provisional thresholds, before historical example is checked.
    score=30*min(vr/3,1)+25*(distance>0)+20*min(max(relative,0)/.04,1)+15*compression+10*(candle_location>=.65)
    overheated=r15>.06 or r60>.12 or distance>.04
    trigger=vr>=1.8 and distance>0 and .005<=r15<=.06 and .008<=r60<=.12 and relative>=.005 and candle_location>=.65 and not overheated and score>=65
    watch=vr>=1.4 and -.015<=distance<=0 and r15>0 and relative>0 and not overheated
    return dict(close=c,change_15m_pct=r15*100,change_1h_pct=r60*100,btc_relative_1h_pct=relative*100,volume_multiplier=vr,breakout_distance_pct=distance*100,
        compressed=bool(compression),score=round(score,2),core_trigger=bool(trigger),near_breakout_watch=bool(watch),overheated=bool(overheated))

def prefilter(rule,t,now):
    if rule.get('category')!='USDT-FUTURES' or rule.get('type')!='perpetual' or rule.get('status')!='online':return None,'not_online_perpetual'
    if rule.get('instrumentType',rule.get('symbolType'))!='crypto' or rule.get('isRwa','NO').upper()=='YES':return None,'not_crypto'
    if rule.get('baseCoin') in ('BTC','ETH'): return None,'reference'
    try:
        px=float(t['lastPrice']);ask=float(t['ask1Price']);bid=float(t['bid1Price']);turn=float(t['turnover24h']);ch=float(t['price24hPcnt'])
        hi=float(t['highPrice24h']);lo=float(t['lowPrice24h']);ts=int(t['ts']);lev=float(rule['maxLeverage'])
        if not all(math.isfinite(x) for x in (px,ask,bid,turn,ch,hi,lo,lev)) or not(0<lo<=px<=hi and 0<bid<=ask and turn>0):return None,'bad_data'
        if now-ts>120000 or ts-now>10000:return None,'stale'
        spread=(ask-bid)/((ask+bid)/2)
        if turn<1e6:return None,'turnover_under_1m'
        if spread>.002:return None,'spread_over_0.2pct'
        if lev<5:return None,'leverage_unavailable'
        return dict(symbol=rule['symbol'],turnover24h=turn,change24h_pct=ch*100,range24h_pct=(hi/lo-1)*100,spread_pct=spread*100,
            max_leverage=lev,launch_time=int(rule.get('launchTime') or 0),funding_rate=float(t.get('fundingRate') or 0),ticker_ts=ts),None
    except (ValueError,KeyError,TypeError,ZeroDivisionError):return None,'missing_data'

def shortlist(rows,now,limit=48):
    # Reserve space for strong movers, quieter high-volume bases and new listings.
    active=sorted(rows,key=lambda x:(-x['range24h_pct'],-x['turnover24h'],x['symbol']))
    base=sorted([x for x in rows if abs(x['change24h_pct'])<=8],key=lambda x:(-x['turnover24h'],x['symbol']))
    new=sorted([x for x in rows if 0<x['launch_time'] and now-x['launch_time']<=45*86400000],key=lambda x:(-x['launch_time'],x['symbol']))
    picked=[];seen=set()
    for pool,quota in [(active,limit//2),(base,limit*3//8),(new,limit//8),(active,limit)]:
        count=0
        for x in pool:
            if count>=quota or len(picked)>=limit:break
            if x['symbol'] not in seen:picked.append(x);seen.add(x['symbol']);count+=1
    return picked

def scan(limit=48):
    rules=p.req('instruments');ticks=p.req('tickers');now=p.ms(datetime.now(timezone.utc));tm={x['symbol']:x for x in ticks}
    cut=datetime.fromtimestamp((now//300000)*300,timezone.utc)
    rows=[];rejected=Counter()
    for r in rules:
        x,e=prefilter(r,tm.get(r['symbol'],{}),now)
        if e:rejected[e]+=1
        else:rows.append(x)
    picked=shortlist(rows,now,limit);btc=bars5('BTCUSDT',cut)
    def get(x):
        try:
            d=bars5(x['symbol'],cut);v=core(d,btc)
            late=v['overheated'] or x['change24h_pct']>35 or x['funding_rate']>.0015
            status='LATE_OVERHEATED' if late else 'CANDIDATE' if v['core_trigger'] else 'WATCH' if v['near_breakout_watch'] else 'NO_TRIGGER'
            return dict(**x,**v,status=status),None
        except Exception as e:return None,f"{x['symbol']}: {e}"
    with ThreadPoolExecutor(max_workers=6) as pool: res=list(pool.map(get,picked))
    results=[v for v,e in res if v];errs=[e for v,e in res if e]
    results.sort(key=lambda x:(-x['score'],x['symbol']))
    candidates=[v['symbol'] for v in results if v['status']=='CANDIDATE']
    return dict(asof=cut.isoformat(),snapshot=datetime.fromtimestamp(now/1000,timezone.utc).isoformat(),instrument_count=len(rules),eligible=len(rows),shortlist_count=len(picked),
        results=results,errors=errs,rejected=dict(rejected),candidate_symbols=candidates,
        notes='Stage 1 public candidates only. Scan is a bounded 48-symbol shortlist, not full candle scan. High 24h gains/funding or recent 5m/15m/1h overheat are not entries. BES independent 100-point/risk/SL/TP and shared capital still gate trades.')
def merge(normal,burst,limit=30):
    # Radar ranking stays stable, unique candidates; burst score never changes BES confidence.
    return list(dict.fromkeys([*normal['candidate_symbols'],*burst['candidate_symbols']]))[:limit]
if __name__=='__main__':
    q=argparse.ArgumentParser();q.add_argument('--limit',type=int,default=48);q.add_argument('--out',required=True);z=q.parse_args()
    if not 8<=z.limit<=80:raise ValueError('limit 8..80')
    x=scan(z.limit);Path(z.out).write_text(json.dumps(x,indent=2));print(json.dumps(x,indent=2))
