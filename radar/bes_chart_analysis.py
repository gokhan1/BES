"""Closed-candle, multi-timeframe chart context for early momentum radar.
Confirmed pivots (two closed bars on each side), EMA/RSI/MACD, support/resistance.
No market orders, no claim that levels predict an actual return.
"""
import argparse,json,math
from datetime import datetime,timezone,timedelta
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
import paper4h as p
def fetch(sym,interval,now):
    step={'1H':timedelta(hours=1),'4H':timedelta(hours=4),'1D':timedelta(days=1)}[interval]
    raw=p.req('candles',symbol=sym,interval=interval,type='MARKET',endTime=p.ms(now),limit=250)
    rows={int(x[0]):list(map(float,x[1:7])) for x in raw if datetime.fromtimestamp(int(x[0])/1000,timezone.utc)+step<=now}
    d=pd.DataFrame.from_dict(rows,orient='index',columns=['open','high','low','close','volume','turnover']).sort_index()
    d.index=pd.to_datetime(d.index,unit='ms',utc=True)
    if len(d)<50 or not ((d.low>0)&(d.high>=d[['open','close','low']].max(axis=1))&(d.low<=d[['open','close']].min(axis=1))).all():raise ValueError('insufficient or invalid data '+interval)
    if d.index[-1]+step>now or now-(d.index[-1]+step)>step:raise ValueError('stale '+interval)
    if not all(d.index.to_series().diff().iloc[1:]==step):raise ValueError('missing chart candles '+interval)
    return d
def pivots(d,n=2):
    result=[]
    for i in range(n,len(d)-n):
        w=d.iloc[i-n:i+n+1]
        if d.high.iloc[i]==w.high.max() and (w.high==w.high.max()).sum()==1:result.append(('high',float(d.high.iloc[i]),d.index[i].isoformat()))
        if d.low.iloc[i]==w.low.min() and (w.low==w.low.min()).sum()==1:result.append(('low',float(d.low.iloc[i]),d.index[i].isoformat()))
    return result
def chart(ds,price):
    summary={};levels=[]
    for tf,n in [('1H',72),('4H',90),('1D',60)]:
        d=ds[tf];f=p.calc(d);c=d.close;ema200=c.ewm(span=200,adjust=False,min_periods=200).mean().iloc[-1]
        summary[tf]=dict(close=f['close'],ema20=f['ema20'],ema50=f['ema50'],ema200=float(ema200) if math.isfinite(ema200) else None,
            rsi=f['rsi'],macd_hist=f['macd_hist'],adx=f['adx'],atr=f['atr'],last_closed=d.index[-1].isoformat(),history_bars=len(d),
            trend='bullish' if f['ema20']>f['ema50'] and f['close']>f['ema20'] else 'bearish' if f['ema20']<f['ema50'] and f['close']<f['ema20'] else 'mixed')
        for kind,x,t in pivots(d.iloc[-n:]):levels.append(dict(kind=kind,value=x,tf=tf,time=t))
    # Nearest distinct levels; combine nearby pivots within 0.15 of 4h ATR.
    tolerance=summary['4H']['atr']*.15
    groups=[]
    for level in sorted(levels,key=lambda x:x['value']):
        if groups and level['value']-groups[-1][0]['value']<=tolerance:groups[-1].append(level)
        else:groups.append([level])
    zones=[dict(low=min(x['value'] for x in g),high=max(x['value'] for x in g),
        sources=sorted(set(x['tf'] for x in g)),touches=len(g),kinds=sorted(set(x['kind'] for x in g))) for g in groups]
    above=[z for z in zones if z['low']>price][:3];below=[z for z in zones if z['high']<price][-3:][::-1];within=[z for z in zones if z['low']<=price<=z['high']]
    return dict(price=price,frames=summary,resistance=above,support=below,at_zone=within,
        regime='trend_continuation' if summary['4H']['trend']==summary['1D']['trend']=='bullish' else 'countertrend_or_transition',
        notes='Zones from completed confirmed swing pivots; resistance/support may flip. Not entry orders or certainty.')
def analyze_symbols(symbols):
    now=datetime.now(timezone.utc)
    ticks={x['symbol']:x for x in p.req('tickers')}
    def get(s):
        try:
            tick=ticks[s];px=float(tick['lastPrice'])
            ds={tf:fetch(s,tf,now) for tf in ('1H','4H','1D')}
            from bes_exit_context import weekly,evaluate
            try: week=weekly(s,now);week_error=None
            except Exception as e:week=None;week_error=str(e)
            result=dict(symbol=s,**chart(ds,px),exit_context=evaluate(ds['1D'],week,px))
            if week_error:result['exit_context']['weekly']['reason']=week_error
            return result,None
        except Exception as e:return None,s+': '+str(e)
    with ThreadPoolExecutor(max_workers=4) as pool:res=list(pool.map(get,symbols))
    return dict(asof=now.isoformat(),charts=[x for x,e in res if x],errors=[e for x,e in res if e])
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--symbols',nargs='+',required=True);a.add_argument('--out',required=True);z=a.parse_args()
    result=analyze_symbols(z.symbols);Path(z.out).write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
