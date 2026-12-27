"""Public Bitget data, no authentication or orders. BES 4.0."""
import json,time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
import numpy as np

HOUR=3600000
DAY=24*HOUR
SYMBOLS=("BIGTIMEUSDT","MOVEUSDT","HOMEUSDT","INITUSDT","STRKUSDT","CATIUSDT","MEUSDT")
BASE="https://api.bitget.com/api/v3/market/"
CATEGORY="USDT-FUTURES"

def request(endpoint,**params):
    for i in range(4):
        try:
            with urlopen(BASE+endpoint+"?"+urlencode(params),timeout=25) as r:
                x=json.load(r)
            if x.get("code")!="00000": raise RuntimeError(x.get("msg"))
            return x["data"]
        except Exception:
            if i==3:raise
            time.sleep(1.5**i)

def candles(symbol,kind,start,end):
    rows={};cursor=end
    # v3 current candles, up to 1000 per page; for older portions history endpoint.
    while cursor>start:
        try:
            data=request("candles",category=CATEGORY,symbol=symbol,interval="1H",type=kind,endTime=cursor-1,limit=1000)
        except Exception:
            data=[]
        if not data:
            data=request("history-candles",category=CATEGORY,symbol=symbol,interval="1H",type=kind,endTime=cursor,limit=100)
        if not data:raise RuntimeError(f"{symbol} {kind}: boş mumlar")
        lo=min(int(x[0]) for x in data)
        if lo>=cursor:raise RuntimeError(f"{symbol} {kind}: sayfalama ilerlemiyor")
        for x in data:
            ts=int(x[0])
            if start<=ts<end and ts+HOUR<=end:rows[ts]=[float(y) for y in x[1:7]]
        cursor=lo
        time.sleep(.12)
    d=pd.DataFrame.from_dict(rows,orient="index",columns=["open","high","low","close","volume","turnover"]).sort_index()
    d.index=pd.to_datetime(d.index,unit="ms",utc=True)
    expected=pd.date_range(pd.to_datetime(start,unit="ms",utc=True),periods=(end-start)//HOUR,freq="h")
    if not d.index.equals(expected):raise RuntimeError(f"{symbol} {kind}: eksik mum {len(d)}/{len(expected)}")
    if not ((d.low>0)&(d.high>=d[["low","open","close"]].max(axis=1))&(d.low<=d[["open","close"]].min(axis=1))).all():raise RuntimeError("Geçersiz OHLC")
    return d

def funding(symbol,start,end):
    rates={}
    for cursor in range(1,100):
        x=request("history-fund-rate",category=CATEGORY,symbol=symbol,limit=100,cursor=cursor)["resultList"]
        if not x:break
        for row in x:
            ts=int(row["fundingRateTimestamp"])
            if ts<end:rates[ts]=float(row["fundingRate"])
        if min(int(r["fundingRateTimestamp"]) for r in x)<=start:break
        time.sleep(.12)
    if not rates or min(rates)>start:raise RuntimeError(f"{symbol}: funding geçmişi eksik")
    s=pd.Series(rates,dtype=float).sort_index()
    s.index=pd.to_datetime(s.index,unit="ms",utc=True)
    # Settlement can vary from 1 to 8 hours; fail on extended gaps (not zero-fill unknown).
    s=s.loc[s.index>=pd.to_datetime(start-DAY,unit="ms",utc=True)]
    if s.index.to_series().diff().dropna().max()>pd.Timedelta(hours=8) or pd.to_datetime(end,unit="ms",utc=True)-s.index[-1]>pd.Timedelta(hours=8):
        raise RuntimeError(f"{symbol}: funding zaman serisinde boşluk")
    return s

def oi(symbol):
    r=request("open-interest-history",symbol=symbol,period="1d")["list"]
    s=pd.Series({int(x["timestamp"]):float(x["openInterest"]) for x in r},dtype=float).sort_index()
    s.index=pd.to_datetime(s.index,unit="ms",utc=True)
    if len(s)<28 or (s<=0).any() or s.index.to_series().diff().dropna().ne(pd.Timedelta(days=1)).any():
        raise RuntimeError(f"{symbol}: günlük açık pozisyon verisi eksik")
    return s

def load_all(cache,days,end):
    p=Path(cache);p.mkdir(parents=True,exist_ok=True)
    start=end-days*DAY
    warm=start-70*DAY
    instruments=p/"instruments.json"
    if instruments.exists(): rules=json.loads(instruments.read_text())
    else:
        data=request("instruments",category=CATEGORY)
        rules={x["symbol"]:x for x in data if x["symbol"] in SYMBOLS}
        if not all(s in rules and rules[s]["status"]=="online" and rules[s]["type"]=="perpetual" for s in SYMBOLS):
            raise RuntimeError("Araştırma evreninde kapalı/uygunsuz sözleşme")
        instruments.write_text(json.dumps(rules))
    tiers=p/"tiers.json"
    if tiers.exists(): first=json.loads(tiers.read_text())
    else:
        def tier(s):
            xs=request("position-tier",category=CATEGORY,symbol=s)
            row=next(x for x in xs if x["tier"]=="1")
            return s,row
        with ThreadPoolExecutor(max_workers=4) as pool:first=dict(pool.map(tier,SYMBOLS))
        tiers.write_text(json.dumps(first))
    for s,x in first.items():
        rules[s]["mmr"]=x["mmr"]
        rules[s]["tier_max"]=x["maxTierValue"]
        rules[s]["tier_leverage"]=x["leverage"]
    def get(s):
        f=p/f"{s}_{days}_{end}.csv"
        if f.exists():return s,pd.read_csv(f,index_col=0,parse_dates=True)
        m=candles(s,"market",warm,end)
        if s=="BTCUSDT":m.to_csv(f);return s,m
        mark=candles(s,"mark",start-DAY,end).add_prefix("mark_")
        index=candles(s,"index",start-DAY,end).add_prefix("index_")
        fm=funding(s,start-3*DAY,end)
        interest=oi(s)
        d=m.join(mark).join(index)
        # Exact payments at hourly settlement. Only observed completed settlements
        # may inform entry; current bar's event becomes a feature after bar close.
        if not all(t.minute==0 and t.second==0 for t in fm.index):raise RuntimeError("Funding saat hizası desteklenmiyor")
        d["fund_event"]=fm.reindex(d.index,fill_value=0.)
        # No estimated past rates: last observed rolling 24h fees, signed.
        d["fund24"]=d.fund_event.rolling(24,min_periods=24).sum()
        # OI timestamp is period end; conservatively wait until following hour.
        observed=interest.pct_change(fill_method=None)
        observed.index+=pd.Timedelta(hours=1)
        d["oi_change"]=observed.reindex(d.index,method="ffill",tolerance=pd.Timedelta(hours=25))
        # Strict coverage for every tested hour; OI cannot be fabricated.
        test=d.loc[pd.to_datetime(start,unit="ms",utc=True):]
        if test[["mark_open","mark_high","mark_low","mark_close","index_close","oi_change","fund24"]].isna().any().any():
            raise RuntimeError(f"{s}: test dönemi türev verisi eksik")
        d.to_csv(f)
        print(s,"verified",len(test),"hourly bars; funding",len(fm),"OI",len(interest),flush=True)
        return s,d
    with ThreadPoolExecutor(max_workers=5) as pool: data=dict(pool.map(get,(*SYMBOLS,"BTCUSDT")))
    return data,rules
