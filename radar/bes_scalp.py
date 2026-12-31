"""Optional read-only paper candidate and historical replay."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import json,subprocess,time
import bes_burst_radar as burst
import paper4h as p

def run(rows,**kw):
    path=Path(__file__).resolve().parents[1]/'worker'/'replay.mjs'
    return json.loads(subprocess.run(['node',str(path)],input=json.dumps(dict(rows=rows,**kw),allow_nan=False),
                      text=True,capture_output=True,check=True,timeout=10).stdout)

def bars(s,end,n):
    d=burst.bars5(s,end,n)
    return [[int(idx.timestamp()*1000),x.open,x.high,x.low,x.close,x.turnover] for idx,x in d.iterrows()]

def live(s='SOLUSDT'):
    ts=int(time.time()//300)*300000
    data=bars(s,datetime.fromtimestamp(ts/1000,timezone.utc),49)
    y=p.req('tickers',symbol=s)[0]
    ask,bid=float(y['ask1Price']),float(y['bid1Price'])
    now=time.time()*1000
    if y['symbol']!=s or not (0<bid<=ask and float(y['turnover24h'])>=1e6 and 0<=now-int(y['ts'])<=60000 and 0<=now-ts<300000):
        raise ValueError('bayat fiyat')
    plan=run(data,t=ts,spread=2*(ask-bid)/(ask+bid),symbol='Bitget vadeli '+s)
    if plan and (time.time()*1000-ts>=300000):return None
    return plan

if __name__=='__main__':
    end=datetime.fromtimestamp(int(time.time()//300)*300,timezone.utc)
    rows=[]
    for i in range(8):
        rows=bars('SOLUSDT',end-timedelta(minutes=i*4500),900)+rows
        time.sleep(.4)
    print(json.dumps(dict(start=rows[0][0],end=rows[-1][0]+300000,**run(rows))))

def fresh(plan,s='SOLUSDT'):
    """Open candle only vetoes late entries. It cannot create a plan."""
    r=max(p.req('candles',symbol=s,interval='5m',type='MARKET',limit=2),key=lambda x:int(x[0]))
    y=p.req('tickers',symbol=s)[0]
    return untouched(plan,r,y,time.time()*1000,s)

def untouched(plan,r,y,now,s):
    e=plan['entry'];w=plan['atr']*.05
    ask,bid=float(y['ask1Price']),float(y['bid1Price'])
    h,l=float(r[2]),float(r[3])
    if not (0<=now-plan['t']<300000 and int(r[0])==plan['t'] and y['symbol']==s
            and 0<=now-int(y['ts'])<15000 and 0<l<=h and 0<bid<=ask and ask/bid<=1.001):return False
    long=plan['side']==1
    if long and max(h,ask)>=plan['tp'] or not long and min(l,bid)<=plan['tp']:return False
    above=long==(plan['kind']=='geri çekilme')
    return min(l,bid)>e+w if above else max(h,ask)<e-w

def notice(plan):
    fmt=lambda t:datetime.fromtimestamp(t/1000,timezone.utc).astimezone(timezone(timedelta(hours=3))).strftime('%d.%m %H:%M')
    e=plan['entry'];w=plan['atr']*.05
    side='LONG' if plan['side']==1 else 'SHORT'
    return (f"⚡ BES gir-çık adayı · Bitget vadeli SOLUSDT · {side}\n"
            f"{fmt(plan['t'])} TSİ · {plan['kind']} · ilk temas {e-w:.7g}–{e+w:.7g}\n"
            f"Stop {plan['stop']:.7g} · 1R {e+plan['side']*plan['atr']:.7g} · 2R {plan['tp']:.7g}\n"
            f"Giriş {fmt(plan['expires'])} TSİ’de iptal · en çok 30 dk. Geçtiyse kovalama.\n"
            "5/15 dk ve 1 saat uyumlu · hacim ≥1,4× · deneysel, test zararda.")
