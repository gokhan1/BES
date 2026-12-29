"""Experimental multi-horizon burst discovery; public candles only.
Causal closed 5-minute features, no execution or leverage score.
Version 1 is retained, version 2 is opt-in pending validation.
"""
import json,argparse
from pathlib import Path
from datetime import datetime,timezone,timedelta
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
import paper4h as p
import bes_burst_radar as old

def features(d,btc):
    c,h,l,v=d.close,d.high,d.low,d.turnover
    r15=c.pct_change(3);r60=c.pct_change(12)
    rel=r60-btc.close.reindex(d.index).pct_change(12)
    vr=v.rolling(3).mean()/v.shift(3).rolling(36).median().replace(0,np.nan)
    resistance=h.shift(3).rolling(12).max()
    dist=c/resistance-1
    prior=h.shift(3).rolling(12).max()/l.shift(3).rolling(12).min()-1
    older=h.shift(15).rolling(34).max()/l.shift(15).rolling(34).min()-1
    compressed=(prior<=.06)&(prior<older*.8)
    loc=(c-l.rolling(3).min())/(h.rolling(3).max()-l.rolling(3).min()).clip(lower=1e-15)
    score1=30*(vr/3).clip(0,1)+25*(dist>0)+20*(rel/.04).clip(0,1)+15*compressed+10*(loc>=.65)
    hot=(r15>.06)|(r60>.12)|(dist>.04)
    core=(vr>=1.8)&(dist>0)&r15.between(.005,.06)&r60.between(.008,.12)&(rel>=.005)&(loc>=.65)&(~hot)&(score1>=65)
    # Prior 4h range must be compact relative to the previous 4h, or
    # have constructive close-weighted volume pressure (NOT measured order flow).
    base_range=h.shift(3).rolling(48).max()/l.shift(3).rolling(48).min()-1
    prev_range=h.shift(51).rolling(48).max()/l.shift(51).rolling(48).min()-1
    squeeze=(base_range<=.10)&(base_range<=prev_range*.85)
    pressure=(v*((c-l)/(h-l).replace(0,np.nan)*2-1).fillna(0)).shift(3).rolling(24).sum()/v.shift(3).rolling(24).sum().replace(0,np.nan)
    ma4=c.ewm(span=48,adjust=False,min_periods=48).mean()
    drift=c.pct_change(48)
    trend=(c>ma4)&(drift>-.02)
    # Give separate votes to base, breakout, relative strength, persistence.
    base_pts=15*squeeze+10*(pressure>=.10)
    breakout_pts=20*(dist>0)+15*(vr/3).clip(0,1)+10*(loc>=.65)
    strength_pts=10*(rel/.025).clip(0,1)+10*trend
    above=(c>resistance).rolling(3).sum()
    continuity_pts=10*(above>=2)
    score2=(base_pts+breakout_pts+strength_pts+continuity_pts).round(2)
    common=(v.rolling(288).sum()>=1e6)&(c.pct_change(288)<=.35)
    shape=(squeeze|(pressure>=.10))
    # No extra candle waiting if all conditions already exist; watch otherwise.
    v2=core&shape&trend&(score2>=65)&common
    watch=shape&trend&(vr>=1.4)&dist.between(-.02,0)&(r15>0)&(rel>0)&(~hot)&common
    return pd.DataFrame(dict(close=c,volume_multiplier=vr,relative_1h=rel,r15=r15,r60=r60,
       resistance=resistance,breakout_distance=dist,squeeze=squeeze,pressure=pressure,trend4h=trend,
       score_v1=score1,score_v2=score2,common=common,core_v1=core,v1=core&common,v2=v2,watch=watch,hot=hot))

def current(d,btc,meta):
    f=features(d,btc);r=f.iloc[-1];recent=f.iloc[-13:]
    prior=recent[recent.v2]
    late=bool(r.hot or meta['change24h_pct']>35 or meta['funding_rate']>.0015)
    if late: status='LATE_OVERHEATED'
    elif bool(r.v2):status='CANDIDATE'
    elif len(prior):
        level=float(prior.resistance.iloc[-1]);status='FOLLOW' if r.close>=level*.995 else 'FAILED_BREAKOUT'
    elif bool(r.watch):status='ACCUMULATION_WATCH'
    else:status='NO_TRIGGER'
    clean=lambda x: None if pd.isna(x) else float(x)
    return dict(**meta,status=status,close=clean(r.close),score=clean(r.score_v2),old_score=clean(r.score_v1),
     volume_multiplier=clean(r.volume_multiplier),relative_1h_pct=clean(r.relative_1h*100),change_15m_pct=clean(r.r15*100),
     breakout_distance_pct=clean(r.breakout_distance*100),base_compression=bool(r.squeeze),volume_pressure=clean(r.pressure),
     trend_4h_proxy=bool(r.trend4h),last_signal=None if not len(prior) else (prior.index[-1]+pd.Timedelta(minutes=5)).isoformat())
def scan(limit=48):
    rules=p.req('instruments');ticks=p.req('tickers');now=p.ms(datetime.now(timezone.utc));tm={x['symbol']:x for x in ticks}
    cut=datetime.fromtimestamp((now//300000)*300,timezone.utc)
    rows=[x for r in rules if (x:=old.prefilter(r,tm.get(r['symbol'],{}),now)[0]) is not None]
    picked=old.shortlist(rows,now,limit);btc=old.bars5('BTCUSDT',cut,400)
    def get(x):
        try:return current(old.bars5(x['symbol'],cut,400),btc,x),None
        except Exception as e:return None,f"{x['symbol']}: {e}"
    with ThreadPoolExecutor(max_workers=6) as pool:results=list(pool.map(get,picked))
    good=sorted([x for x,e in results if x],key=lambda x:-(x['score'] or 0))
    return dict(version=2,asof=cut.isoformat(),instrument_count=len(rules),eligible=len(rows),shortlist_count=len(picked),
      results=good,candidate_symbols=[x['symbol'] for x in good if x['status']=='CANDIDATE'],errors=[e for x,e in results if e])
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--out',required=True);z=a.parse_args()
    x=scan();Path(z.out).write_text(json.dumps(x,indent=2));print(json.dumps({**x,'results':[r for r in x['results'] if r['status']!='NO_TRIGGER']},indent=2))
