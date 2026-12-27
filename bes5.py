"""BES 5.0 research/backtest only. No secrets, accounts, order APIs or live signals.
One fixed hypothesis: 24h directional strength + 1h low-volume pullback + 15m reversal.
All entries occur on the next candle; current contract limits are historical proxies.
"""
import argparse,json,math
from dataclasses import dataclass
from pathlib import Path
from collections import Counter
import numpy as np,pandas as pd
from bes5_data import collect,Q,DAY

@dataclass(frozen=True)
class Mode:
    name:str
    leverage_cap:int
    risk_fraction:float|None
    stress:float=1.0

MODES=(Mode('5x_5usdt_margin',5,None),
       Mode('50x_cap_5usdt_margin',50,None),
       Mode('50x_cap_2pct_risk',50,.02),
       Mode('50x_cap_2pct_risk_stress',50,.02,2.0))

def features(d,b):
    c=d.close
    atr=pd.concat([d.high-d.low,(d.high-c.shift()).abs(),(d.low-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    # Pre-trigger 24h trend and 1h pullback; current candle only confirms reversal.
    base=d.turnover.shift(5).rolling(96).mean()
    return pd.DataFrame(dict(atr=atr,atrp=atr/c,ret4=c.pct_change(16),
        trend24=c.shift(1).pct_change(96),pullback=c.shift(1).pct_change(4),
        volume_ratio=d.turnover.shift(1).rolling(4).mean()/base.replace(0,np.nan),
        liquidity=d.turnover.rolling(96).sum(), prevhigh=d.high.shift(),prevlow=d.low.shift(),
        low6=d.low.rolling(6).min(),high6=d.high.rolling(6).max(),close=c,open=d.open))

def candidate_pool(valid):
    btc=valid['BTCUSDT'][0]
    fs={s:features(v[0],btc) for s,v in valid.items() if s!='BTCUSDT'}
    trends=pd.DataFrame({s:f.trend24 for s,f in fs.items()})
    ret=pd.DataFrame({s:f.ret4 for s,f in fs.items()})
    liquid=pd.DataFrame({s:f.liquidity>=1_000_000 for s,f in fs.items()})
    eligible=ret.where(liquid)
    breadth=(eligible>0).sum(axis=1)/eligible.notna().sum(axis=1).replace(0,np.nan)
    br=btc.close.pct_change(16)
    # Compare all surviving market candidates at each time, never select using future returns.
    ranks=trends.where(liquid).rank(axis=1,pct=True)
    out={}
    for s,f in fs.items():
        long_ok=(f.trend24>0)&(ranks[s]>=.60)&(f.pullback<0)&(f.close>f.prevhigh)&(f.close>f.open)&~((br<-.01)&(breadth<.30))
        short_ok=(f.trend24<0)&(ranks[s]<=.40)&(f.pullback>0)&(f.close<f.prevlow)&(f.close<f.open)&~((br>.01)&(breadth>.70))
        ok=(long_ok|short_ok)&(f.volume_ratio<=1.30)&(f.liquidity>=1e6)&(f.atrp.between(.0015,.025))
        for t in f.index[ok.fillna(False)]:
            a=f.loc[t];side=1 if long_ok.loc[t] else -1
            rank=float(ranks.loc[t,s]) if side==1 else 1-float(ranks.loc[t,s])
            score=rank+min(abs(float(a.trend24))/max(float(a.atrp),.001),10)/10
            raw_stop=min(float(a.low6),float(a.close-1.2*a.atr)) if side==1 else max(float(a.high6),float(a.close+1.2*a.atr))
            out.setdefault(t+pd.Timedelta(minutes=15),[]).append(dict(symbol=s,side=side,score=score,raw_stop=raw_stop,atr=float(a.atr),signal_close=float(a.close)))
    for v in out.values():v.sort(key=lambda x:(-x['score'],x['symbol']))
    return out

def max_safe_leverage(cap,mmr,distance,fee,slip):
    # Reserve for maintenance margin, exit cost, and 25% safety beyond structural stop.
    if min(distance,fee,slip)<0 or mmr<0:raise ValueError('negative input')
    return min(int(cap),math.floor(1/(mmr+fee+slip+1.25*distance)))

def position_plan(c,opening,equity,rule,tier,mode,margin_cap=5):
    side=c['side']; slip=.001*mode.stress;fee=float(rule['takerFeeRate'])*mode.stress
    if abs(opening-c['signal_close'])>.5*c['atr']:return None,'gap'
    entry=opening*(1+side*slip); stop=c['raw_stop']
    d=side*(entry-stop)
    if d<=0 or d>3*c['atr']:return None,'structure'
    frac=d/entry
    if frac<2*(fee+slip):return None,'cost_vs_stop'
    mmr=float(tier['mmr'])
    allowed=min(int(float(rule['maxLeverage'])),int(float(tier['leverage'])),mode.leverage_cap)
    lev=max_safe_leverage(allowed,mmr,frac,fee,slip)
    if lev<5:return None,'insufficient_safe_leverage'
    # When no risk cap, deploy at most 5 USDT margin: aggressive research scenario.
    # The risk-capped variant can deploy less and does not equate leverage with position size.
    notional=min(margin_cap*lev,float(tier['maxTierValue']),float(rule['maxMarketOrderQty'])*entry)
    if mode.risk_fraction is not None:notional=min(notional,equity*mode.risk_fraction/(frac+fee*2+slip))
    notional=min(notional,equity/(1/lev+fee*2+slip))
    step=float(rule['quantityMultiplier']);qty=math.floor(notional/entry/step)*step
    notional=qty*entry
    if qty<float(rule['minOrderQty']) or notional<float(rule['minOrderAmount']):return None,'minimum_order'
    margin=notional/lev
    liq=entry*(1-side*(1/lev-mmr-fee))
    return dict(symbol=c['symbol'],side=side,entry=entry,stop=stop,target=entry+side*2*d,
                risk_price=d,fee=fee,slip=slip,qty=qty,margin=margin,lev=lev,mmr=mmr,liq=liq,
                notional=notional,funding=0,initial_stop=stop,entry_fee=notional*fee,be=entry+side*entry*(2*fee+slip)),None

def calc_exit(p,m,k):
    side=p['side']; entry=p['entry']; stop=p['stop']; liq=p['liq'];target=p['target']
    liquidated=(k.low<=liq if side==1 else k.high>=liq)
    stopped=(k.low<=stop if side==1 else k.high>=stop)
    reached=(m.high>=target if side==1 else m.low<=target)
    # When OHLC cannot identify ordering, account for liquidation first, then stop.
    if liquidated:return liq,'liquidation_proxy'
    if stopped:return (min(stop,m.open) if side==1 else max(stop,m.open))*(1-side*p['slip']),'stop'
    if reached:return target*(1-side*p['slip']),'target'
    return None,None

def simulate(rules,valid,candidates,start,end,mode,initial=20,margin_cap=5):
    equity=initial;peak=equity;dd=0.;p=None;trades=[];blocked=Counter();day=None;day_equity=initial
    start=pd.Timestamp(start);end=pd.Timestamp(end)
    idx=valid['BTCUSDT'][0].index
    idx=idx[(idx>=start)&(idx<end)]
    n_signals=sum(len(candidates.get(t,[])) for t in idx)
    for t in idx:
        if day!=t.date():day=t.date();day_equity=equity
        if p is None and candidates.get(t):
            if equity<=initial*.7 or equity<=day_equity*.9:blocked['loss_lock']+=len(candidates[t])
            else:
                for c in candidates[t]:
                    if t+pd.Timedelta(hours=1)>end:blocked['terminal']+=1;continue
                    s=c['symbol'];m,k,f,tier=valid[s]
                    plan,why=position_plan(c,float(m.loc[t,'open']),equity,rules[s],tier,mode,margin_cap)
                    if plan is None:blocked[why]+=1;continue
                    p=plan;p['time']=t;p['score']=c['score'];break
        elif p is not None and candidates.get(t):blocked['position_open']+=len(candidates[t])
        if p is None:continue
        m,k,f,_=valid[p['symbol']];m=m.loc[t];k=k.loc[t]
        price,reason=calc_exit(p,m,k)
        for ft,rate in f.loc[(f.index>=t)&(f.index<t+pd.Timedelta(minutes=15))].items():
            if ft<=p['time']:continue
            q=-p['side']*p['qty']*float(k.open)*float(rate)
            # Exit ordering inside a 15m bar is uncertain. Never credit unknown settlements.
            if reason is None or ft==t or q<0:p['funding']+=q*(mode.stress if q<0 else 1)
        if reason is None and (t-p['time']>=pd.Timedelta(hours=24)-pd.Timedelta(minutes=15) or t==idx[-1]):
            price=float(m.close)*(1-p['side']*p['slip']);reason='time_or_end'
        if reason is not None:
            gross=p['side']*p['qty']*(price-p['entry'])
            exitfee=p['qty']*price*p['fee']
            if reason=='liquidation_proxy':gross=-p['margin'];exitfee=0
            pnl=gross-p['entry_fee']-exitfee+p['funding'];equity+=pnl
            peak=max(peak,equity);dd=max(dd,(peak-equity)/peak if peak else 1)
            trades.append(dict(symbol=p['symbol'],side='long' if p['side']==1 else 'short',entry_time=str(p['time']),exit_time=str(t),entry=p['entry'],exit=price,initial_stop=p['initial_stop'],stop=p['stop'],target=p['target'],lev=p['lev'],margin=p['margin'],pnl=pnl,exit_reason=reason,account=equity,funding=p['funding']))
            p=None
        else:
            # Break-even adjustment starts on the NEXT candle; no hindsight intrabar.
            if (m.high>=p['entry']+p['risk_price'] if p['side']==1 else m.low<=p['entry']-p['risk_price']):
                p['stop']=max(p['stop'],p['be']) if p['side']==1 else min(p['stop'],p['be'])
    win=int(sum(x['pnl']>0 for x in trades));pos=sum(max(0,x['pnl']) for x in trades);neg=-sum(min(0,x['pnl']) for x in trades)
    return dict(mode=mode.name,initial=initial,final=round(equity,4),net=round(equity-initial,4),
                trades=len(trades),win=win,loss=len(trades)-win,pf=round(pos/neg,3) if neg else None,
                max_realized_dd_pct=round(dd*100,2),signal_candidates=n_signals,
                leverage_counts=dict(sorted(Counter(x['lev'] for x in trades).items())),
                exits=dict(Counter(x['exit_reason'] for x in trades)),blocks=dict(blocked),
                avg_margin=round(np.mean([x['margin'] for x in trades]),4) if trades else 0),trades

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--days',type=int,default=26);a.add_argument('--end',default='2026-12-27')
    a.add_argument('--count',type=int,default=32);a.add_argument('--cache',default='cache');a.add_argument('--output',default='results_v50');args=a.parse_args()
    end=pd.Timestamp(args.end,tz='UTC');start=end-pd.Timedelta(days=args.days);mid=start+pd.Timedelta(days=int(args.days*.7))
    p=Path(args.output);p.mkdir(parents=True,exist_ok=True)
    rules,valid,errors,selected=collect(f'{args.cache}_{int(end.timestamp()*1000)}_{args.days}',args.days,int(end.timestamp()*1000),args.count)
    candidates=candidate_pool(valid)
    report=dict(start=str(start),end=str(end),holdout_start=str(mid),selected=selected,valid=list(valid),errors=errors,contract_caps={s:dict(max=int(float(rules[s]['maxLeverage'])),tier=int(float(v[3]['leverage'])),mmr=float(v[3]['mmr'])) for s,v in valid.items() if s!='BTCUSDT'},results=[])
    for mode in MODES:
        for label,lo,hi in [('full',start,end),('first70',start,mid),('last30',mid,end)]:
            r,ts=simulate(rules,valid,candidates,lo,hi,mode)
            report['results'].append(dict(period=label,**r));pd.DataFrame(ts).to_csv(p/f'{mode.name}_{label}.csv',index=False)
            print(json.dumps(dict(period=label,**r)),flush=True)
    (p/'summary.json').write_text(json.dumps(report,indent=2))
if __name__=='__main__':main()
