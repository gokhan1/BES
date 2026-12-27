import unittest
import numpy as np
import pandas as pd
from backtest import simulate, summary, walk_forward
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
        not_hour=(a.index+pd.Timedelta(minutes=15)).minute!=0
        self.assertTrue((a.loc[not_hour,["hour_pullback","hour_breakout"]]==0).all().all())
        end=a.index+pd.Timedelta(minutes=15)
        not_four=(end.minute!=0)|(end.hour%4!=0)
        self.assertTrue((a.loc[not_four,["slow_channel","slow_momentum","quality_channel","confirmed_channel","squeeze_channel"]]==0).all().all())

    def test_trend_reversal_exits_next_open(self):
        d=sample()
        d.loc[d.index[1:],"low"]=109.9
        d.loc[d.index[1:],"high"]=111.5
        d["trend"]=[1,0,0,0]
        d["trend_direction"]=[1,-1,-1,-1]
        c=Config("flip",True,2,3,0,0,trend_exit=True)
        t,_=simulate({"A":d},c,fee=0,slip=0,funding=0)
        self.assertEqual(t.iloc[0].reason,"trend_flip")
        self.assertEqual(t.iloc[0].exit_time,d.index[2])
        self.assertEqual(t.iloc[0].exit,d.open.iloc[2])

    def test_cooldown_blocks_immediate_reentry(self):
        d=sample();d["ref"]=[1,1,1,1]
        c=Config("cooldown",False,1.5,2,0,0,cooldown_bars=4)
        t,_=simulate({"A":d},c,fee=0,slip=0,funding=0)
        self.assertEqual(len(t),1)

    def test_false_breakout_exits_next_open(self):
        d=sample()
        d.loc[d.index[1:],"low"]=109.0
        d.loc[d.index[1:],"high"]=111.5
        d.loc[d.index[1],"close"]=109.5
        d["trend"]=[1,0,0,0]
        d["level"]=[110.0]*4
        d["at_4h"]=[True,True,False,False]
        c=Config("reentry",True,2.5,4,0,0,level_source="level",exit_reentry=True)
        t,_=simulate({"A":d},c,fee=0,slip=0,funding=0)
        self.assertEqual(t.iloc[0].reason,"false_breakout")
        self.assertEqual(t.iloc[0].exit_time,d.index[2])
        self.assertEqual(t.iloc[0].exit,d.open.iloc[2])

    def test_breadth_requires_two_aligned(self):
        d=sample()
        d["trend"]=[1,0,0,0];d["trend4_direction"]=1
        other=d.copy();other["trend"]=0;other["trend4_direction"]=-1
        c=Config("breadth",True,2,4,0,0,breadth_min=2,max_positions=1)
        t,_=simulate({"A":d,"B":other},c,fee=0,slip=0,funding=0)
        self.assertEqual(len(t),0)
        other["trend4_direction"]=1
        t,_=simulate({"A":d,"B":other},c,fee=0,slip=0,funding=0)
        self.assertEqual(len(t),1)

    def test_fractional_breadth_scales_to_universe(self):
        a=sample();a["trend"]=[1,0,0,0];a["trend4_direction"]=1
        data={"A":a}
        for k in range(6):
            d=a.copy();d["trend"]=0;d["trend4_direction"]=1 if k<3 else -1
            data[str(k)]=d
        c=Config("fraction",True,2,4,0,0,breadth_fraction=2/3,max_positions=1)
        t,_=simulate(data,c,fee=0,slip=0,funding=0)
        self.assertEqual(len(t),0)  # 4 of 7 is below 2/3
        data["3"]["trend4_direction"]=1
        t,_=simulate(data,c,fee=0,slip=0,funding=0)
        self.assertEqual(len(t),1)

    def test_benchmark_regime_filter(self):
        a=sample();a["trend"]=[1,0,0,0];a["trend4_direction"]=1;a["mom7"]=.02
        btc=a.copy();btc["trend"]=0;btc["trend4_direction"]=-1;btc["mom7"]=-.02
        c=Config("btc",True,2,4,0,0,benchmark_filter=True)
        t,_=simulate({"ALT":a,"BTCUSDT":btc},c,fee=0,slip=0,funding=0)
        self.assertEqual(len(t),0)
        btc["trend4_direction"]=1;btc["mom7"]=.01
        t,_=simulate({"ALT":a,"BTCUSDT":btc},c,fee=0,slip=0,funding=0)
        self.assertEqual(len(t),1)

    def test_cross_sectional_rank(self):
        a=sample();a["trend"]=[1,0,0,0];a["mom7"]=.01
        others={}
        for k in range(6):
            d=a.copy();d["trend"]=0;d["mom7"]=.02+k*.01;others[str(k)]=d
        c=Config("mom_rank",True,2,4,0,0,momentum_rank=True)
        t,_=simulate({"A":a,**others},c,fee=0,slip=0,funding=0)
        self.assertEqual(len(t),0)
        a["mom7"]=.1
        t,_=simulate({"A":a,**others},c,fee=0,slip=0,funding=0)
        self.assertEqual(len(t),1)

    def test_direction_filter(self):
        d=sample()
        c=Config("short_only",False,1.5,2,0,0,allowed_side=-1)
        t,_=simulate({"A":d},c,fee=0,slip=0,funding=0)
        self.assertEqual(len(t),0)
        d["ref"]=[-1,0,0,0]
        t,_=simulate({"A":d},c,fee=0,slip=0,funding=0)
        self.assertEqual(t.iloc[0].side,"short")

    def test_no_fixed_target_variant(self):
        d=sample()
        d.loc[d.index[1:],"low"]=109.9
        d.loc[d.index[1:],"high"]=111.5
        c=Config("no_target",False,2.5,0,0,0,chandelier_atr=3)
        t,_=simulate({"A":d},c,fee=0,slip=0,funding=0)
        self.assertEqual(t.iloc[0].reason,"end")

    def test_walk_forward_waits_without_evidence(self):
        idx=pd.date_range("2025-01-01",periods=7*96,freq="15min",tz="UTC")
        d=pd.DataFrame(dict(open=100,high=101,low=99,close=100,atr=1,
                            ref=0,trend=0,adx=30),index=idx,dtype=float)
        wf=walk_forward({"A":d},[CFG],1000,train_days=2,step_days=5)
        self.assertEqual(len(wf),1)
        self.assertEqual(wf.iloc[0].strategy,"BEKLE")
        self.assertEqual(wf.iloc[0].final_cash,1000)
        self.assertLess(wf.iloc[0].train_end,wf.iloc[0].forward_start)

    def test_empty_pf(self):
        d=sample();d["ref"]=0
        t,e=simulate({"A":d},CFG)
        self.assertEqual(summary(t,e,1000)["trades"],0)
        self.assertIsNone(summary(t,e,1000)["pf"])

if __name__=="__main__":unittest.main()
