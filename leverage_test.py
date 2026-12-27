"""20 USDT kaldıraç karşılaştırması: yalnızca halka açık geçmiş mumlar."""
import argparse
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
from backtest import simulate, summary, FEE, SLIP, FUNDING, WIDE_SYMBOLS
from strategy import CONFIGS, features
from market import fetch, BAR
from leverage_research import LeveragePolicy

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--days",type=int,default=120)
    p.add_argument("--end")
    p.add_argument("--cash",type=float,default=20)
    p.add_argument("--cache",default="market_cache")
    p.add_argument("--output",default="leverage_results")
    a=p.parse_args()
    if not 30<=a.days<=180 or a.cash<=0: p.error("30-180 gün, pozitif sermaye")
    cache=Path(a.cache);cache.mkdir(exist_ok=True)
    out=Path(a.output);out.mkdir(exist_ok=True)
    end=int(pd.Timestamp(a.end,tz="UTC").timestamp()*1000)//BAR*BAR if a.end else int(time.time()*1000)//BAR*BAR
    def get(s):
        f=cache/f"{s}_{a.days}_{end}.csv"
        if f.exists(): d=pd.read_csv(f,index_col=0,parse_dates=True)
        else: d=fetch(s,a.days,end);d.to_csv(f)
        return s,features(d).iloc[10*96:]
    with ThreadPoolExecutor(max_workers=5) as pool: data=dict(pool.map(get,WIDE_SYMBOLS))
    run_comparison(data,a.cash,out)

def run_comparison(data,cash,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    cfg=next(c for c in CONFIGS if c.name=="v33_momentum_rank")
    rows=[]
    idx=next(iter(data.values())).index
    for period,ix in (("continuous",idx),("holdout",idx[int(len(idx)*.7):])):
        d={s:x.loc[ix] for s,x in data.items()}
        for cost,m in (("normal",1),("stress",2)):
            # 2% yalnızca daha yüksek riskli duyarlılık deneyi, canlı öneri değil.
            for risk in (.005,.02):
                for mode in ("fixed5","adaptive"):
                    policy=LeveragePolicy(mode,risk)
                    t,e=simulate(d,cfg,cash,m*FEE,m*SLIP,m*FUNDING,policy=policy)
                    label=f"{period}_{cost}_{risk}_{mode}"
                    t.to_csv(out/f"{label}_trades.csv",index=False)
                    e.to_csv(out/f"{label}_equity.csv")
                    rows.append(dict(period=period,cost=cost,risk_pct=100*risk,mode=mode,
                        **summary(t,e,cash),liquidations=int((t.reason=="liquidation_proxy").sum()),
                        requested=str(t.requested_leverage.value_counts().sort_index().to_dict()),
                        actual=str(t.leverage.value_counts().sort_index().to_dict()),
                        min_order_skips=policy.skips["minimum_emir"],unsafe_stop_skips=policy.skips["stop_tasfiye"]))
    result=pd.DataFrame(rows);result.to_csv(out/"leverage_summary.csv",index=False)
    print(result.to_string(index=False))
    print("NOT: Gerçek emir yok. Güncel lot/minimum, tahmini MMR %1, mark vekili ve funding kullanılır. 2% risk yalnızca duyarlılık deneyi.")
if __name__=="__main__":main()
