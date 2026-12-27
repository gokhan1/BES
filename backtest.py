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
from leverage_research import LeveragePolicy, liquidation_price, MARK_BUFFER, FUND_INTERVAL

CORE_SYMBOLS=("BTCUSDT","ETHUSDT","SOLUSDT")
WIDE_SYMBOLS=CORE_SYMBOLS+("XRPUSDT","ADAUSDT","LINKUSDT","DOGEUSDT")
FEE=.0006
SLIP=.0005
FUNDING=.0001 # varsayım: her 8 saat, her iki yöne de maliyet
RISK=.005
GROSS_CAP=1.0 # brüt açık tutar/özsermaye; kaldıraç kullanılmaz
DAILY_LOSS=.02
MAX_POS=2

def simulate(data,cfg,start_cash=1000,fee=FEE,slip=SLIP,funding=FUNDING,policy=None):
    cash=start_cash
    pos={}
    pending={}
    pending_exits={}
    last_exit={}
    daily_locked=False
    trades=[]
    equity=[]
    day=None
    day_start=start_cash
    def value(prices):
        return cash+sum(p["side"]*(prices[s]-p["entry"])*p["qty"] for s,p in pos.items())
    def close(s,px,t,reason):
        nonlocal cash
        p=pos.pop(s)
        last_exit[s]=i
        out=px*(1-p["side"]*slip)
        gross=(out-p["entry"])*p["side"]*p["qty"]
        out_fee=out*p["qty"]*fee
        cash+=gross-out_fee
        trades.append(dict(symbol=s,side="long" if p["side"]==1 else "short",
            entry_time=p["time"],exit_time=t,entry=p["entry"],exit=out,qty=p["qty"],
            pnl=gross-p["fee"]-out_fee-p["funding"],gross_pnl=gross,fees=p["fee"]+out_fee,funding=p["funding"],bars_held=i-p["i"]+1,reason=reason,leverage=p.get("leverage",1),margin=p.get("margin",p["entry"]*p["qty"]),requested_leverage=p.get("requested_leverage",1)))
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
            daily_locked=False
        # Önce var olan pozisyonların periyodik funding maliyeti.
        if t.minute==0:
            for s,p in pos.items():
                if t.hour%FUND_INTERVAL.get(s,8)!=0: continue
                cost=op[s]*p["qty"]*funding
                cash-=cost
                p["funding"]+=cost
        if policy:
            # Açılışta tasfiye eşiği aşılmışsa planlı çıkıştan önce uygula.
            for s,p in list(pos.items()):
                side=p["side"]
                liq=liquidation_price(p,fee)
                if (op[s]*(1-MARK_BUFFER)<=liq if side==1 else op[s]*(1+MARK_BUFFER)>=liq):
                    remain=max(0,p["margin"]-p["funding"])
                    px=(p["entry"]-side*remain/p["qty"])/(1-side*fee)/(1-side*slip)
                    close(s,px,t,"liquidation_proxy")
        # Önceki kapanışta belirlenen trend dönüşü, sonraki açılışta uygulanır.
        for s,reason in pending_exits.items():
            if s in pos:
                close(s,op[s],t,reason)
        pending_exits.clear()
        if value(op)<=day_start*(1-DAILY_LOSS):
            daily_locked=True
        # Bir önceki kapanışın sinyali, bu mumun açılışında işlenir.
        for s,(side,a,level,requested,anchor,target_anchor,signal_close) in pending.items():
            if s in pos or len(pos)>=min(MAX_POS,cfg.max_positions) or daily_locked or value(op)<=day_start*(1-DAILY_LOSS) or i-last_exit.get(s,-10**9)<cfg.cooldown_bars:
                continue
            entry=op[s]*(1+side*slip)
            dist=a*cfg.stop_atr
            target_r=cfg.target_r
            if cfg.stop_source:
                # Swing seviyesi önceki mumda belirlenmiştir. Açılışta
                # stopun yanlış tarafındaki veya uzaklaşan girişleri atla.
                if abs(entry-signal_close)>.5*a or not np.isfinite(anchor): continue
                structural=side*(entry-anchor)
                if structural<=0: continue
                dist=max(a,structural)
                if dist>cfg.max_stop_atr*a or dist/entry<cfg.min_cost_ratio*2*(fee+slip):continue
            if cfg.target_source:
                if not np.isfinite(target_anchor):continue
                target_r=min(cfg.target_r,side*(target_anchor-entry)/dist)
                if target_r<1.5:continue
            eq=max(0,value(op))
            gross=sum(op[b]*p["qty"] for b,p in pos.items())
            qty=min(eq*cfg.risk_fraction/(dist+entry*2*(fee+slip)),max(0,GROSS_CAP*eq-gross)/entry)
            lev=1
            margin=entry*qty
            if policy:
                used=sum(p["margin"]+p["entry"]*p["qty"]*fee for p in pos.values())
                plan=policy.plan(s,side,entry,dist,eq,used,requested,fee,slip,funding,cfg.max_bars)
                if plan is None: continue
                qty,lev,margin=plan
            if not math.isfinite(qty) or qty<=0 or entry-side*dist<=0 or (target_r>0 and entry+side*dist*target_r<=0):
                continue
            entry_fee=entry*qty*fee
            cash-=entry_fee
            pos[s]=dict(side=side,entry=entry,qty=qty,stop=entry-side*dist,
                        target=entry+side*dist*target_r if target_r>0 else None,dist=dist,fee=entry_fee,
                        level=level, atr=a, best=entry,
                        funding=0,time=t,i=i,leverage=lev,margin=margin,requested_leverage=requested)
        pending={}
        for s,p in list(pos.items()):
            r=rr[s]
            side=p["side"]
            stop_hit=r.low<=p["stop"] if side==1 else r.high>=p["stop"]
            target_hit=p["target"] is not None and (r.high>=p["target"] if side==1 else r.low<=p["target"])
            # OHLC mark fiyat vekili + ters yön tamponu; aynı mumdaki
            # sıralama bilinmiyorsa tasfiye önce varsayılır (kötümser).
            liq=liquidation_price(p,fee) if policy else None
            liq_hit=policy and (r.low*(1-MARK_BUFFER)<=liq if side==1 else r.high*(1+MARK_BUFFER)>=liq)
            if liq_hit:
                # İzole teminatın tamamı kayıp varsayımı; funding iki kez düşülmez.
                remain=max(0,p["margin"]-p["funding"])
                px=(p["entry"]-side*remain/p["qty"])/(1-side*fee)/(1-side*slip)
                close(s,px,t,"liquidation_proxy")
            elif stop_hit:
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
                if side*(r.close-p["best"])>0:
                    p["best"]=r.close
                if gain>=p["dist"]*cfg.trail_start_r:
                    if cfg.chandelier_atr>0:
                        new=p["best"]-side*cfg.chandelier_atr*p["atr"]
                    else:
                        new=p["entry"]+side*max(p["entry"]*2*(fee+slip),gain*cfg.trail_fraction)
                    if side*(r.close-new)>0:
                        p["stop"]=max(p["stop"],new) if side==1 else min(p["stop"],new)
                if cfg.exit_reentry and getattr(r,"at_4h",False) and np.isfinite(p["level"]) and side*(r.close-p["level"])<-.15*p["atr"]:
                    pending_exits[s]="false_breakout"
                elif cfg.trend_exit and getattr(r,cfg.exit_source,0)==-side:
                    pending_exits[s]="trend_flip"
        eq=value(cl)
        equity.append((t+pd.Timedelta(minutes=15),eq))
        if eq<=day_start*(1-DAILY_LOSS):
            daily_locked=True
        if i==len(idx)-1 or daily_locked:
            continue
        # Tüm sıralama ve piyasa filtreleri mevcut kapanışla hesaplanır.
        scan=[(s,r) for s,r in rr.items() if (getattr(r,cfg.setup) if cfg.trend else r.ref)]
        if (cfg.breadth_min or cfg.breadth_fraction) and scan:
            if cfg.name.startswith("v33_"):
                scan.sort(key=lambda q:(-getattr(q[1],"confirmed_strength",0),q[0]))
            else:
                scan.sort(key=lambda q:(-getattr(q[1],"channel_strength",0),q[0]))
        if cfg.name.startswith("v35_"):
            scan.sort(key=lambda q:(-getattr(q[1],"small_strength",0),q[0]))
        # 7 günlük göreli momentum sıralaması, fiyat seviyesinden bağımsız.
        # 7 parite için en güçlü/en zayıf %40 (3 parite), 3 parite için 2 parite.
        if cfg.momentum_rank and scan:
            mom_values={s:getattr(r,"mom7",np.nan) for s,r in rr.items()}
            ranked=sorted((s for s,m in mom_values.items() if np.isfinite(m)),key=lambda s:(mom_values[s],s))
            rank_n=max(1,math.ceil(len(rr)*.4))
            best_longs=set(ranked[-rank_n:]) if len(ranked)==len(rr) else set()
            best_shorts=set(ranked[:rank_n]) if len(ranked)==len(rr) else set()
        for s,r in scan:
            signal=getattr(r,cfg.setup) if cfg.trend else r.ref
            a=getattr(r,cfg.atr_source)
            if s in pos or i-last_exit.get(s,-10**9)<cfg.cooldown_bars or not signal or not np.isfinite(a) or a<=0:
                continue
            if cfg.trend and (not np.isfinite(r.adx) or r.adx<cfg.adx_min):
                continue
            if not cfg.stop_source and a*cfg.stop_atr/r.close < cfg.min_cost_ratio*2*(fee+slip):
                continue
            if cfg.allowed_side and signal!=cfg.allowed_side: continue
            breadth_required=max(cfg.breadth_min,math.ceil(cfg.breadth_fraction*len(rr)))
            if breadth_required and sum(getattr(other,"trend4_direction",0)==signal for other in rr.values())<breadth_required:
                continue
            if cfg.benchmark_filter:
                btc=rr.get("BTCUSDT")
                if btc is None or getattr(btc,"trend4_direction",0)!=signal or not np.isfinite(getattr(btc,"mom7",np.nan)) or btc.mom7*signal<=0:
                    continue
            if cfg.momentum_rank:
                if not np.isfinite(mom_values[s]) or mom_values[s]*signal<=0 or s not in (best_longs if signal==1 else best_shorts):
                    continue
            if cfg.volatility_filter:
                vr=getattr(r,"vol_ratio7",np.nan)
                if not np.isfinite(vr) or not .7<=vr<=1.8:continue
            level=getattr(r,cfg.level_source,np.nan) if cfg.level_source else np.nan
            if cfg.exit_reentry and not np.isfinite(level): continue
            anchor=getattr(r,cfg.stop_source,np.nan) if cfg.stop_source else np.nan
            target_anchor=getattr(r,cfg.target_source,np.nan) if cfg.target_source else np.nan
            pending[s]=(int(signal),a,level,policy.signal_leverage(r,signal,rr) if policy else 1,anchor,target_anchor,r.close)
    return pd.DataFrame(trades, columns=["symbol","side","entry_time","exit_time","entry","exit","qty","pnl","gross_pnl","fees","funding","bars_held","reason","leverage","margin","requested_leverage"]),pd.Series(dict(equity),name="equity")

def summary(trades,eq,cash):
    wins=trades.loc[trades.pnl>0,"pnl"].sum()
    losses=-trades.loc[trades.pnl<0,"pnl"].sum()
    pf=wins/losses if losses else None
    cumulative=pd.concat([pd.Series([cash]),eq.reset_index(drop=True)],ignore_index=True)
    dd=(cumulative/cumulative.cummax()-1).min()
    return {"trades":len(trades),"start_cash":round(float(cash),2),"final_cash":round(float(eq.iloc[-1]),2),"net":round(float(eq.iloc[-1]-cash),2),
            "pf":round(float(pf),3) if pf is not None else None,
            "max_dd_pct":round(float(-100*dd),2),
            "win_pct":round(100*(trades.pnl>0).mean(),2) if len(trades) else None}

def walk_forward(data, configs, start_cash=1000, train_days=50, step_days=20):
    """Geçmiş pencereye göre aday seçer; yeterli kanıt yoksa işlem yapmaz.

    Her seçimin eğitim penceresi ileri pencere başlamadan biter. İzleyen
    20 günde parametreler değişmez. Dönem sonunda portföy düzlenir.
    """
    idx=next(iter(data.values())).index
    train_n=train_days*96
    step_n=step_days*96
    cash=start_cash
    rows=[]
    for begin in range(train_n,len(idx),step_n):
        train_idx=idx[begin-train_n:begin]
        test_idx=idx[begin:min(begin+step_n,len(idx))]
        if len(test_idx)<5*96: break
        train={s:d.loc[train_idx] for s,d in data.items()}
        scored=[]
        for cfg in configs:
            if cfg.name=="referans15m": continue
            t,e=simulate(train,cfg,start_cash,FEE,SLIP,FUNDING)
            normal=summary(t,e,start_cash)
            st,se=simulate(train,cfg,start_cash,2*FEE,2*SLIP,2*FUNDING)
            stress=summary(st,se,start_cash)
            # Düşük örneklem, masraf stresi veya negatif getiri adayını ele.
            if (normal["trades"]>=20 and stress["trades"]>=10 and
                (normal["pf"] or 0)>=1.15 and (stress["pf"] or 0)>=1.05 and
                normal["net"]>0 and stress["net"]>0 and normal["max_dd_pct"]<=10):
                scored.append((min(normal["pf"],stress["pf"]),cfg.name,cfg,normal,stress))
        before=cash
        rec=dict(train_start=train_idx[0],train_end=train_idx[-1],
                 forward_start=test_idx[0],forward_end=test_idx[-1],
                 start_cash=round(cash,2),qualified=len(scored))
        if not scored:
            rec.update(strategy="BEKLE",trades=0,net=0.0,final_cash=round(cash,2))
        else:
            _,_,cfg,norm,st=max(scored,key=lambda a:(a[0],a[1]))
            future={s:d.loc[test_idx] for s,d in data.items()}
            t,e=simulate(future,cfg,cash,FEE,SLIP,FUNDING)
            cash=float(e.iloc[-1])
            rec.update(strategy=cfg.name,trades=len(t),net=round(cash-before,2),
                       final_cash=round(cash,2),training_pf=norm["pf"],training_stress_pf=st["pf"])
        rows.append(rec)
    return pd.DataFrame(rows,columns=["train_start","train_end","forward_start","forward_end","start_cash","qualified","strategy","trades","net","final_cash","training_pf","training_stress_pf"])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--days",type=int,default=90)
    p.add_argument("--cash",type=float,default=None,help="small: 20, eski evrenler: 1000")
    p.add_argument("--universe",choices=["core","wide","small"],default="small",help="core: 3, wide: 7, small: 7 küçük altcoin")
    p.add_argument("--end",help="UTC kapanış tarihi, örn. 2026-11-20")
    p.add_argument("--output",default="results")
    p.add_argument("--cache",default="market_cache")
    p.add_argument("--candidates",nargs="+",help="Yalnızca seçili stratejileri araştır")
    p.add_argument("--all-strategies",action="store_true",help="Önceki keşif adaylarını da ekle")
    p.add_argument("--skip-walk-forward",action="store_true",help="İleriye dönük seçim testini atla")
    args=p.parse_args()
    if args.cash is None: args.cash=20 if args.universe=="small" else 1000
    if not 30<=args.days<=180 or args.cash<=0: p.error("En az 30 gün ve pozitif sermaye gerekli.")
    if args.universe=="small":
        from smallcoin_test import run_small
        run_small(args)
        return
    symbols=CORE_SYMBOLS if args.universe=="core" else WIDE_SYMBOLS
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
    with ThreadPoolExecutor(max_workers=5) as pool:
        data=dict(pool.map(get,symbols))
    # İlk 10 gün yalnız ısınma; sonraki veride ilk %70 geliştirme, son %30 dokunulmamış holdout.
    idx=data[symbols[0]].index[10*96:]
    split=idx[int(len(idx)*.7)]
    windows={"development":idx[idx<split],"holdout":idx[idx>=split],"continuous":idx}
    focus=("referans15m","trend_secici","v31_slow_channel","v32_teyit","v32_teyit_genislik")
    configs=[cfg for cfg in CONFIGS if (cfg.name in args.candidates if args.candidates else args.all_strategies or cfg.name in focus or cfg.name.startswith("v33_"))]
    if not configs: p.error("Geçerli strateji seçilmedi.")
    result=[]
    breakdown=[]
    exits=[]
    for cfg in configs:
        for regime,mult in (("normal",1),("stress",2)):
            for period,ix in windows.items():
                sub={s:x.loc[ix] for s,x in data.items()}
                trades,eq=simulate(sub,cfg,args.cash,FEE*mult,SLIP*mult,FUNDING*mult)
                label=f"{cfg.name}_{regime}_{period}"
                trades.to_csv(path/f"{label}_trades.csv",index=False)
                eq.to_csv(path/f"{label}_equity.csv")
                rec={"strategy":cfg.name,"universe":args.universe,"cost":regime,"period":period,**summary(trades,eq,args.cash)}
                result.append(rec)
                for (symbol,side),group in trades.groupby(["symbol","side"]):
                    gain=group.loc[group.pnl>0,"pnl"].sum()
                    loss=-group.loc[group.pnl<0,"pnl"].sum()
                    breakdown.append(dict(strategy=cfg.name,cost=regime,period=period,symbol=symbol,side=side,trades=len(group),net=round(float(group.pnl.sum()),2),pf=round(float(gain/loss),3) if loss else None))
                for reason,group in trades.groupby("reason"):
                    exits.append(dict(strategy=cfg.name,universe=args.universe,cost=regime,period=period,reason=reason,trades=len(group),
                        net=round(float(group.pnl.sum()),2),gross_pnl=round(float(group.gross_pnl.sum()),2),
                        fees=round(float(group.fees.sum()),2),funding=round(float(group.funding.sum()),2),
                        avg_bars=round(float(group.bars_held.mean()),1)))
                print(json.dumps(rec,ensure_ascii=False),flush=True)
    pd.DataFrame(result).to_csv(path/"summary.csv",index=False)
    pd.DataFrame(breakdown,columns=["strategy","cost","period","symbol","side","trades","net","pf"]).to_csv(path/"breakdown.csv",index=False)
    pd.DataFrame(exits,columns=["strategy","universe","cost","period","reason","trades","net","gross_pnl","fees","funding","avg_bars"]).to_csv(path/"exit_breakdown.csv",index=False)
    assessments=[]
    for cfg in configs:
        def find(cost,period): return next(r for r in result if r["strategy"]==cfg.name and r["cost"]==cost and r["period"]==period)
        dev,hold,stress=find("normal","development"),find("normal","holdout"),find("stress","holdout")
        criteria={"dev_pf":(dev["pf"] or 0)>=1.15,"holdout_pf":(hold["pf"] or 0)>=1.15,
                  "holdout_sample":hold["trades"]>=100,"stress_pf":(stress["pf"] or 0)>1,
                  "stress_sample":stress["trades"]>=50}
        assessments.append({"strategy":cfg.name,**criteria,"gate":"PASS" if all(criteria.values()) else "FAIL"})
    pd.DataFrame(assessments).to_csv(path/"research_gate.csv",index=False)
    # Android ekranında da okunabilen net sonuç özeti. Ayrı portföylerin neti toplanmaz.
    print(f"\n== KÂR / ZARAR | {args.universe} ({len(symbols)} parite) | bütün dönem (USDT) ==",flush=True)
    print(f"{'Strateji':23} {'İşlem':>6} {'Net':>10} {'2x maliyet':>12} {'Bakiye':>10} {'PF':>7}  {'Kriter':>7}",flush=True)
    for cfg in configs:
        n=next(r for r in result if r["strategy"]==cfg.name and r["cost"]=="normal" and r["period"]=="continuous")
        st=next(r for r in result if r["strategy"]==cfg.name and r["cost"]=="stress" and r["period"]=="continuous")
        gate=next(r["gate"] for r in assessments if r["strategy"]==cfg.name)
        pf="-" if n["pf"] is None else f'{n["pf"]:.3f}'
        print(f'{cfg.name:23} {n["trades"]:6d} {n["net"]:+10.2f} {st["net"]:+12.2f} {n["final_cash"]:10.2f} {pf:>7}  {gate:>7}',flush=True)
    if not args.skip_walk_forward:
        wf=walk_forward({s:x.loc[idx] for s,x in data.items()},configs,args.cash)
        wf.to_csv(path/"walk_forward.csv",index=False)
        if len(wf):
            print(json.dumps({"strategy":"walk_forward","period":"forward_only","trades":int(wf.trades.sum()),"start_cash":args.cash,"final_cash":float(wf.final_cash.iloc[-1]),"net":round(float(wf.final_cash.iloc[-1]-args.cash),2),"waiting_windows":int((wf.strategy=="BEKLE").sum())}),flush=True)
    if args.universe=="wide":
        from leverage_test import run_comparison
        print("\n== KALDIRAÇ LABORATUVARI | 20 USDT, EMİR YOK ==",flush=True)
        run_comparison({s:x.loc[idx] for s,x in data.items()},20,path/"leverage_20")
    (path/"metadata.json").write_text(json.dumps(dict(start=str(idx[0]),split=str(split),
        end=str(idx[-1]),symbols=symbols,universe=args.universe,fee=FEE,slip=SLIP,funding_assumption=FUNDING,
        note="Continuous tüm ısınma sonrası dönemi tek portföyde ölçer; development ve holdout ayrı portföylerdir. Holdout seçime göre yeniden ayarlanırsa artık bağımsız değildir; likidasyon, spread, emir defteri, lot adımı modellenmemiştir."),indent=2),encoding="utf-8")

if __name__=="__main__": main()
