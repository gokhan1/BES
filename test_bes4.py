import unittest
import numpy as np
import pandas as pd
from types import SimpleNamespace
from bes4 import build_features,plan,simulate,report
from bes4_data import SYMBOLS

RULE={"quantityMultiplier":"0.1","minOrderQty":"0.1","minOrderAmount":"5","maxLeverage":"25","tier_leverage":"25","tier_max":"5000","mmr":"0.01","takerFeeRate":"0.0006"}
def synthetic(n=24*90):
    idx=pd.date_range("2025-01-01",periods=n,freq="h",tz="UTC")
    c=100*np.exp(np.arange(n)*.0002)
    base=pd.DataFrame(dict(open=c*.9999,high=c*1.001,low=c*.999,close=c,volume=10000.,turnover=100000.),index=idx)
    ans={"BTCUSDT":base.copy()}
    for s in SYMBOLS:
        d=base.copy()
        for key in ("open","high","low","close"):d["mark_"+key]=d[key]
        d["index_close"]=d.close
        d["fund_event"]=0.;d["fund24"]=0.;d["oi_change"]=0.
        ans[s]=d
    return ans
class BES4Tests(unittest.TestCase):
    def test_no_future_leak(self):
        data=synthetic()
        a=build_features({s:d.iloc[:1801] for s,d in data.items()})
        b=build_features(data)
        for s in SYMBOLS:
            pd.testing.assert_frame_equal(a[s],b[s].iloc[:1801])
    def test_cost_and_minimum_gate(self):
        r=SimpleNamespace(atr=1.,swing_low=98.5,swing_high=101.5,fund24=0.,expect_1=.001,expect_m1=.02)
        self.assertEqual(plan(r,RULE,1,20,1,100)[1],"expected_cost")
        r.expect_1=.02
        self.assertEqual(plan(r,RULE,1,20,1,100)[1],"minimum_order")
        q,why=plan(r,RULE,1,1000,1,100)
        self.assertIsNone(why);self.assertLessEqual(q["qty"]*(q["dist"]+100*2*(.0006+.001)),5)
    def test_funding_and_mark_stop(self):
        d=synthetic(5)
        f={}
        for s in SYMBOLS:
            x=d[s].copy()
            x.loc[:,"open"]=100.;x.loc[:,"close"]=100.5
            x.loc[:,"high"]=101.;x.loc[:,"low"]=99.5
            for k in ("open","high","low","close"):x["mark_"+k]=x[k]
            x["direction"]=1 if s==SYMBOLS[0] else 0;x["strength"]=1.;x["atr"]=1.;x["ema20"]=100.
            x["turnover24"]=2_000_000.;x["basis"]=0.;x["swing_low"]=99.;x["swing_high"]=101.;x["expect_1"]=.02;x["expect_-1"]=.02
            f[s]=x
        x=f[SYMBOLS[0]]
        x.loc[x.index[2],"fund_event"]=.001
        x.loc[x.index[2],"mark_low"]=97 # market low alone remains > stop
        t,e,c=simulate(f,{s:RULE for s in SYMBOLS},x.index,1000)
        self.assertEqual(len(t),1);self.assertEqual(t.iloc[0].reason,"stop")
        self.assertGreater(t.iloc[0].funding,0)
        self.assertAlmostEqual(e.iloc[-1]-1000,t.pnl.sum(),places=6)
if __name__=="__main__":unittest.main()
