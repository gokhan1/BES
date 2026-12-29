"""Research-only pattern and indicator module. 5m input is data transport,
15m/1h pattern signals are generated only when those candles close.
No exchange order APIs, no confidence-to-leverage conversion.
"""
import pandas as pd,numpy as np
import bes_burst_radar_v2 as old
def aggregate(d,tf):
    agg=d.resample(tf,label='right',closed='left').agg({'open':'first','high':'max','low':'min','close':'last','volume':'sum','turnover':'sum'})
    n=int(pd.Timedelta(tf)/pd.Timedelta('5min'))
    return agg[d.close.resample(tf,label='right',closed='left').count()==n]
def indicators(d):
    c=d.close;delta=c.diff()
    up=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    down=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    rsi=(100-100/(1+up/down.replace(0,np.nan))).where(down.ne(0),100)
    m=c.ewm(span=12,adjust=False,min_periods=12).mean()-c.ewm(span=26,adjust=False,min_periods=26).mean()
    hist=m-m.ewm(span=9,adjust=False,min_periods=9).mean()
    e8=c.ewm(span=8,adjust=False,min_periods=8).mean()
    e21=c.ewm(span=21,adjust=False,min_periods=21).mean()
    prev=c.shift(1);atr=pd.concat([d.high-d.low,(d.high-prev).abs(),(d.low-prev).abs()],axis=1).max(axis=1).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    return pd.DataFrame(dict(rsi=rsi,hist=hist,ema8=e8,ema21=e21,atr=atr,trend=(e8>e21)&(c>e21)))
def patterns(d,btc,n):
    c,h,l,v=d.close,d.high,d.low,d.turnover
    x=indicators(d);half=n//2
    ceiling=h.shift(1).rolling(n).max();floor=l.shift(1).rolling(n).min()
    width=ceiling/floor-1;oldwidth=h.shift(n+1).rolling(n).max()/l.shift(n+1).rolling(n).min()-1
    lo1=l.shift(half+1).rolling(half).min();lo2=l.shift(1).rolling(half).min()
    hi1=h.shift(half+1).rolling(half).max();hi2=h.shift(1).rolling(half).max()
    rising=(lo2>=lo1*1.003)&((hi2/hi1-1).abs()<=.025)&(width<=.12)
    base=(width<=.10)&(width<oldwidth*.85)
    # Two similarly priced low groups separated in time, with intermediate bounce.
    double=((lo2/lo1-1).abs()<=.012)&(hi1/lo1>=1.015)&(hi2/lo2>=1.015)&(width<=.12)
    flag=(c.shift(n+1)/c.shift(2*n+1)-1>=.03)&(width<=.07)&(width<oldwidth*.85)&(lo2>=lo1*.985)
    pattern=base|rising|double|flag
    loc=(c-l)/(h-l).replace(0,np.nan)
    vr=v/v.shift(1).rolling(24).median().replace(0,np.nan)
    r=c.pct_change();relative=r-btc.close.reindex(d.index).pct_change()
    breakout=(c>ceiling)&(c/ceiling-1<=.035)&(loc>=.60)&(vr>=1.3)&(relative>=.0015)
    score=25*pattern+20*breakout+15*(vr>=1.8)+15*x.trend+10*x.rsi.between(50,78)+10*(x['hist']>0)+5*(relative>=.005)
    return pd.DataFrame(dict(close=c,ceiling=ceiling,floor=floor,base=base,rising_lows=rising,double_bottom_proxy=double,bull_flag=flag,volume_ratio=vr,relative=relative,breakout=breakout,pattern=pattern,score=score,rsi=x.rsi,macd_hist=x['hist'],atr=x.atr,trend=x.trend))
def analyze(d,btc):
    idx=d.index+pd.Timedelta(minutes=5)
    market=old.features(d,btc);market.index=idx
    f15=patterns(aggregate(d,'15min'),aggregate(btc,'15min'),12)
    f60=patterns(aggregate(d,'1h'),aggregate(btc,'1h'),8)
    trend4=indicators(aggregate(d,'4h')).trend.reindex(idx,method='ffill',fill_value=False).astype(bool)
    trend1=indicators(aggregate(d,'1h')).trend.reindex(idx,method='ffill',fill_value=False).astype(bool)
    out=pd.DataFrame(index=idx)
    out['radar5']=market.v1
    out['pattern15']=(f15.pattern&f15.breakout&(f15.score>=65)).reindex(idx,fill_value=False)&trend1&market.common
    out['pattern60']=(f60.pattern&f60.breakout&(f60.score>=65)).reindex(idx,fill_value=False)&market.common
    # Context used separately, not hard veto for reversal patterns.
    out['pattern15_4h']=out.pattern15&trend4
    out['trend4']=trend4
    out['trend1']=trend1
    out['score15']=f15.score.reindex(idx,method='ffill')
    out['score60']=f60.score.reindex(idx,method='ffill')
    return out,f15,f60

def current(d,btc):
    signals,a,b=analyze(d,btc)
    def last(f):
        r=f.iloc[-1]
        names=[k for k in ('base','rising_lows','double_bottom_proxy','bull_flag') if bool(r[k])]
        return dict(asof=f.index[-1].isoformat(),patterns=names,score=int(r.score),resistance=float(r.ceiling),support=float(r.floor),
          breakout=bool(r.breakout),rsi=None if pd.isna(r.rsi) else float(r.rsi),macd_hist=None if pd.isna(r.macd_hist) else float(r.macd_hist))
    recent=signals.iloc[-12:]
    return dict(asof=signals.index[-1].isoformat(),chart15=last(a),chart60=last(b),trend4h=bool(signals.trend4.iloc[-1]),
      last_hour_pattern15=bool(recent.pattern15.any()),last_hour_pattern60=bool(recent.pattern60.any()),
      current_signal15=bool(signals.pattern15.iloc[-1]),current_signal60=bool(signals.pattern60.iloc[-1]))
if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    cli=argparse.ArgumentParser();cli.add_argument('--symbols',nargs='+',required=True);cli.add_argument('--cache',default='burst2_cache');cli.add_argument('--out',required=True);z=cli.parse_args()
    def read(s):return pd.read_csv(Path(z.cache)/(s+'.csv'),index_col=0,parse_dates=True)
    btc=read('BTCUSDT')
    res={s:current(read(s),btc) for s in z.symbols}
    Path(z.out).write_text(json.dumps(res,indent=2));print(json.dumps(res,indent=2))
