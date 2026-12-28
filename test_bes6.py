"""Deterministic unit tests for research simulation; no network."""
import unittest
import numpy as np
import pandas as pd
from bes6 import *
from bes6_data import verify
class TestHybrid(unittest.TestCase):
    def data(self,n=512):
        idx=pd.date_range('2026-01-01',periods=n,freq='15min',tz='UTC')
        c=100+np.arange(n)*.02+np.sin(np.arange(n)/5)
        return pd.DataFrame(dict(open=c-.05,close=c,high=c+.2,low=c-.2,volume=10000,turnover=1000000),index=idx)
    def params(self):
        c=dict(symbol='ABC',engine='trend',side=1,score=1,atr=1.,signal_close=100.,raw_stop=98.5,range_target=None)
        rule=dict(takerFeeRate=.0006,maxLeverage=50,maxMarketOrderQty=100000,quantityMultiplier=.001,minOrderQty=.001,minOrderAmount=1)
        tier=dict(mmr=.005,leverage=50,maxTierValue=100000)
        return c,rule,tier
    def test_hour_no_partial(self):
        d=self.data();f=hour_features(d)
        i=4*60+1
        future=d.copy();future.iloc[i+1:,future.columns.get_loc('close')]*=3
        pd.testing.assert_frame_equal(f.iloc[:i+1],hour_features(future).iloc[:i+1])
        # At :15 and :30, same last complete hourly state.
        pd.testing.assert_series_equal(f.iloc[i],f.iloc[i+1],check_names=False)
    def test_future_independent_features(self):
        d=self.data();f=features(d)
        future=d.copy();future.iloc[400:,future.columns.get_loc('close')]*=2
        pd.testing.assert_frame_equal(f.iloc[:400],features(future).iloc[:400])
    def test_no_current_bar_donchian(self):
        d=self.data();f=features(d);self.assertAlmostEqual(f.high20.iloc[-1],d.high.iloc[-21:-1].max())
    def test_trend_reversal(self):
        t=pd.date_range('2026-01-01',periods=3,freq='15min',tz='UTC')
        f=pd.DataFrame(dict(price=[100]*3,liquidity=[1e7]*3,atr=[1]*3,adx=[30]*3,fast=[101]*3,slow=[99]*3,rsi=[5,15,20],high20=[105]*3,low20=[95]*3,volratio=[1]*3,lower=[95]*3,upper=[105]*3,mid=[100]*3,hist=[0]*3),index=t)
        ls,ss=engine_signals(f,pd.Series(0.,index=t))['trend']
        self.assertEqual(list(ls),[False,True,False]);self.assertFalse(ss.any())
    def test_breakout_not_all_indicators(self):
        t=pd.date_range('2026-01-01',periods=3,freq='15min',tz='UTC')
        f=pd.DataFrame(dict(price=[100,102,103],liquidity=[1e7]*3,atr=[1]*3,adx=[18]*3,fast=[99]*3,slow=[101]*3,rsi=[50]*3,high20=[101]*3,low20=[95]*3,volratio=[1,2,2],lower=[95]*3,upper=[105]*3,mid=[100]*3,hist=[0]*3),index=t)
        ls,ss=engine_signals(f,pd.Series(0.,index=t))['breakout']
        self.assertEqual(list(ls),[False,True,False]);self.assertFalse(ss.any())
    def test_range_reentry(self):
        t=pd.date_range('2026-01-01',periods=3,freq='15min',tz='UTC')
        f=pd.DataFrame(dict(price=[94,96,97],liquidity=[1e7]*3,atr=[1]*3,adx=[15]*3,fast=[100]*3,slow=[100]*3,rsi=[50]*3,high20=[105]*3,low20=[90]*3,volratio=[1]*3,lower=[95]*3,upper=[105]*3,mid=[100]*3,hist=[-.5,-.4,-.3]),index=t)
        ls,_=engine_signals(f,pd.Series(0.,index=t))['range']
        self.assertEqual(list(ls),[False,True,False])
    def test_risk_cap_invariant(self):
        c,r,t=self.params()
        p,_=plan(c,100,20,r,t,MODES[0]);q,_=plan(c,100,20,r,t,MODES[1])
        self.assertIsNotNone(p);self.assertAlmostEqual(p['notional'],q['notional']);self.assertEqual(q['lev'],5)
        risk=p['qty']*(p['risk_price']+p['entry']*(2*p['fee']+p['slip']))
        self.assertLessEqual(risk,.4+1e-9)
    def test_dynamic_lev_margin_bound(self):
        c,r,t=self.params();c.update(atr=.3,raw_stop=99.5)
        p,_=plan(c,100,100,r,t,MODES[1]);self.assertIsNotNone(p)
        self.assertGreater(p['lev'],5);self.assertLessEqual(p['margin'],5+1e-9)
        self.assertGreater(p['stop'],p['liq'])
    def test_min_order_rejected(self):
        c,r,t=self.params();r['minOrderAmount']=999
        self.assertEqual(plan(c,100,20,r,t,MODES[1])[1],'minimum_order')
    def test_stop_first(self):
        c,r,t=self.params();p,_=plan(c,100,20,r,t,MODES[0])
        m=[100,110,95,100];k=[100,110,95,100]
        self.assertEqual(exit_price(p,m,k)[1],'stop')
    def test_liquidation_priority(self):
        c,r,t=self.params();p,_=plan(c,100,20,r,t,MODES[0])
        self.assertEqual(exit_price(p,[100,120,60,100],[100,120,60,100])[1],'liquidation_proxy')
    def test_trailing_monotonic(self):
        c,r,t=self.params();p,_=plan(c,100,20,r,t,MODES[0]);old=p['stop']
        trail(p,[100,104,100,103]);raised=p['stop'];self.assertGreater(raised,old)
        trail(p,[101,102,100,101]);self.assertEqual(p['stop'],raised)
    def test_range_target_must_cover_cost(self):
        c,r,t=self.params();c.update(engine='range',range_target=100.1)
        self.assertEqual(plan(c,100,20,r,t,MODES[0])[1],'range_reward')
    def test_data_gap(self):
        d=self.data(40);start=int(d.index[0].timestamp()*1000);end=start+40*Q
        verify(d,start,end)
        with self.assertRaises(ValueError):verify(d.drop(d.index[2]),start,end)
if __name__=='__main__':unittest.main()
