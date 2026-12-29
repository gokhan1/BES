import unittest
from unittest.mock import patch
from datetime import datetime,timezone
from pathlib import Path
import sys,os,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
import pandas as pd,numpy as np
from bes_pattern_engine import aggregate,analyze
from bes_live_radar import new_items,telegram_send,clean
from bes_news import classify,item
from bes_exit_context import context
from bes_base_radar import signal
class RadarTest(unittest.TestCase):
 def synthetic(self,n=1600):
    idx=pd.date_range('2026-12-01',periods=n,freq='5min',tz='UTC')
    c=1+np.arange(n)*.00002+.005*np.sin(np.arange(n)/8)
    return pd.DataFrame(dict(open=c,close=c,high=c+.002,low=c-.002,volume=np.full(n,1000),turnover=np.full(n,9000)),index=idx)
 def test_causal(self):
    d=self.synthetic();f,*_=analyze(d,d);g,*_=analyze(d.iloc[:1301],d.iloc[:1301]);pd.testing.assert_frame_equal(f.iloc[:1301],g)
 def test_closed(self):
    d=self.synthetic(101)
    for tf in ['15min','1h','4h']:
       self.assertTrue((aggregate(d,tf).index<=d.index[-1]+pd.Timedelta(minutes=5)).all())
 def test_news_dedup(self):
    r={'news':{'items':[dict(id='a',category='Proje',source='test',title='mainnet',url='https://example.com',published='2026-12-29T12:00:00+00:00')]}}
    a=new_items(r,{},1e9);self.assertEqual(len(a),1)
    self.assertEqual(new_items(r,{a[0][0]:1e9},1e9+60),[])
 def test_filter(self):
    self.assertEqual(classify('Token upgrade'),'Proje / protokol');self.assertIsNone(classify('Stock futures dividend'))
    self.assertIsNone(item('x',1,'Token upgrade','http://example.com',1e9))
 def test_no_secret(self):
    with patch.dict(os.environ,{},clear=True):self.assertEqual(telegram_send('test'),(False,'MISSING_SECRETS'))
 def test_nan(self):
    self.assertEqual(clean({'a':float('nan'),'b':np.int64(3)}),{'a':None,'b':3})
 def test_weekly_missing(self):
    d=self.synthetic();w=aggregate(d,'4h').iloc[:10];res=context(w,1.,'1W')
    self.assertIn('EMA200',res['missing']);self.assertIsNone(res['ema']['50'])
 def test_base(self):
    d=self.synthetic(100);self.assertIn(signal(d)['status'],('BASE_WATCH','NO_BASE'))
if __name__=='__main__':unittest.main()
