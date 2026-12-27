"""BES 3.5: sanal küçük-altcoin bölge stratejileri; gerçek emir yok."""
import numpy as np
import pandas as pd
from strategy import Config, features, ema

SMALL_SYMBOLS=("BIGTIMEUSDT","MOVEUSDT","HOMEUSDT","INITUSDT","STRKUSDT","CATIUSDT","MEUSDT")
# 27.12.2026 public ticker snapshot, USDT turnover and spread%.
# Seçim gelecekteki performansa göre değil; bugünkü evren geçmişte de
# kullanılınca survivorship/seçim yanlılığı vardır.
SNAPSHOT={
    "BIGTIMEUSDT":(40824746,.061),"MOVEUSDT":(11670486,.024),
    "HOMEUSDT":(10577571,.012),"INITUSDT":(10372897,.038),
    "STRKUSDT":(9555901,.013),"CATIUSDT":(4739367,.109),"MEUSDT":(3290038,.067)}

# Her aday, sinyalden önce belirlenen destek/direnç ve volatiliteyi kullanır.
# Tahmin değil; parametreler yeni mumlar çekilmeden sabitlenmiştir.
SMALL_CONFIGS=(
    Config("v35_trend_sweep",True,1,2.5,2.5,19,48,"small_sweep","atr",1.5,.4,8,True,
           "trend_direction",max_positions=1,stop_source="small_sweep_stop",max_stop_atr=3),
    Config("v35_break_retest",True,1,2.5,2.5,18,64,"small_retest","atr",1.5,.4,8,True,
           "trend_direction",max_positions=1,stop_source="small_retest_stop",max_stop_atr=3),
    Config("v35_range_reject",True,1,2.0,2.5,0,32,"small_range","atr",1.5,.35,8,False,
           max_positions=1,stop_source="small_range_stop",max_stop_atr=3,target_source="small_mid"),
)

def small_features(d):
    x=features(d)
    a=x.atr
    span=(d.high-d.low).replace(0,np.nan)
    closepos=(d.close-d.low)/span
    vol=d.volume.shift().rolling(32).median()
    # USD turnover, önceki 24h. Gerçek emir defteri değil, hacim vekili.
    usdvol=(d.close*d.volume).shift().rolling(96).sum()
    valid=(usdvol>=500_000)&(a/d.close>=.003)&(a/d.close<=.04)&(d.volume>=vol*.8)
    valid &= (span<=3*a)
    fast=ema(d.close,21)
    slow=ema(d.close,50)
    bull=(x.trend4_direction==1)&(x.trend_direction==1)&(fast>slow)
    bear=(x.trend4_direction==-1)&(x.trend_direction==-1)&(fast<slow)
    support=d.low.shift().rolling(12).min()
    resistance=d.high.shift().rolling(12).max()
    # 3 saatlik seviyenin taşması + kapanışın tekrar bölge içine dönmesi.
    # Stop iğnenin dışına .25 ATR. Çok uzaktaki giriş atlanır.
    su=bull&valid&(d.low<support)&(d.close>support)&(closepos>=.65)&(d.close-support<=1.25*a)
    sd=bear&valid&(d.high>resistance)&(d.close<resistance)&(closepos<=.35)&(resistance-d.close<=1.25*a)
    x["small_sweep"]=np.select([su,sd],[1,-1],default=0)
    x["small_sweep_stop"]=np.select([su,sd],[d.low-.25*a,d.high+.25*a],default=np.nan)
    # 8 saatlik kırılımı takip eden ilk 1-4 mumdaki seviyeye geri test.
    hi=d.high.shift().rolling(32).max()
    lo=d.low.shift().rolling(32).min()
    break_up=(d.close>hi)&(d.volume>=1.3*vol)&(closepos>=.65)&(d.close-hi<=a)
    break_dn=(d.close<lo)&(d.volume>=1.3*vol)&(closepos<=.35)&(lo-d.close<=a)
    up_level=hi.where(break_up).shift().ffill(limit=3)
    dn_level=lo.where(break_dn).shift().ffill(limit=3)
    bu=bull&valid&up_level.notna()&(d.low<=up_level+.25*a)&(d.low>=up_level-a)&(d.close>up_level)&(closepos>=.60)&(d.close-up_level<=1.25*a)
    bd=bear&valid&dn_level.notna()&(d.high>=dn_level-.25*a)&(d.high<=dn_level+a)&(d.close<dn_level)&(closepos<=.40)&(dn_level-d.close<=1.25*a)
    x["small_retest"]=np.select([bu,bd],[1,-1],default=0)
    x["small_retest_stop"]=np.select([bu,bd],[np.minimum(d.low,up_level)-.3*a,np.maximum(d.high,dn_level)+.3*a],default=np.nan)
    # Zayıf trendde 6 saatlik kanal kenarından merkeze dönüş.
    low=d.low.shift().rolling(24).min()
    high=d.high.shift().rolling(24).max()
    width=high-low
    flat=(x.adx<20)&(width.between(4*a,12*a))
    ru=flat&valid&(d.low<low)&(d.close>low)&(closepos>=.65)&(d.close-low<=a)
    rd=flat&valid&(d.high>high)&(d.close<high)&(closepos<=.35)&(high-d.close<=a)
    x["small_range"]=np.select([ru,rd],[1,-1],default=0)
    x["small_range_stop"]=np.select([ru,rd],[d.low-.25*a,d.high+.25*a],default=np.nan)
    x["small_mid"]=(low+high)/2
    # Skor kazanma olasılığı değil. Aynı anda sinyal varsa göreli güç sırası.
    x["small_strength"]=((d.volume/vol).clip(0,3)/3 + (2*closepos-1).abs()).fillna(0)
    return x
