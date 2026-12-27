import unittest
from types import SimpleNamespace
from leverage_research import LeveragePolicy, liquidation_price

class LeverageTests(unittest.TestCase):
    def test_strength_bounds(self):
        p=LeveragePolicy("adaptive",.005)
        weak=SimpleNamespace(adx=15,confirmed_strength=.1,mom7=.01,trend4_direction=1)
        strong=SimpleNamespace(adx=30,confirmed_strength=.4,mom7=.1,trend4_direction=1)
        self.assertEqual(p.signal_leverage(weak,1,{"a":weak,"b":SimpleNamespace(trend4_direction=-1)}),5)
        self.assertEqual(p.signal_leverage(strong,1,{"a":strong,"b":strong}),25)
    def test_same_risk_same_notional(self):
        p=LeveragePolicy("adaptive",.005,min_orders=False)
        a=p.plan("BTCUSDT",1,100,1,1000,0,5,.0006,.0005,.0001)
        b=p.plan("BTCUSDT",1,100,1,1000,0,25,.0006,.0005,.0001)
        self.assertEqual(a[0],b[0])
        self.assertEqual(b[1],25)
        self.assertLess(b[2],a[2])
    def test_wide_stop_reduces_leverage(self):
        p=LeveragePolicy("adaptive",.02,min_orders=False)
        q=p.plan("BTCUSDT",1,100,5,20,0,25,.0006,.0005,.0001)
        self.assertLess(q[1],25)
        self.assertIsNone(p.plan("BTCUSDT",1,100,25,20,0,25,.0006,.0005,.0001))
    def test_min_order_never_rounded_up(self):
        p=LeveragePolicy("adaptive",.005)
        self.assertIsNone(p.plan("BTCUSDT",1,50000,1500,20,0,25,.0006,.0005,.0001))
        self.assertEqual(p.skips["minimum_emir"],1)
    def test_liquidation_moves_with_funding(self):
        p=dict(side=1,entry=100,qty=1,margin=4,funding=0)
        a=liquidation_price(p,.0006)
        p["funding"]=.5
        self.assertGreater(liquidation_price(p,.0006),a)

if __name__=="__main__": unittest.main()
