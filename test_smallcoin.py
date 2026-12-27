import unittest
from dataclasses import replace
import numpy as np
import pandas as pd
from strategy import Config
from smallcoin_research import small_features,SMALL_CONFIGS
from backtest import simulate
from leverage_research import LeveragePolicy

class SmallTests(unittest.TestCase):
    def test_no_future_data(self):
        idx=pd.date_range("2026-01-01",periods=1800,freq="15min",tz="UTC")
        rng=np.random.default_rng(123)
        c=100+np.cumsum(rng.normal(0,.6,len(idx)))
        d=pd.DataFrame({"open":c,"high":c+.5,"low":c-.5,"close":c,"volume":1000+rng.random(len(c))*100},index=idx)
        a=small_features(d.iloc[:1519]); b=small_features(d).iloc[:1519]
        pd.testing.assert_frame_equal(a,b)
        for cfg in SMALL_CONFIGS:
            self.assertTrue(a.loc[a[cfg.setup]!=0,cfg.stop_source].notna().all())
    def test_structural_stop_and_gap(self):
        idx=pd.date_range("2026-01-01",periods=4,freq="15min",tz="UTC")
        d=pd.DataFrame(dict(open=[100,100,100,100],high=[101,100.4,101,101],
                            low=[99,98,99,99],close=[100,100,100,100],
                            atr=[1]*4,ref=[1,0,0,0],anchor=[98.5,0,0,0]),index=idx)
        cfg=Config("unit",False,1,2,0,0,stop_source="anchor",max_stop_atr=3)
        t,_=simulate({"A":d},cfg,fee=0,slip=0,funding=0)
        self.assertEqual(t.iloc[0].exit,98.5)
        d.loc[idx[1],"open"]=101
        t,_=simulate({"A":d},cfg,fee=0,slip=0,funding=0)
        self.assertEqual(len(t),0)
    def test_contract_leverage_cap(self):
        p=LeveragePolicy("adaptive",.02,min_orders=False)
        self.assertLessEqual(p.plan("HOMEUSDT",1,1,.01,20,0,25,.0006,.0005,.0001,48)[1],20)
if __name__=="__main__":unittest.main()
