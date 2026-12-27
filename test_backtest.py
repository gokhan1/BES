import unittest
import numpy as np
import pandas as pd
from backtest import simulate, summary
from strategy import Config, features

CFG=Config("unit",False,1.5,2,0,0)
def sample():
    idx=pd.date_range("2025-01-01",periods=4,freq="15min",tz="UTC")
    return pd.DataFrame(dict(open=[100,110,110,110],high=[101,130,112,112],
        low=[99,90,109,109],close=[100,110,111,111],atr=[1]*4,
        ref=[1,0,0,0],trend=[0]*4,adx=[30]*4),index=idx,dtype=float)

class Tests(unittest.TestCase):
    def test_next_open_and_ambiguous_stop(self):
        d=sample()
        trades,eq=simulate({"A":d},CFG,fee=0,slip=0,funding=0)
        self.assertEqual(len(trades),1)
        r=trades.iloc[0]
        self.assertEqual(r.entry,110)
        self.assertEqual(r.entry_time,d.index[1])
        self.assertEqual(r.reason,"stop")
        self.assertEqual(r.exit,108.5)
        self.assertAlmostEqual(r.pnl,-5)
        self.assertAlmostEqual(eq.iloc[-1],995)

    def test_terminal_position_closed_and_costs(self):
        d=sample()
        d.loc[d.index[1:],"low"]=109.9
        d.loc[d.index[1:],"high"]=111.5
        trades,eq=simulate({"A":d},CFG,fee=.001,slip=.001,funding=0)
        self.assertEqual(trades.iloc[0].reason,"end")
        self.assertAlmostEqual(eq.iloc[-1]-1000,trades.pnl.sum(),places=7)

    def test_short_symmetry(self):
        d=sample()
        d["ref"]=[-1,0,0,0]
        trades,eq=simulate({"A":d},CFG,fee=0,slip=0,funding=0)
        self.assertEqual(trades.iloc[0].reason,"stop")
        self.assertEqual(trades.iloc[0].exit,111.5)

    def test_shared_portfolio_cap(self):
        d=sample()
        d.loc[d.index[1:],"low"]=109.9
        d.loc[d.index[1:],"high"]=111.5
        trades,_=simulate({"A":d,"B":d,"C":d},CFG,fee=0,slip=0,funding=0)
        self.assertLessEqual(len(trades),2)
        self.assertLessEqual((trades.entry*trades.qty).sum(),1000+1e-6)

    def test_features_no_future_leak(self):
        idx=pd.date_range("2025-01-01",periods=1200,freq="15min",tz="UTC")
        rng=np.random.default_rng(14)
        c=100+np.cumsum(rng.normal(0,.3,len(idx)))
        d=pd.DataFrame({"open":c,"high":c+.3,"low":c-.3,"close":c,"volume":100+np.arange(len(c))%15},index=idx)
        a=features(d.iloc[:1013]); b=features(d).iloc[:1013]
        pd.testing.assert_frame_equal(a,b)

    def test_empty_pf(self):
        d=sample();d["ref"]=0
        t,e=simulate({"A":d},CFG)
        self.assertEqual(summary(t,e,1000)["trades"],0)
        self.assertIsNone(summary(t,e,1000)["pf"])

if __name__=="__main__":unittest.main()
