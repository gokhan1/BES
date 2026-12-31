import unittest,sys,subprocess,json,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from bes_stage import assess
from bes_live_radar import new_items
T=1800000000000
def sample():
    def rows(n,k):
        dt=k*60000
        return [[T//dt*dt+(i-n)*dt,100,101,99,100,100000] for i in range(n)]
    a={'m':rows(49,5),'h':rows(32,60),'d':rows(70,1440)}
    a['d'][0][2]=200
    for x in a['d'][-5:-1]:x[4]=101
    for x in a['h'][-1:]:x[4]=101
    a['m'][-1]=[a['m'][-1][0],100,103,99,102,200000]
    return a
class Stage(unittest.TestCase):
    def test_future(self):
        a=sample();before=assess(a,T)
        for d in a.values():d.append([T,100,9999,1,9000,1e9])
        self.assertEqual(assess(a,T),before)
    def test_missing(self):
        for k in 'mhd':
            a=sample();a[k].pop(-3)
            with self.assertRaises(ValueError):assess(a,T)
    def test_stale(self):
        with self.assertRaises(ValueError):assess(sample(),T+300000)
    def test_threshold(self):
        a=sample();v=assess(a,T)
        self.assertEqual(v['threshold'],101);self.assertTrue(v['base']);self.assertFalse(v['turn'])
        a['d'][-1][2]=a['d'][-1][4]=102
        self.assertTrue(assess(a,T)['turn'])
    def test_early(self):self.assertEqual(assess(sample(),T)['status'],'early')
    def test_late(self):
        a=sample();a['m'][-1][2]=a['m'][-1][4]=108
        self.assertEqual(assess(a,T)['status'],'late')
    def test_thin(self):
        a=sample()
        for x in a['h']:x[5]=1
        self.assertEqual(assess(a,T)['status'],'thin')
    def test_entry(self):
        r={'gate':{'results':[{'symbol':'T_USDT','status':'CANDIDATE','stage':assess(sample(),T)}]}}
        alerts=new_items(r,{},T/1000)
        self.assertIn('erken giriş adayı',alerts[0][1])
        self.assertEqual(new_items(r,{},T/1000+301),[])
        self.assertEqual(new_items(r,{alerts[0][0]:T/1000},T/1000+20),[])
    @unittest.skipUnless(shutil.which('node'),'Node gerekli')
    def test_parity(self):
        cases=[]
        for price in (98,100,101,102,104,108):
            for v in (100,180000,300000):
                a=sample();a['m'][-1][1:]=[99,max(100,price),97,price,v]
                cases.append(dict(raw=a,t=T))
        result=json.loads(subprocess.check_output(['node',str(Path(__file__).resolve().parents[1]/'worker/test.mjs'),'parity'],input=json.dumps(cases).encode()))
        self.assertEqual(result,[assess(**x) for x in cases])
