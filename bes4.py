"""BES 4.0: one hypothesis, cost-aware trend, no orders."""
import argparse,json,math,time
from collections import Counter
from decimal import Decimal,ROUND_DOWN
from pathlib import Path
import numpy as np
import pandas as pd
from bes4_data import load_all,SYMBOLS,DAY,HOUR
from strategy import ema,atr

RISK=.005
LEVERAGE=5
FEE=.0006
SLIP=.001
MAX_HOLD=24
DAILY_LOSS=.02
MAX_DD=.10

def closed_align(s,index,period):
    s=s.copy()
    s.index+=pd.Timedelta(period)
    return pd.Series(s.reindex(index+pd.Timedelta(hours=1),method="ffill").to_numpy(),index=index)

def higher(d,period,n):
    g=d.resample(period)
    h=g.agg(dict(open="first",high="max",low="min",close="last",volume="sum"))
    return h[g.close.count()==n]

def build_features(data):
    btc=data["BTCUSDT"]
    bd=higher(btc,"1D",24)
    direction=np.sign(bd.close-ema(bd.close,20))
    bdir=direction.where(direction==np.sign(bd.close.pct_change(7)),0)
    features={}
    for s in SYMBOLS:
        d=data[s].copy()
        h4=higher(d,"4h",4)
        mom=h4.close.pct_change(42)
        vol=h4.close.pct_change().rolling(42).std()*np.sqrt(42)
        strength=closed_align((mom/vol.replace(0,np.nan)),d.index,"4h")
        trend=closed_align(np.sign(ema(h4.close,20)-ema(h4.close,50)),d.index,"4h")
        regime=closed_align(bdir,d.index,"1D")
        # Only own historical trend sets direction; separate BTC regime as veto.
        direction=np.select([(regime==1)&(trend==1)&(strength>=.5),
                             (regime==-1)&(trend==-1)&(strength<=-.5)],[1,-1],default=0)
        d["direction"]=direction
        d["strength"]=strength
        d["atr"]=atr(d)
        d["ema20"]=ema(d.close,20)
        d["turnover24"]=d.turnover.rolling(24).sum()
        d["basis"]=(d.mark_close/d.index_close)-1
        d["swing_low"]=d.low.rolling(8).min()
        d["swing_high"]=d.high.rolling(8).max()
        features[s]=d
    # Historical expectation: non-overlapping daily outcomes across symbols.
    # 24-hour future returns mature 24h later; no outcome enters before maturity.
    # Average across assets first, then equally weighted days, so correlation
    # cannot masquerade as independent daily samples.
    for side in (1,-1):
        samples={}
        for s,d in features.items():
            snap=d.loc[d.index.hour==23].copy()
            y=side*(snap.close.shift(-1)/snap.close-1)
            y=y.where(snap.direction==side)
            y.index+=pd.Timedelta(days=1) # outcome available at maturity candle close
            samples[s]=y
        daily=pd.DataFrame(samples).mean(axis=1)
        mean=daily.rolling(60,min_periods=10).mean()
        count=daily.rolling(60,min_periods=1).count()
        for d in features.values():
            d[f"expect_{side}"]=mean.reindex(d.index,method="ffill")
            d[f"sample_{side}"]=count.reindex(d.index,method="ffill")
    return features

def plan(r,rule,side,cash,mult,entry):
    if not np.isfinite(r.atr) or r.atr<=0 or entry<=0:return None,"bad_price"
    # Stop beyond structure, minimum 1.5 ATR; reject over-wide setups.
    struct=r.swing_low-.2*r.atr if side==1 else r.swing_high+.2*r.atr
    dist=max(1.5*r.atr,side*(entry-struct))
    if dist>3*r.atr or dist/entry>=.12 or entry-side*dist<=0:return None,"stop"
    fee=float(rule.get("takerFeeRate",FEE))*mult
    slip=SLIP*mult
    fund=max(0,side*r.fund24)*mult
    # Costs estimated only from last settled rates; no future benefit assumed.
    cost=2*(fee+slip)+fund
    expect=getattr(r,"expect_1" if side==1 else "expect_m1",np.nan)
    # defined via renamed columns below
    if not np.isfinite(expect):return None,"expected_sample"
    if expect<=2*cost:return None,"expected_cost"
    # risk at stop, plus costs, rounded DOWN to lot step
    qty=min(cash*RISK/(dist+entry*cost),cash/(entry*(1/LEVERAGE+cost)))
    step=Decimal(str(rule["quantityMultiplier"]))
    qty=float((Decimal(str(qty))/step).to_integral_value(rounding=ROUND_DOWN)*step)
    if qty<float(rule["minOrderQty"]) or qty*entry<float(rule["minOrderAmount"]):return None,"minimum_order"
    if LEVERAGE>min(float(rule["maxLeverage"]),float(rule.get("tier_leverage",5))) or qty*entry>float(rule.get("tier_max",5000)):return None,"leverage_or_tier"
    # First-tier rate obtained from public API; use at least 1% conservatively.
    mmr=max(.01,float(rule.get("mmr",.01)))
    if 1/LEVERAGE-mmr-fee-fund<dist/entry+.02:return None,"liquidation_buffer"
    return dict(qty=qty,dist=dist,stop=entry-side*dist,fee=fee,slip=slip,margin=entry*qty/LEVERAGE,mmr=mmr),None

def simulate(features,rules,idx,cash0,mult=1,side_filter=0):
    d={s:features[s].loc[idx].rename(columns={"expect_-1":"expect_m1"}) for s in SYMBOLS}
    rows={s:list(x.itertuples()) for s,x in d.items()}
    cash=cash0;pos=None;pending=[];exit_pending=False
    daily_lock=False;hard_lock=False;day=None;day_start=cash0;peak=cash0
    last_exit={};trades=[];curve=[];counts=Counter()
    def balance(mark):
        return cash+(0 if pos is None else pos["side"]*(mark[pos["symbol"]]-pos["entry"])*pos["qty"])
    def close(price,t,reason):
        nonlocal cash,pos,exit_pending
        p=pos
        out=price*(1-p["side"]*p["slip"])
        gross=p["side"]*(out-p["entry"])*p["qty"]
        fee=out*p["qty"]*p["fee"]
        cash+=gross-fee
        trades.append(dict(symbol=p["symbol"],side="long" if p["side"]==1 else "short",entry_time=p["time"],
          exit_time=t,entry=p["entry"],exit=out,qty=p["qty"],initial_stop=p["initial_stop"],pnl=gross-fee-p["entry_fee"]-p["funding"],
          gross_pnl=gross,fees=fee+p["entry_fee"],funding=p["funding"],reason=reason,leverage=LEVERAGE,hours=i-p["i"]+1))
        last_exit[p["symbol"]]=i;pos=None;exit_pending=False
    def liq_price(p):
        # Funding decreases isolated reserve; no future collateral addition.
        return (p["entry"]-p["side"]*(max(0,p["margin"]-p["funding"])/p["qty"]))/(1-p["side"]*(p["mmr"]+p["fee"]))
    def liquidate(t):
        p=pos
        remain=max(0,p["margin"]-p["funding"])
        out=(p["entry"]-p["side"]*remain/p["qty"])/(1-p["side"]*p["fee"])
        close(out/(1-p["side"]*p["slip"]),t,"liquidation")
    for i,t in enumerate(idx):
        rr={s:rows[s][i] for s in SYMBOLS}
        mark_open={s:r.mark_open for s,r in rr.items()}
        mark_close={s:r.mark_close for s,r in rr.items()}
        eq=balance(mark_open)
        if t.date()!=day:day=t.date();day_start=eq;daily_lock=False
        if pos:
            p=pos;r=rr[p["symbol"]];side=p["side"]
            # Historical funding settles at the start of the bar before a new entry.
            f=side*r.fund_event*r.mark_open*p["qty"]
            if f>0:f*=mult
            cash-=f;p["funding"]+=f
            liq=liq_price(p)
            if side*(r.mark_open-liq)<=0:liquidate(t)
            elif side*(r.mark_open-p["stop"])<=0:close(r.open,t,"stop_gap")
            elif exit_pending:close(r.open,t,"trend_exit")
        eq=balance(mark_open)
        if eq<=day_start*(1-DAILY_LOSS):daily_lock=True
        if eq<=peak*(1-MAX_DD):hard_lock=True
        if not pos and not daily_lock and not hard_lock and i<len(idx)-1:
            for s,side,signal in pending:
                if i-last_exit.get(s,-99999)<12:continue
                r=rr[s];entry=r.open*(1+side*SLIP*mult)
                if abs(entry-signal.close)>.5*signal.atr:counts["gap"]+=1;continue
                q,why=plan(signal,rules[s],side,cash,mult,entry)
                if q is None:counts[why]+=1;continue
                entry_fee=entry*q["qty"]*q["fee"];cash-=entry_fee
                pos=dict(**q,symbol=s,side=side,entry=entry,initial_stop=q["stop"],i=i,time=t,funding=0.,entry_fee=entry_fee,best=entry)
                break
        pending=[]
        if pos:
            p=pos;r=rr[p["symbol"]];side=p["side"]
            liq=liq_price(p)
            # Same hourly candle stop/liquidation uncertain: liquidation priority.
            if (r.mark_low<=liq if side==1 else r.mark_high>=liq):
                liquidate(t)
            elif (r.mark_low<=p["stop"] if side==1 else r.mark_high>=p["stop"]):
                # Mark triggers; approximate fill in market, adverse gap and slippage.
                # Market and mark differ, use adverse basis at opening.
                price=p["stop"]*r.open/r.mark_open
                close(min(price,r.open) if side==1 else max(price,r.open),t,"stop")
            elif i-p["i"]+1>=MAX_HOLD or i==len(idx)-1:close(r.close,t+pd.Timedelta(hours=1),"time")
            else:
                if side*(r.mark_close-p["best"])>0:p["best"]=r.mark_close
                if side*(p["best"]-p["entry"])>=p["dist"]:
                    candidate=p["best"]-side*2*r.atr
                    if side*(r.mark_close-candidate)>0:
                        p["stop"]=max(p["stop"],candidate) if side==1 else min(p["stop"],candidate)
                if r.direction!=side:exit_pending=True
        eq=balance(mark_close);peak=max(peak,eq)
        curve.append(eq)
        if eq<=day_start*(1-DAILY_LOSS):daily_lock=True
        if eq<=peak*(1-MAX_DD):hard_lock=True
        if daily_lock or hard_lock or pos is not None or i==len(idx)-1:continue
        for s,r in rr.items():
            side=int(r.direction)
            if not side or (side_filter and side!=side_filter):continue
            if not (np.isfinite(r.oi_change) and np.isfinite(r.fund24) and np.isfinite(r.basis) and np.isfinite(r.atr)):counts["missing"]+=1;continue
            if r.turnover24<1_000_000 or not .002<=r.atr/r.close<=.04:counts["liquidity_vol"]+=1;continue
            # 1h pullback confirmation; do not pursue extended price.
            if not 0<side*(r.close-r.ema20)<=1.5*r.atr or side*(r.close-r.open)<=0:continue
            # No assumption that OI reveals long/short direction. Veto overcrowding.
            if side*r.fund24>.0015 or side*r.basis>.005 or (r.oi_change>.20 and side*r.fund24>.0005):counts["crowding"]+=1;continue
            counts["signals"]+=1;pending.append((s,side,r))
        pending.sort(key=lambda v:(-abs(v[2].strength),v[0]))
    trades=pd.DataFrame(trades,columns=["symbol","side","entry_time","exit_time","entry","exit","qty","initial_stop","pnl","gross_pnl","fees","funding","reason","leverage","hours"])
    e=pd.Series(curve,index=idx,name="equity")
    return trades,e,counts

def report(t,e,cash):
    win=t.loc[t.pnl>0,"pnl"].sum();loss=-t.loc[t.pnl<0,"pnl"].sum()
    curve=pd.concat([pd.Series([cash]),e.reset_index(drop=True)],ignore_index=True)
    return dict(trades=len(t),longs=int((t.side=="long").sum()),shorts=int((t.side=="short").sum()),
                net=round(e.iloc[-1]-cash,4),final=round(e.iloc[-1],4),
                pf=round(win/loss,3) if loss else None,max_drawdown_pct=round(-100*(curve/curve.cummax()-1).min(),2),
                fees=round(t.fees.sum(),4),funding=round(t.funding.sum(),4),
                liquidations=int((t.reason=="liquidation").sum()))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--days",type=int,default=27)
    p.add_argument("--end",help="UTC day boundary")
    p.add_argument("--cache",default="bes4_cache")
    p.add_argument("--output",default="bes4_results")
    a=p.parse_args()
    if not 7<=a.days<=27:p.error("Günlük OI API'si 30 kayıt verir; maksimum 27 test günü.")
    end=int(pd.Timestamp(a.end,tz="UTC").timestamp()*1000) if a.end else int(time.time()*1000)//DAY*DAY
    if end%DAY:p.error("Bitiş UTC gün sınırı olmalı.")
    data,rules=load_all(f"{a.cache}_{end}_{a.days}",a.days,end)
    features=build_features(data)
    idx=pd.date_range(pd.to_datetime(end-a.days*DAY,unit="ms",utc=True),periods=a.days*24,freq="h")
    o=Path(a.output);o.mkdir(exist_ok=True)
    split=idx[int(len(idx)*.7)]
    results=[]
    first=features[SYMBOLS[0]].loc[idx]
    diag={}
    for side in (1,-1):
        a=first[f"sample_{side}"]; b=first[f"expect_{side}"].dropna()
        diag[str(side)]=dict(min_days=int(a.min()),max_days=int(a.max()),
            expected_min_pct=round(100*b.min(),3) if len(b) else None,
            expected_max_pct=round(100*b.max(),3) if len(b) else None)
    print("EXPECTATION_DIAGNOSTICS",json.dumps(diag),flush=True)
    (o/"expectation_diagnostics.json").write_text(json.dumps(diag,indent=2))
    for cash in (20.,1000.):
        for mult in (1,2):
            for period,ix in (("continuous",idx),("holdout",idx[idx>=split])):
                t,e,counts=simulate(features,rules,ix,cash,mult)
                label=f"{cash:g}_{mult}_{period}"
                t.to_csv(o/f"{label}_trades.csv",index=False);e.to_csv(o/f"{label}_equity.csv")
                rec=dict(start_cash=cash,period=period,cost_multiplier=mult,**report(t,e,cash),skips=dict(counts))
                results.append(rec);print(json.dumps(rec,ensure_ascii=False),flush=True)
    (o/"summary.json").write_text(json.dumps(results,indent=2))
    print("NOT: Yalnızca sanal simülasyon. 27 günlük OI kapsamı nedeniyle uzun dönem kanıtı yok. 1000 USDT model ölçeği referanstır, yatırım önerisi değildir.")
if __name__=="__main__":main()
