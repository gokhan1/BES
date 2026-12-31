import unittest,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
import bes_scalp as s
import bes_live_radar as radar

class Entry(unittest.TestCase):
    def setUp(self):
        self.t=int(time.time()//300)*300000
        self.p=dict(t=self.t,expires=self.t+600000,side=1,kind='kırılım',entry=100,atr=1,tp=102,stop=99)
    def test_veto(self):
        y=dict(symbol='SOLUSDT',ts=self.t,ask1Price=99.81,bid1Price=99.8)
        def ok(high,age=0):
            return s.untouched(self.p,[self.t,99,high,99],y,self.t+age,'SOLUSDT')
        self.assertTrue(ok(99.9))
        self.assertFalse(ok(99.96))
        self.assertFalse(ok(102))
        self.assertFalse(ok(99.9,16000))
    def test_send(self):
        with tempfile.TemporaryDirectory() as d, patch.object(radar,'gather',side_effect=lambda:{k:{} for k in ('bitget','gate','base','news')}), patch.object(s,'live',return_value=self.p), patch.object(s,'fresh',return_value=True) as f, patch.object(radar,'telegram_send',return_value=(True,'DELIVERED')) as send, patch.object(sys,'argv',['radar','--scalp','--send','--state',d+'/state','--out',d+'/report']):
            radar.main();radar.main()
            send.assert_called_once_with(s.notice(self.p))
            f.side_effect=[True,False]
            sys.argv[4]=d+'/state2'
            radar.main()
            self.assertEqual(send.call_count,1)
