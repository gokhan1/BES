import unittest
from types import SimpleNamespace
import pandas as pd,numpy as np
from bes5 import Mode,max_safe_leverage,position_plan,calc_exit,candidate_pool,simulate,MODES
RULE=dict(maxLeverage='50',takerFeeRate='.0006',maxMarketOrderQty='50000',quantityMultiplier='.1',minOrderQty='.1',minOrderAmount='5')
TIER=dict(leverage='50',mmr='.005',maxTierValue='10000')
BASE=dict(side=1,symbol='TESTUSDT',score=1,raw_stop=99.2,atr=.5,signal_close=100)
class Plan(unittest.TestCase):
    def test_exchange_cap(self):
        r=RULE|dict(maxLeverage='20')
        p,e=position_plan(BASE,100,20,r,TIER,MODES[1])
        self.assertIsNone(e);self.assertLessEqual(p['lev'],20)
        self.assertLessEqual(p['margin'],5)
    def test_50x_when_allowed(self):
        p,e=position_plan(BASE,100,20,RULE,TIER,MODES[1])
        self.assertIsNone(e);self.assertEqual(p['lev'],50)
    def test_maintenance(self):
        self.assertLess(max_safe_leverage(50,.025,.01,.0006,.001),30)
    def test_distance(self):
        self.assertLess(max_safe_leverage(50,.005,.03,.0006,.001),50)
    def test_risk_cap(self):
        p,e=position_plan(BASE,100,20,RULE|dict(quantityMultiplier='.001',minOrderQty='.001'),TIER,MODES[2])
        self.assertIsNone(e)
        loss=p['qty']*(p['entry']-p['stop'])+p['notional']*(2*p['fee']+p['slip'])
        self.assertLessEqual(loss,.4+1e-9)
    def test_gap(self):
        self.assertEqual(position_plan(BASE,101,20,RULE,TIER,MODES[1])[1],'gap')
    def test_invalid_structure(self):
        self.assertEqual(position_plan(BASE|dict(raw_stop=101),100,20,RULE,TIER,MODES[1])[1],'structure')
    def test_minimum(self):
        self.assertEqual(position_plan(BASE,100,2,RULE|dict(minOrderAmount='1000'),TIER,MODES[2])[1],'minimum_order')
    def test_worst_same_bar(self):
        p=dict(side=1,entry=100,stop=99,liq=98,target=102,slip=.001)
        m=SimpleNamespace(open=100,low=97,high=103)
        self.assertEqual(calc_exit(p,m,m)[1],'liquidation_proxy')
        k=SimpleNamespace(low=98.5,high=103)
        self.assertEqual(calc_exit(p,m,k)[1],'stop')
    def test_short_target(self):
        p=dict(side=-1,entry=100,stop=101,liq=102,target=98,slip=.001)
        m=SimpleNamespace(open=100,low=97,high=100.5)
        self.assertEqual(calc_exit(p,m,m)[1],'target')
    def test_prefix_no_future(self):
        rng=np.random.default_rng(19)
        idx=pd.date_range('2026-12-01',periods=350,freq='15min',tz='UTC')
        def gen():
            close=100*np.exp(np.cumsum(rng.normal(0,.005,len(idx))))
            return pd.DataFrame(dict(open=close/1.0002,high=close*1.002,low=close*.998,close=close,volume=10000,turnover=rng.uniform(30000,80000,len(idx))),index=idx)
        valid={s:(gen(),None,None,None) for s in ('BTCUSDT','AUSDT','BUSDT','CUSDT','DUSDT')}
        full=candidate_pool(valid);prefix=candidate_pool({s:(v[0].iloc[:280],None,None,None) for s,v in valid.items()})
        self.assertEqual({t:x for t,x in full.items() if t<=idx[280]},prefix)
if __name__=='__main__':unittest.main()
