"""BES: tek portföy, kapanmış mumdan sonra sanal işlem. Gerçek emir YOK."""
import argparse
import json
import math
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
from market import fetch, BAR
from strategy import CONFIGS, features

SYMBOLS=("BTCUSDT","ETHUSDT","SOLUSDT")
FEE=.0006
SLIP=.0005
FUNDING=.0001 # varsayım: her 8 saat, her iki yöne de maliyet
RISK=.005
GROSS_CAP=1.0 # brüt açık tutar/özsermaye; kaldıraç kullanılmaz
DAILY_LOSS=.02
MAX_POS=2

def simulate(data,cfg,start_cash=1000,fee=FEE,slip=SLIP,funding=FUNDING):
    cash=start_cash
    pos={}
    pending={}
    trades=[]
    equity=[]
    day=None
    day_start=start_cash
    def value(prices):
        return cash+sum(p["side"]*(prices[s]-p["entry"])*p["qty"] for s,p in pos.items())
    def close(s,px,t,reason):
        nonlocal cash
        p=pos.pop(s)
        out=px*(1-p["side"]*slip)
        gross=(out-p["entry"])*p["side"]*p["qty"]
        out_fee=out*p["qty"]*fee
        cash+=gross-out_fee
        trades.append(dict(symbol=s,side="long" if p["side"]==1 else "short",
            entry_time=p["time"],exit_time=t,entry=p["entry"],exit=out,qty=p["qty"],
            pnl=gross-p["fee"]-out_fee-p["funding"],funding=p["funding"],reason=reason))
    names=sorted(data)
    idx=data[names[0]].index
    if any(not data[s].index.equals(idx) for s in names):
        raise ValueError("Portföy zaman çizelgeleri aynı değil")
    rows={s:list(data[s].itertuples()) for s in names}
    for i,t in enumerate(idx):
        rr={s:rows[s][i] for s in names}
        op={s:r.open for s,r in rr.items()}
        cl={s:r.close for s,r in rr.items()}
        eq_open=value(op)
        if t.date()!=day:
            day,day_start=t.date(),eq_open
        # Önce var olan pozisyonların periyodik funding maliyeti.
        if t.minute==0 and t.hour%8==0:
            for s,p in pos.items():
                cost=op[s]*p["qty"]*funding
                cash-=cost
                p["funding"]+=cost
        # Bir önceki kapanışın sinyali, bu mumun açılışında işlenir.
        for s,(side,a) in pending.items():
            if s in pos or len(pos)>=MAX_POS or value(op)<=day_start*(1-DAILY_LOSS):
                continue
            entry=op[s]*(1+side*slip)
            dist=a*cfg.stop_atr
            eq=max(0,value(op))
            gross=sum(op[b]*p["qty"] for b,p in pos.items())
            qty=min(eq*RISK/(dist+entry*2*(fee+slip)),max(0,GROSS_CAP*eq-gross)/entry)
            if not math.isfinite(qty) or qty<=0 or entry-side*dist<=0 or entry+side*dist*cfg.target_r<=0:
                continue
            entry_fee=entry*qty*fee
            cash-=entry_fee
            pos[s]=dict(side=side,entry=entry,qty=qty,stop=entry-side*dist,
                        target=entry+side*dist*cfg.target_r,dist=dist,fee=entry_fee,
                        funding=0,time=t,i=i)
        pending={}
        for s,p in list(pos.items()):
            r=rr[s]
            side=p["side"]
            stop_hit=r.low<=p["stop"] if side==1 else r.high>=p["stop"]
            target_hit=r.high>=p["target"] if side==1 else r.low<=p["target"]
            if stop_hit:
                close(s,min(r.open,p["stop"]) if side==1 else max(r.open,p["stop"]),t,"stop")
            elif target_hit:
                close(s,p["target"],t,"target")
            elif i-p["i"]>=cfg.max_bars:
                close(s,r.close,t+pd.Timedelta(minutes=15),"time")
            elif i==len(idx)-1:
                close(s,r.close,t+pd.Timedelta(minutes=15),"end")
            else:
                # Yeni stop sadece sonraki mumda geçerli, hiçbir zaman geriye gitmez.
                gain=side*(r.close-p["entry"])
                if gain>=p["dist"]:
                    new=p["entry"]+side*max(p["entry"]*2*(fee+slip),gain*.5)
                    if side*(r.close-new)>0:
                        p["stop"]=max(p["stop"],new) if side==1 else min(p["stop"],new)
        eq=value(cl)
        equity.append((t+pd.Timedelta(minutes=15),eq))
        if i==len(idx)-1 or eq<=day_start*(1-DAILY_LOSS):
            continue
        for s,r in rr.items():
            signal=getattr(r,cfg.setup) if cfg.trend else r.ref
            a=r.atr1 if cfg.setup=="breakout" else r.atr
            if s in pos or not signal or not np.isfinite(a) or a<=0:
                continue
            if cfg.trend and (not np.isfinite(r.adx) or r.adx<cfg.adx_min):
                continue
            if a*cfg.stop_atr/r.close < cfg.min_cost_ratio*2*(fee+slip):
                continue
            pending[s]=(int(signal),a)
    return pd.DataFrame(trades, columns=["symbol","side","entry_time","exit_time","entry","exit","qty","pnl","funding","reason"]),pd.Series(dict(equity),name="equity")

def summary(trades,eq,cash):
    wins=trades.loc[trades.pnl>0,"pnl"].sum()
    losses=-trades.loc[trades.pnl<0,"pnl"].sum()
    pf=wins/losses if losses else None
    cumulative=pd.concat([pd.Series([cash]),eq.reset_index(drop=True)],ignore_index=True)
    dd=(cumulative/cumulative.cummax()-1).min()
    return {"trades":len(trades),"net":round(float(eq.iloc[-1]-cash),2),
            "pf":round(float(pf),3) if pf is not None else None,
            "max_dd_pct":round(float(-100*dd),2),
            "win_pct":round(100*(trades.pnl>0).mean(),2) if len(trades) else None}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--days",type=int,default=90)
    p.add_argument("--cash",type=float,default=1000)
    p.add_argument("--end",help="UTC kapanış tarihi, örn. 2026-11-20")
    p.add_argument("--output",default="results")
    p.add_argument("--cache",default="market_cache")
    args=p.parse_args()
    if not 30<=args.days<=180 or args.cash<=0: p.error("En az 30 gün ve pozitif sermaye gerekli.")
    end=int(pd.Timestamp(args.end,tz="UTC").timestamp()*1000)//BAR*BAR if args.end else int(time.time()*1000)//BAR*BAR
    path=Path(args.output); path.mkdir(exist_ok=True)
    cache=Path(args.cache); cache.mkdir(exist_ok=True)
    def get(s):
        f=cache/f"{s}_{args.days}_{end}.csv"
        if f.exists():
            raw=pd.read_csv(f,index_col=0,parse_dates=True)
        else:
            raw=fetch(s,args.days,end)
            raw.to_csv(f)
        return s,features(raw)
    with ThreadPoolExecutor(max_workers=3) as pool:
        data=dict(pool.map(get,SYMBOLS))
    # İlk 10 gün yalnız ısınma; sonraki veride ilk %70 geliştirme, son %30 dokunulmamış holdout.
    idx=data[SYMBOLS[0]].index[10*96:]
    split=idx[int(len(idx)*.7)]
    windows={"development":idx[idx<split],"holdout":idx[idx>=split]}
    result=[]
    breakdown=[]
    for cfg in CONFIGS:
        for regime,mult in (("normal",1),("stress",2)):
            for period,ix in windows.items():
                sub={s:x.loc[ix] for s,x in data.items()}
                trades,eq=simulate(sub,cfg,args.cash,FEE*mult,SLIP*mult,FUNDING*mult)
                label=f"{cfg.name}_{regime}_{period}"
                trades.to_csv(path/f"{label}_trades.csv",index=False)
                eq.to_csv(path/f"{label}_equity.csv")
                rec={"strategy":cfg.name,"cost":regime,"period":period,**summary(trades,eq,args.cash)}
                result.append(rec)
                for (symbol,side),group in trades.groupby(["symbol","side"]):
                    gain=group.loc[group.pnl>0,"pnl"].sum()
                    loss=-group.loc[group.pnl<0,"pnl"].sum()
                    breakdown.append(dict(strategy=cfg.name,cost=regime,period=period,symbol=symbol,side=side,trades=len(group),net=round(float(group.pnl.sum()),2),pf=round(float(gain/loss),3) if loss else None))
                print(json.dumps(rec,ensure_ascii=False),flush=True)
    pd.DataFrame(result).to_csv(path/"summary.csv",index=False)
    pd.DataFrame(breakdown,columns=["strategy","cost","period","symbol","side","trades","net","pf"]).to_csv(path/"breakdown.csv",index=False)
    assessments=[]
    for cfg in CONFIGS:
        def find(cost,period): return next(r for r in result if r["strategy"]==cfg.name and r["cost"]==cost and r["period"]==period)
        dev,hold,stress=find("normal","development"),find("normal","holdout"),find("stress","holdout")
        criteria={"dev_pf":(dev["pf"] or 0)>=1.15,"holdout_pf":(hold["pf"] or 0)>=1.15,
                  "holdout_sample":hold["trades"]>=100,"stress_pf":(stress["pf"] or 0)>1,
                  "stress_sample":stress["trades"]>=50}
        assessments.append({"strategy":cfg.name,**criteria,"gate":"PASS" if all(criteria.values()) else "FAIL"})
    pd.DataFrame(assessments).to_csv(path/"research_gate.csv",index=False)
    (path/"metadata.json").write_text(json.dumps(dict(start=str(idx[0]),split=str(split),
        end=str(idx[-1]),symbols=SYMBOLS,fee=FEE,slip=SLIP,funding_assumption=FUNDING,
        note="Holdout seçime göre yeniden ayarlanırsa artık bağımsız değildir; likidasyon, spread, emir defteri, lot adımı modellenmemiştir."),indent=2),encoding="utf-8")

if __name__=="__main__": main()
