"""BES 3.0 araştırma adayları: kapanmış mum, trend ve işlem maliyeti filtreleri."""
from dataclasses import dataclass
import pandas as pd
import numpy as np

@dataclass(frozen=True)
class Config:
    name: str
    trend: bool
    stop_atr: float
    target_r: float
    min_cost_ratio: float
    adx_min: float
    max_bars: int = 48
    setup: str = "trend"

CONFIGS = (
    Config("referans15m", False, 1.5, 2.5/1.5, 0, 0),
    Config("trend", True, 2.0, 2.5, 3.0, 20),
    Config("trend_secici", True, 2.0, 3.0, 4.0, 25),
    Config("breakout_1h", True, 1.5, 2.5, 3.0, 20, 96, "breakout"),
)

def ema(x,n):
    return x.ewm(span=n, adjust=False, min_periods=n).mean()

def rma(x,n):
    return x.ewm(alpha=1/n, adjust=False, min_periods=n).mean()

def atr(d):
    pc=d.close.shift()
    return rma(pd.concat([d.high-d.low,(d.high-pc).abs(),(d.low-pc).abs()],axis=1).max(axis=1),14)

def adx(d):
    up,down=d.high.diff(),-d.low.diff()
    a=atr(d)
    p=100*rma(up.where((up>down)&(up>0),0),14)/a
    m=100*rma(down.where((down>up)&(down>0),0),14)/a
    return rma(100*(p-m).abs()/(p+m).replace(0,np.nan),14)

def features(d):
    x=d.copy()
    x["atr"]=atr(d)
    e9,e21,e50=[ema(d.close,n) for n in (9,21,50)]
    macd=ema(d.close,6)-ema(d.close,13)
    hist=macd-ema(macd,5)
    delta=d.close.diff()
    u,v=rma(delta.clip(lower=0),7),rma(-delta.clip(upper=0),7)
    rsi=(100*u/(u+v).replace(0,np.nan)).fillna(50)
    mid=d.close.rolling(20).mean()
    vol=d.volume.shift().rolling(20).mean()
    score=pd.Series(np.select([(e9>e21)&(e21>e50),(e9<e21)&(e21<e50),
                               e9>e21,e9<e21],[.35,-.35,.15,-.15],default=0),index=d.index)
    # Referans: mevcut formül aynen fiyatla çarpılmış ATR kullanıyor.
    score+=(hist/(x.atr*d.close+1e-9)*5).clip(-.25,.25)
    score+=np.select([rsi>=55,rsi<=45],[.15,-.15],default=0)
    score+=np.select([d.close>mid,d.close<mid],[.10,-.10],default=0)
    score+=np.where(d.volume>1.3*vol,np.where(score>0,.1,-.1),0)
    x["ref"]=np.select([score>=.55,score<=-.55],[1,-1],default=0)
    # 1 saat ve 4 saat değerlerini yalnız kapanıştan sonra kullan.
    def higher(rule,count):
        grouped=d.resample(rule)
        h=grouped.agg(dict(open="first",high="max",low="min",close="last",volume="sum"))
        h=h[grouped.close.count()==count].copy()
        h.index+=pd.Timedelta(rule)
        return h
    h1,h4=higher("1h",4),higher("4h",16)
    close_time=d.index+pd.Timedelta(minutes=15)
    def align(s):
        return pd.Series(s.reindex(close_time,method="ffill").to_numpy(),index=d.index)
    ht=ema(h4.close,50)
    h1fast,h1slow=ema(h1.close,20),ema(h1.close,50)
    trend4=align(np.sign(h4.close-ht).where(ht.notna()))
    slope4=align(np.sign(ht-ht.shift(3)))
    trend1=align(np.sign(h1fast-h1slow))
    x["adx"]=align(adx(h1))
    bull=(trend4==1)&(slope4==1)&(trend1==1)&(e21>e50)&(d.low<=e21)&(d.close>e21)&(d.close>d.open)&(hist>0)&(rsi.between(45,70))&(d.volume>=vol)
    bear=(trend4==-1)&(slope4==-1)&(trend1==-1)&(e21<e50)&(d.high>=e21)&(d.close<e21)&(d.close<d.open)&(hist<0)&(rsi.between(30,55))&(d.volume>=vol)
    x["trend"]=np.select([bull,bear],[1,-1],default=0)
    # Araştırma eki: 8 saatlik kanal kırılımı ve kapanmış 1h ATR.
    # Bu aday ilk pilot sonuçları görüldükten sonra eklendi, keşifseldir.
    x["atr1"]=align(atr(h1))
    high=d.high.shift().rolling(32).max()
    low=d.low.shift().rolling(32).min()
    lb=(d.close>high)&(trend4==1)&(trend1==1)&(slope4==1)&(d.volume>=1.2*vol)&(rsi<85)
    sb=(d.close<low)&(trend4==-1)&(trend1==-1)&(slope4==-1)&(d.volume>=1.2*vol)&(rsi>15)
    x["breakout"]=np.select([lb,sb],[1,-1],default=0)
    return x
