"""BES Hybrid 6.0: research only. No authenticated endpoints or live orders.
Three independent, predeclared engines: trend pullback, Donchian breakout, range reversal.
All signals use completed candles, and trades enter at the next bar open.
"""
from __future__ import annotations
import argparse,json,math
from pathlib import Path
from dataclasses import dataclass
from collections import Counter,defaultdict
import numpy as np
import pandas as pd
from bes6_data import collect,SYMBOLS,Q,DAY

ENGINES=('trend','breakout','range','hybrid')
@dataclass(frozen=True)
class Mode:
    name:str
    cap:int
    risk:float|None
    stress:float=1.
MODES=(Mode('risk_5x',5,.02),Mode('risk_50cap',50,.02),Mode('risk_50cap_stress',50,.02,2),
       Mode('margin5_5x',5,None),Mode('margin5_50cap',50,None))

def wild(x,n):return x.ewm(alpha=1/n,adjust=False,min_periods=n).mean()
def atr(d,n=14):
    prev=d.close.shift()
    return wild(pd.concat([d.high-d.low,(d.high-prev).abs(),(d.low-prev).abs()],axis=1).max(axis=1),n)
def rsi(x,n=2):
    delta=x.diff();u=wild(delta.clip(lower=0),n);v=wild(-delta.clip(upper=0),n)
    return (100-100/(1+u/v.replace(0,np.nan))).where(v.ne(0),np.where(u.gt(0),100,50))
def adx(d,n=14):
    up=d.high.diff();dn=-d.low.diff()
    pos=wild(up.where((up>dn)&(up>0),0),n);neg=wild(dn.where((dn>up)&(dn>0),0),n)
    a=atr(d,n);di_p=100*pos/a;di_m=100*neg/a
    return wild(100*(di_p-di_m).abs()/(di_p+di_m).replace(0,np.nan),n)
def hour_features(d):
    # Hourly bin [00:00,01:00) labelled 01:00; only a four-candle complete bin is used.
    h=d.resample('1h',label='right',closed='left').agg({'open':'first','high':'max','low':'min','close':'last'})
    n=d.close.resample('1h',label='right',closed='left').count()
    h=h.loc[n.eq(4)]
    hf=pd.DataFrame({'adx':adx(h),'fast':h.close.ewm(span=20,adjust=False,min_periods=20).mean(),
        'slow':h.close.ewm(span=50,adjust=False,min_periods=50).mean()},index=h.index)
    f=hf.reindex(d.index+pd.Timedelta(minutes=15),method='ffill',tolerance=pd.Timedelta(minutes=59))
    f.index=d.index
    return f

def features(d):
    c=d.close; x=hour_features(d)
    x['atr']=atr(d);x['rsi']=rsi(c)
    x['mid']=c.rolling(20).mean();bstd=c.rolling(20).std(ddof=0)
    x['upper']=x.mid+2*bstd;x['lower']=x.mid-2*bstd
    x['bw']=(x.upper-x.lower)/x.mid
    x['squeeze']=x.bw.shift().le(x.bw.shift(2).rolling(96).quantile(.35))
    macd=c.ewm(span=12,adjust=False,min_periods=12).mean()-c.ewm(span=26,adjust=False,min_periods=26).mean()
    x['hist']=macd-macd.ewm(span=9,adjust=False,min_periods=9).mean()
    x['high20']=d.high.shift().rolling(20).max();x['low20']=d.low.shift().rolling(20).min()
    x['low4']=d.low.rolling(4).min();x['high4']=d.high.rolling(4).max()
    x['volratio']=d.turnover/d.turnover.shift().rolling(20).mean().replace(0,np.nan)
    x['liquidity']=d.turnover.rolling(96).sum();x['price']=c;x['open']=d.open
    return x

def engine_signals(f,btc4):
    c=f.price
    base=(f.liquidity>=1e6)&(f.atr/c).between(.0015,.04)&f.adx.notna()
    # Broad BTC move veto is only a safety filter for strongly opposing markets.
    long_ok=base&(btc4>=-.02);short_ok=base&(btc4<=.02)
    trend_l=(f.adx>=25)&(f.fast>f.slow)&(f.rsi.shift()<=10)&(f.rsi>10)
    trend_s=(f.adx>=25)&(f.fast<f.slow)&(f.rsi.shift()>=90)&(f.rsi<90)
    break_l=(c>f.high20)&(f.volratio>=1.5)&(c.shift()<=f.high20.shift())
    break_s=(c<f.low20)&(f.volratio>=1.5)&(c.shift()>=f.low20.shift())
    range_l=(f.adx<20)&(c.shift()<f.lower.shift())&(c>=f.lower)&(c<f.mid)&(f['hist']>f['hist'].shift())
    range_s=(f.adx<20)&(c.shift()>f.upper.shift())&(c<=f.upper)&(c>f.mid)&(f['hist']<f['hist'].shift())
    return {'trend':(trend_l&long_ok,trend_s&short_ok),'breakout':(break_l&long_ok,break_s&short_ok),'range':(range_l&long_ok,range_s&short_ok)}

def create_candidates(valid):
    btc4=valid['BTCUSDT'][0].close.pct_change(16)
    fs={s:features(v[0]) for s,v in valid.items() if s!='BTCUSDT'}
    rank=pd.DataFrame({s:f.liquidity for s,f in fs.items()}).rank(axis=1,pct=True)
    out={e:defaultdict(list) for e in ENGINES}
    for s,f in fs.items():
        for engine,(ls,ss) in engine_signals(f,btc4).items():
            for side,mask in ((1,ls),(-1,ss)):
                for t in f.index[mask.fillna(False)]:
                    row=f.loc[t];a=float(row.atr);c=float(row.price)
                    # A price/ATR stop, not a fixed % of leveraged margin.
                    factor=1.5 if engine!='range' else 1.
                    stop=min(float(row.low4)-.1*a,c-factor*a) if side==1 else max(float(row.high4)+.1*a,c+factor*a)
                    # Separate ranking and risk: score never increases risk budget or leverage.
                    score=float(rank.loc[t,s])+.25*min(float(row.volratio),3)/3
                    if engine=='breakout' and row.squeeze:score+=.1
                    candidate=dict(symbol=s,side=side,engine=engine,score=score,atr=a,signal_close=c,raw_stop=stop,
                                    range_target=float(row.mid) if engine=='range' else None)
                    out[engine][t+pd.Timedelta(minutes=15)].append(candidate)
    for e in ENGINES[:-1]:
        for v in out[e].values():v.sort(key=lambda z:(-z['score'],z['symbol']))
    # Avoid picking the same symbol until signals agree. Different symbols compete at the same timestamp.
    pri={'breakout':0,'trend':1,'range':2}
    for t in set().union(*(set(out[e]) for e in ENGINES[:-1])):
        grouped=defaultdict(list)
        for e in ENGINES[:-1]:
            for c in out[e].get(t,[]):grouped[c['symbol']].append(c)
        for g in grouped.values():
            if len({c['side'] for c in g})==1:
                out['hybrid'][t].append(min(g,key=lambda z:(pri[z['engine']],-z['score'])))
        out['hybrid'][t].sort(key=lambda z:(-z['score'],z['symbol'],pri[z['engine']]))
    return out

def plan(c,opening,equity,rule,tier,mode,margin_cap=5):
    side=c['side'];a=c['atr'];fee=float(rule['takerFeeRate'])*mode.stress;slip=.001*mode.stress
    if abs(opening-c['signal_close'])>.5*a:return None,'gap'
    entry=opening*(1+side*slip);stop=c['raw_stop'];dist=side*(entry-stop)
    if dist<=0 or dist>4*a:return None,'stop_structure'
    risk_pct=dist/entry;cost=2*fee+slip
    if risk_pct<cost:return None,'cost_vs_stop'
    target=entry+side*2*dist if c['engine']!='range' else c['range_target']
    reward=side*(target-entry)
    if reward<=0 or (c['engine']=='range' and (reward/entry-cost)/(risk_pct+cost)<1.25):return None,'range_reward'
    mmr=float(tier['mmr'])
    maxlev=min(mode.cap,int(float(rule['maxLeverage'])),int(float(tier['leverage'])),math.floor(1/(mmr+2*fee+slip+1.25*risk_pct)))
    if maxlev<5:return None,'safe_leverage'
    cap_notional=min(float(tier['maxTierValue']),float(rule['maxMarketOrderQty'])*entry,margin_cap*maxlev)
    if mode.risk is None:lev=maxlev;notional=cap_notional
    else:
        # Risk budget selects notional FIRST. Use the smallest feasible permitted leverage.
        notional=min(cap_notional,equity*mode.risk/(risk_pct+cost))
        lev=min(maxlev,max(5,math.ceil(notional/margin_cap)))
    notional=min(notional,margin_cap*lev,equity/(1/lev+2*fee+slip))
    step=float(rule['quantityMultiplier']);qty=math.floor(notional/entry/step)*step;notional=qty*entry
    if qty<float(rule['minOrderQty']) or notional<float(rule['minOrderAmount']):return None,'minimum_order'
    liq=entry*(1-side*(1/lev-mmr-fee));margin=notional/lev
    if side*(stop-liq)<=0:return None,'stop_beyond_liquidation'
    return dict(**c,entry=entry,stop=stop,initial_stop=stop,target=target,risk_price=dist,
                fee=fee,slip=slip,qty=qty,margin=margin,lev=lev,liq=liq,notional=notional,
                funding=0.,entry_fee=notional*fee,be=entry*(1+side*cost)),None

def exit_price(p,m,k):
    # OHLC order is unknown. Conservative priority for same-candle extremes.
    side=p['side'];o,h,l,close=m;_,kh,kl,_=k
    if (kl<=p['liq'] if side==1 else kh>=p['liq']):return p['liq'],'liquidation_proxy'
    if (kl<=p['stop'] if side==1 else kh>=p['stop']):
        return (min(o,p['stop']) if side==1 else max(o,p['stop']))*(1-side*p['slip']),'stop'
    if (h>=p['target'] if side==1 else l<=p['target']):return p['target']*(1-side*p['slip']),'target'
    return None,None

def trail(p,m):
    _,h,l,_=m;side=p['side'];r=p['risk_price'];entry=p['entry']
    # Activation at 1.5R, never on the same candle as the new stop. No range trailing.
    if p['engine']=='range':return
    if (h-entry>=1.5*r if side==1 else entry-l>=1.5*r):
        proposed=max(p['be'],h-r) if side==1 else min(p['be'],l+r)
        p['stop']=max(p['stop'],proposed) if side==1 else min(p['stop'],proposed)

def prepare(valid):
    idx=valid['BTCUSDT'][0].index
    packed={}
    for s,(m,k,f,tier) in valid.items():
        if s=='BTCUSDT':continue
        if not m.index.equals(idx) or not k.index.equals(idx):raise ValueError('misaligned data')
        events=defaultdict(list)
        for time,rate in f.items():
            at=idx.searchsorted(time,side='right')-1
            if 0<=at<len(idx):events[at].append((time,float(rate)))
        packed[s]=(m[['open','high','low','close']].to_numpy(),k[['open','high','low','close']].to_numpy(),events,tier)
    return idx,packed

def simulate(rules,idx,packed,candidates,start,end,mode,initial=20,margin_cap=5):
    lo=idx.searchsorted(pd.Timestamp(start));hi=idx.searchsorted(pd.Timestamp(end))
    equity=float(initial);peak=equity;real_peak=equity;dd=0.;real_dd=0.;p=None;trades=[];blocks=Counter()
    day=None;day_equity=equity;n_signals=0
    for i in range(lo,hi):
        t=idx[i];cs=candidates.get(t,[]);n_signals+=len(cs)
        if day!=t.date():day=t.date();day_equity=equity
        if p is None and cs:
            if equity<=initial*.7 or equity<=day_equity*.94 or equity<=0:blocks['loss_lock']+=len(cs)
            else:
                for c in cs:
                    if i>=hi-1:blocks['end']+=1;continue
                    s=c['symbol'];m,k,_,tier=packed[s]
                    q,why=plan(c,m[i,0],equity,rules[s],tier,mode,margin_cap)
                    if q is None:blocks[why]+=1;continue
                    p=q;p['i']=i;p['time']=t;break
        elif p is not None:blocks['position_open']+=len(cs)
        if p is None:continue
        ms,ks,events,_=packed[p['symbol']];m=ms[i];k=ks[i]
        price,reason=exit_price(p,m,k)
        for ft,rate in events.get(i,[]):
            if ft<=p['time']:continue
            cash=-p['side']*p['qty']*k[0]*rate
            # Don't credit positive funding if same-bar exit ordering ambiguous.
            if reason is None or ft==t or cash<0:p['funding']+=cash*(mode.stress if cash<0 else 1.)
        maxbars=32 if p['engine']=='range' else 96
        if reason is None and (i-p['i']+1>=maxbars or i==hi-1):
            price=m[-1]*(1-p['side']*p['slip']);reason='time_or_end'
        if reason is not None:
            gross=p['side']*p['qty']*(price-p['entry']);exit_fee=p['qty']*price*p['fee']
            if reason=='liquidation_proxy':gross=-p['margin'];exit_fee=0
            pnl=gross-p['entry_fee']-exit_fee+p['funding'];equity+=pnl
            trades.append(dict(engine=p['engine'],symbol=p['symbol'],side='long' if p['side']==1 else 'short',entry_time=str(p['time']),exit_time=str(t),entry=p['entry'],exit=price,initial_stop=p['initial_stop'],stop=p['stop'],target=p['target'],lev=p['lev'],margin=p['margin'],notional=p['notional'],pnl=pnl,funding=p['funding'],exit_reason=reason,account=equity))
            real_peak=max(real_peak,equity);real_dd=max(real_dd,1-equity/real_peak)
            marked=equity;p=None
        else:
            marked=equity+p['side']*p['qty']*(k[-1]-p['entry'])-p['entry_fee']-p['qty']*k[-1]*p['fee']+p['funding']
            trail(p,m)
        peak=max(peak,marked);dd=max(dd,1-marked/peak)
    win=int(sum(z['pnl']>0 for z in trades));pos=sum(max(0,z['pnl']) for z in trades);neg=-sum(min(0,z['pnl']) for z in trades)
    return dict(mode=mode.name,initial=initial,final=round(equity,6),net=round(equity-initial,6),trades=len(trades),
        wins=win,losses=len(trades)-win,pf=round(pos/neg,4) if neg else None,max_mtm_dd_pct=round(100*dd,3),max_realized_dd_pct=round(100*real_dd,3),
        signals=n_signals,blocks=dict(blocks),exits=dict(Counter(z['exit_reason'] for z in trades)),
        leverage_counts=dict(sorted(Counter(z['lev'] for z in trades).items())),
        engine_pnl={e:round(sum(z['pnl'] for z in trades if z['engine']==e),6) for e in ENGINES[:-1]},
        avg_margin=round(float(np.mean([z['margin'] for z in trades])),6) if trades else 0),trades

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--days',type=int,default=60);a.add_argument('--end',default='2026-12-27');a.add_argument('--cache',default='cache60');a.add_argument('--seed');a.add_argument('--output',default='results60');a.add_argument('--allow-partial',action='store_true');a.add_argument('--recent-only',action='store_true',help='Verify reused December benchmark cache directly');z=a.parse_args()
    end=pd.Timestamp(z.end,tz='UTC');start=end-pd.Timedelta(days=z.days);mid=start+pd.Timedelta(days=int(z.days*.7))
    if z.recent_only:
        from bes5_data import collect as collect5
        rules,valid,errors,_=collect5(z.cache,z.days,int(end.timestamp()*1000),32)
    else:rules,valid,errors=collect(z.cache,z.days,int(end.timestamp()*1000),z.seed,allow_partial=z.allow_partial)
    candidates=create_candidates(valid);idx,packed=prepare(valid)
    report={'start':str(start),'end':str(end),'split':str(mid),'valid':[s for s in valid if s!='BTCUSDT'],'errors':errors,'results':[]}
    p=Path(z.output);p.mkdir(exist_ok=True,parents=True)
    periods=[('full',start,end),('first70',start,mid),('last30',mid,end)]
    dec=pd.Timestamp('2026-12-01',tz='UTC')
    if start<dec<end:periods.extend([('preDecember',start,dec),('December',dec,end)])
    for label,begin,finish in periods:
        for engine in ENGINES:
            # All standalone engines use the exact same risk, cost and entry execution.
            for mode in MODES:
                r,tr=simulate(rules,idx,packed,candidates[engine],begin,finish,mode)
                row=dict(period=label,engine=engine,**r);report['results'].append(row)
                pd.DataFrame(tr).to_csv(p/f'{engine}_{mode.name}_{label}.csv',index=False)
                print(json.dumps({k:row[k] for k in ('period','engine','mode','net','final','trades','pf','max_mtm_dd_pct','signals','exits','leverage_counts')}),flush=True)
    (p/'summary.json').write_text(json.dumps(report,indent=2))
if __name__=='__main__':main()
