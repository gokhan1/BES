"""Daily/weekly chart exit context: alert, not automatic liquidation or an order.
Missing/short history is reported and never counted as supportive evidence.
"""
import pandas as pd, numpy as np
from datetime import datetime,timezone,timedelta
import paper4h as p
from bes_chart_analysis import pivots
from bes_pattern_engine import indicators
def weekly(sym,now):
    raw=p.req('candles',symbol=sym,interval='1W',type='MARKET',limit=250,endTime=p.ms(now))
    rows={int(x[0]):list(map(float,x[1:7])) for x in raw if datetime.fromtimestamp(int(x[0])/1000,timezone.utc)+timedelta(days=7)<=now}
    d=pd.DataFrame.from_dict(rows,orient='index',columns=['open','high','low','close','volume','turnover']).sort_index()
    d.index=pd.to_datetime(d.index,unit='ms',utc=True)
    if len(d)<5 or not ((d.low>0)&(d.high>=d[['open','close','low']].max(axis=1))&(d.low<=d[['open','close']].min(axis=1))).all():raise ValueError('weekly history unavailable')
    if not all(d.index.to_series().diff().iloc[1:]==timedelta(days=7)):raise ValueError('weekly gaps')
    return d
def context(d,price,tf):
    x=indicators(d);c=d.close
    ema={str(n):None if len(d)<n else float(c.ewm(span=n,adjust=False,min_periods=n).mean().iloc[-1]) for n in (20,50,200)}
    r=sorted({v for k,v,t in pivots(d.iloc[-60:]) if k=='high' and v>=price}|{v for v in ema.values() if v is not None and v>=price})
    near=r[0] if r else None;atr=x.atr.iloc[-1];rsi=x.rsi.iloc[-1];hist=x['hist']
    reasons=[]
    if near is not None and not pd.isna(atr) and near-price<=.25*atr:reasons.append('near_major_resistance')
    if not pd.isna(rsi) and rsi>=70:reasons.append('overbought_not_exit_alone')
    if len(hist)>=3 and hist.iloc[-3]>hist.iloc[-2]>hist.iloc[-1] and hist.iloc[-3]>0:reasons.append('macd_momentum_fading')
    if len(c)>=2 and ema['20'] is not None and c.iloc[-2]>=c.ewm(span=20,adjust=False).mean().iloc[-2] and c.iloc[-1]<ema['20']:reasons.append('lost_ema20')
    state='PROTECT_PROFIT_WATCH' if len(reasons)>=2 else 'WATCH' if reasons else 'INSUFFICIENT_DATA' if pd.isna(rsi) or pd.isna(hist.iloc[-1]) else 'NO_EXIT_WARNING'
    return dict(timeframe=tf,bars=len(d),ema=ema,rsi=None if pd.isna(rsi) else float(rsi),next_resistance=near,warning=state,reasons=reasons,
       missing=['EMA'+k for k,v in ema.items() if v is None]+(['RSI14'] if pd.isna(rsi) else [])+(['MACD'] if pd.isna(hist.iloc[-1]) else []))
def evaluate(day,week,price):
    return dict(daily=context(day,price,'1D'),weekly=context(week,price,'1W') if week is not None else {'warning':'INSUFFICIENT_DATA'},notes='Long-position profit protection context, not a confirmed sell signal. Existing exchange stop remains active.')
