"""BES 3.5 research runner, no orders."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import time
import pandas as pd
from market import fetch,BAR
from strategy import CONFIGS
from backtest import simulate, summary,FEE,FUNDING
from leverage_research import LeveragePolicy
from smallcoin_research import SMALL_SYMBOLS, SMALL_CONFIGS, small_features,SNAPSHOT

def run_small(args):
    path=Path(args.output);path.mkdir(exist_ok=True)
    cache=Path(args.cache);cache.mkdir(exist_ok=True)
    end=int(pd.Timestamp(args.end,tz="UTC").timestamp()*1000)//BAR*BAR if args.end else int(time.time()*1000)//BAR*BAR
    def get(s):
        f=cache/f"{s}_{args.days}_{end}.csv"
        if f.exists():raw=pd.read_csv(f,index_col=0,parse_dates=True)
        else:raw=fetch(s,args.days,end);raw.to_csv(f)
        return s,small_features(raw).iloc[10*96:]
    with ThreadPoolExecutor(max_workers=7) as pool:data=dict(pool.map(get,SMALL_SYMBOLS))
    # Başlangıç sabit 20 USDT. Önceki wide stratejisi aynı evrende kontrol.
    cash=args.cash
    configs=[next(c for c in CONFIGS if c.name=="v33_momentum_rank"),*SMALL_CONFIGS]
    if args.candidates: configs=[c for c in configs if c.name in args.candidates]
    if not configs: raise ValueError("Geçerli küçük parite stratejisi seçilmedi")
    idx=next(iter(data.values())).index
    split=idx[int(len(idx)*.7)]
    rows=[]
    for period,ix in (("development",idx[idx<split]),("holdout",idx[idx>=split]),("continuous",idx)):
        sub={s:d.loc[ix] for s,d in data.items()}
        for cfg in configs:
            for cost,m in (("normal",1),("stress",2)):
                # Daha yüksek kayma: küçük parite varsayımı %0,10/yan.
                for risk in (.005,.02):
                    for mode in ("fixed5","adaptive"):
                        p=LeveragePolicy(mode,risk)
                        trades,eq=simulate(sub,cfg,cash,m*FEE,m*.001,m*FUNDING,policy=p)
                        row=dict(strategy=cfg.name,period=period,cost=cost,risk_pct=risk*100,mode=mode,**summary(trades,eq,cash),
                                 liquidations=int((trades.reason=="liquidation_proxy").sum()),
                                 skipped_min=p.skips["minimum_emir"],
                                 actual_leverage=str(trades.leverage.value_counts().sort_index().to_dict()))
                        rows.append(row)
                        label=f"{cfg.name}_{period}_{cost}_{risk}_{mode}"
                        trades.to_csv(path/f"{label}_trades.csv",index=False)
                        eq.to_csv(path/f"{label}_equity.csv")
    r=pd.DataFrame(rows)
    r.to_csv(path/"small_summary.csv",index=False)
    pd.DataFrame([dict(symbol=s,volume=v,spread_pct=sp) for s,(v,sp) in SNAPSHOT.items()]).to_csv(path/"universe_snapshot.csv",index=False)
    print(f"\n== BES 3.5 KÜÇÜK ALTCOIN | {cash:g} USDT | {args.days} gün | GERÇEK EMİR YOK ==")
    cols=["strategy","risk_pct","mode","trades","net","final_cash","pf","max_dd_pct","liquidations"]
    for cost in ("normal","stress"):
        print(f"\nBÜTÜN DÖNEM / {cost}")
        print(r[(r.period=="continuous")&(r.cost==cost)][cols].to_string(index=False))
    print("\nSON %30 / NORMAL VE STRES (ayrı portföyler)")
    print(r[r.period=="holdout"][cols[:3]+["cost"]+cols[3:]].to_string(index=False))
    gates=[]
    for (st,risk,mode),group in r.groupby(["strategy","risk_pct","mode"]):
        def pick(period,cost):return group[(group.period==period)&(group.cost==cost)].iloc[0]
        d,h,x=pick("development","normal"),pick("holdout","normal"),pick("holdout","stress")
        passed=bool(d.pf>=1.15 and h.pf>=1.15 and x.pf>1 and h.trades>=100 and x.trades>=50 and x.liquidations==0)
        gates.append(dict(strategy=st,risk_pct=risk,mode=mode,gate="PASS" if passed else "FAIL"))
    pd.DataFrame(gates).to_csv(path/"small_research_gate.csv",index=False)
    print(pd.DataFrame(gates).to_string(index=False))
    print(f"Veri: {idx[0]} - {idx[-1]}, bölünme: {split}.  Güncel sözleşme lot, funding aralığı ve kaldıraç limitleri geçmişe uygulanır. Geçmiş spread/mark/funding yoktur; sonuç yaklaşık.")
