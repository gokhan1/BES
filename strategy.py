"""BES 3.3 araştırma adayları: kapanmış mum, trend ve işlem maliyeti filtreleri."""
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
    atr_source: str = "atr"
    trail_start_r: float = 1.0
    trail_fraction: float = .5
    cooldown_bars: int = 0
    trend_exit: bool = False
    exit_source: str = "trend_direction"
    level_source: str = ""
    exit_reentry: bool = False
    breadth_min: int = 0
    max_positions: int = 2
    chandelier_atr: float = 0.0
    allowed_side: int = 0
    breadth_fraction: float = 0.0
    benchmark_filter: bool = False
    momentum_rank: bool = False
    volatility_filter: bool = False
    risk_fraction: float = .005
    stop_source: str = ""
    max_stop_atr: float = 3.0
    target_source: str = ""

CONFIGS = (
    Config("referans15m", False, 1.5, 2.5/1.5, 0, 0),
    Config("trend", True, 2.0, 2.5, 3.0, 20),
    Config("trend_secici", True, 2.0, 3.0, 4.0, 25),
    Config("breakout_1h", True, 1.5, 2.5, 3.0, 20, 96, "breakout", "atr1"),
    # Yeni aday parametreleri bağımsız 120 günlük pencereye bakılmadan sabitlendi.
    Config("v31_retest", True, 1.4, 2.5, 2.5, 20, 144, "retest", "atr1", 1.5, .35, 4, True),
    Config("v31_hour_pullback", True, 1.6, 2.5, 2.5, 20, 192, "hour_pullback", "atr1", 1.5, .35, 8, True),
    Config("v31_hour_breakout", True, 1.8, 3.0, 2.5, 20, 288, "hour_breakout", "atr1", 2.0, .4, 8, True),
    Config("v31_range_reject", True, 1.4, 1.5, 2.5, 0, 48, "range_reject", "atr1", 1.0, .5, 8, False),
    # Daha yavaş hipotezler: ilk 120 günlük sonuçlardan sonra, ikinci ayrı veri penceresi görülmeden tanımlandı.
    Config("v31_slow_channel", True, 2.0, 4.0, 3.0, 0, 960, "slow_channel", "atr4", 2.0, .4, 32, True, "trend4_direction"),
    Config("v31_slow_momentum", True, 2.0, 4.0, 3.0, 0, 960, "slow_momentum", "atr4", 2.0, .4, 32, True, "trend4_direction"),
    # 3.2 hipotezleri: daha önce gözlenmeyen 2025 penceresi açılmadan belirlendi.
    Config("v32_kalite", True, 2.0, 4.0, 3.0, 0, 960, "quality_channel", "atr4", 2.0, .4, 32, True, "trend4_direction",
           level_source="quality_level", exit_reentry=True),
    Config("v32_teyit", True, 2.0, 4.0, 3.0, 0, 960, "confirmed_channel", "atr4", 2.0, .4, 32, True, "trend4_direction",
           level_source="confirmed_level", exit_reentry=True),
    Config("v32_genislik", True, 2.0, 4.0, 3.0, 0, 960, "slow_channel", "atr4", 2.0, .4, 32, True, "trend4_direction",
           level_source="channel_level", breadth_min=2, max_positions=1),
    Config("v32_chandelier", True, 2.0, 0.0, 3.0, 0, 960, "slow_channel", "atr4", 1.0, .4, 32, True, "trend4_direction",
           level_source="channel_level", chandelier_atr=3.0),
    Config("v32_sikisma", True, 2.0, 4.0, 3.0, 0, 960, "squeeze_channel", "atr4", 2.0, .4, 32, True, "trend4_direction",
           level_source="channel_level", exit_reentry=True),
    # Yön ayrımı ve bileşik risk filtresi önceki 3.2 sonuçları görüldükten sonra keşif amaçlı eklendi.
    # 2025-08-20 bitişli ayrı veri penceresi bu hipotezleri yazarken görülmedi.
    Config("v32_teyit_short", True, 2.0, 4.0, 3.0, 0, 960, "confirmed_channel", "atr4", 2.0, .4, 32, True, "trend4_direction",
           level_source="confirmed_level", exit_reentry=True, allowed_side=-1),
    Config("v32_teyit_long", True, 2.0, 4.0, 3.0, 0, 960, "confirmed_channel", "atr4", 2.0, .4, 32, True, "trend4_direction",
           level_source="confirmed_level", exit_reentry=True, allowed_side=1),
    Config("v32_teyit_genislik", True, 2.0, 4.0, 3.0, 0, 960, "confirmed_channel", "atr4", 2.0, .4, 32, True, "trend4_direction",
           level_source="confirmed_level", exit_reentry=True, breadth_min=2, max_positions=1),
    # BES 3.3: parite evreni genişletilir; 2025-04-20 bitişli bağımsız pencere görülmeden sabitlendi.
    Config("v33_genis_67", True, 2.0, 4.0, 3.0, 0, 960, "confirmed_channel", "atr4", 2.0, .4, 32, True, "trend4_direction",
           level_source="confirmed_level", exit_reentry=True, breadth_fraction=2/3, max_positions=1),
    Config("v33_btc_rejim", True, 2.0, 4.0, 3.0, 0, 960, "confirmed_channel", "atr4", 2.0, .4, 32, True, "trend4_direction",
           level_source="confirmed_level", exit_reentry=True, breadth_fraction=.5, benchmark_filter=True, max_positions=1),
    Config("v33_momentum_rank", True, 2.0, 4.0, 3.0, 0, 960, "confirmed_channel", "atr4", 2.0, .4, 32, True, "trend4_direction",
           level_source="confirmed_level", exit_reentry=True, breadth_fraction=.5, momentum_rank=True, max_positions=1),
    Config("v33_vol_rejim", True, 2.0, 4.0, 3.0, 0, 960, "confirmed_channel", "atr4", 2.0, .4, 32, True, "trend4_direction",
           level_source="confirmed_level", exit_reentry=True, breadth_fraction=2/3, volatility_filter=True, max_positions=1),
    Config("v33_dengeli_iki", True, 2.0, 4.0, 3.0, 0, 960, "confirmed_channel", "atr4", 2.0, .4, 32, True, "trend4_direction",
           level_source="confirmed_level", exit_reentry=True, breadth_fraction=.5, momentum_rank=True, max_positions=2, risk_fraction=.0025),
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
    # 4h ve 1h yönü tersine dönerse kapanış verisiyle çıkış planlanır.
    x["regime"]=np.select([(trend4==1)&(trend1==1),(trend4==-1)&(trend1==-1)],[1,-1],default=0)
    # 15m yeniden test: daha geniş fiyat bandı fakat 1h ATR ile risk.
    long_regime=(trend4==1)&(slope4==1)&(trend1==1)&(e21>e50)
    short_regime=(trend4==-1)&(slope4==-1)&(trend1==-1)&(e21<e50)
    zone=x.atr*.35
    recent_low=d.low.rolling(3).min()
    recent_high=d.high.rolling(3).max()
    up=(long_regime & (recent_low<=e21+zone)&(recent_low>=e50-x.atr)&
        (d.close>e21)&(d.close>d.high.shift())&(rsi.between(45,75))&(d.volume>=.8*vol))
    down=(short_regime & (recent_high>=e21-zone)&(recent_high<=e50+x.atr)&
          (d.close<e21)&(d.close<d.low.shift())&(rsi.between(25,55))&(d.volume>=.8*vol))
    x["retest"]=np.select([up,down],[1,-1],default=0)
    # 1h giriş bloğunun sinyali yalnız o saatin son 15m kapanışında verilir.
    # Güncel tamamlanmış saat göstergesi, daha önce kapanmış 4h değerleriyle birleşir.
    h1_t=ema(h1.close,20)
    hv=h1.volume.shift().rolling(20).mean()
    hzone=atr(h1)*.25
    h_up=(h1fast>h1slow)&(h1.low<=h1_t+hzone)&(h1.close>h1_t)&(h1.close>h1.open)&(h1.volume>=hv*.8)
    h_dn=(h1fast<h1slow)&(h1.high>=h1_t-hzone)&(h1.close<h1_t)&(h1.close<h1.open)&(h1.volume>=hv*.8)
    h_high=h1.high.shift().rolling(12).max()
    h_low=h1.low.shift().rolling(12).min()
    b_up=(h1fast>h1slow)&(h1.close>h_high)&(h1.volume>=hv)
    b_dn=(h1fast<h1slow)&(h1.close<h_low)&(h1.volume>=hv)
    at_hour=(close_time.minute==0)
    x["hour_pullback"]=np.select([at_hour&(trend4==1)&(slope4==1)&(align(h_up)==True),
                                  at_hour&(trend4==-1)&(slope4==-1)&(align(h_dn)==True)],[1,-1],default=0)
    x["hour_breakout"]=np.select([at_hour&(trend4==1)&(slope4==1)&(align(b_up)==True),
                                  at_hour&(trend4==-1)&(slope4==-1)&(align(b_dn)==True)],[1,-1],default=0)
    # Yatay rejim: trend zayıf, geçmiş 6 saatlik kanalın dış ucundan dönüş.
    # Trend adaylarının tamamlayıcısı, optimizasyon yapılmadı.
    lo=d.low.shift().rolling(24).min()
    hi=d.high.shift().rolling(24).max()
    flat=(x.adx<18)&(abs(align(h4.close-ht))<2*align(atr(h4)))
    long_range=flat&(d.low<=lo)&(d.close>lo)&(d.close>d.open)&(rsi<45)&(d.volume>=.8*vol)
    short_range=flat&(d.high>=hi)&(d.close<hi)&(d.close<d.open)&(rsi>55)&(d.volume>=.8*vol)
    x["range_reject"]=np.select([long_range,short_range],[1,-1],default=0)
    # 1h yönü dönüşü bir sonraki mumun açılışında uygulanır.
    x["trend_direction"]=trend1.fillna(0).astype(int)
    # 4h bazlı trend: 3 günlük kanal ve 7 günlük momentum. Yalnız 4h kapanışında giriş.
    # Daha seyrek sinyal, uzun elde tutma ve maliyetin stop mesafesine göre küçülmesi hedeflenir.
    x["atr4"]=align(atr(h4))
    fast4=ema(h4.close,20)
    slow4=ema(h4.close,50)
    x["trend4_direction"]=align(np.sign(fast4-slow4)).fillna(0).astype(int)
    at_4h=(close_time.minute==0)&(close_time.hour%4==0)
    h4_high=h4.high.shift().rolling(18).max()
    h4_low=h4.low.shift().rolling(18).min()
    chan_up=(h4.close>h4_high)&(fast4>slow4)
    chan_dn=(h4.close<h4_low)&(fast4<slow4)
    x["slow_channel"]=np.select([at_4h&(align(chan_up)==True),at_4h&(align(chan_dn)==True)],[1,-1],default=0)
    mom=h4.close.pct_change(42)
    # Yalnız momentum ve EMA yönü aynı ise; zayıf trendde işlem yok.
    momentum_up=(mom>0)&(fast4>slow4)&(h4.close>fast4)
    momentum_dn=(mom<0)&(fast4<slow4)&(h4.close<fast4)
    x["slow_momentum"]=np.select([at_4h&(align(momentum_up)==True),at_4h&(align(momentum_dn)==True)],[1,-1],default=0)
    # 4h kapanışına göre kalite, ikinci kapanış teyidi ve volatilite sıkışması.
    a4=atr(h4)
    vol4=h4.volume.shift().rolling(20).mean()
    rng=(h4.high-h4.low).replace(0,np.nan)
    close_pos=(h4.close-h4.low)/rng
    up_dist=(h4.close-h4_high)/a4
    dn_dist=(h4_low-h4.close)/a4
    quality_up=chan_up&(up_dist.between(.1,1))&(close_pos>=.65)&(h4.volume>=vol4)
    quality_dn=chan_dn&(dn_dist.between(.1,1))&(close_pos<=.35)&(h4.volume>=vol4)
    x["quality_channel"]=np.select([at_4h&(align(quality_up)==True),at_4h&(align(quality_dn)==True)],[1,-1],default=0)
    x["channel_level"]=np.select([x.slow_channel==1,x.slow_channel==-1],[align(h4_high),align(h4_low)],default=np.nan)
    x["quality_level"]=np.select([x.quality_channel==1,x.quality_channel==-1],[align(h4_high),align(h4_low)],default=np.nan)
    # Bir önceki tamamlanmış 4h kırılımından sonra eski kanalın dışında kalan ilk kapanış.
    old_high=h4_high.shift()
    old_low=h4_low.shift()
    cu=chan_up.shift(fill_value=False)&(h4.close>old_high)&(h4.close-old_high<=1.5*a4)&(fast4>slow4)
    cd=chan_dn.shift(fill_value=False)&(h4.close<old_low)&(old_low-h4.close<=1.5*a4)&(fast4<slow4)
    x["confirmed_channel"]=np.select([at_4h&(align(cu)==True),at_4h&(align(cd)==True)],[1,-1],default=0)
    x["confirmed_level"]=np.select([x.confirmed_channel==1,x.confirmed_channel==-1],[align(old_high),align(old_low)],default=np.nan)
    # Önceki mumun ATR oranı kendi 30 mum ortalamasından düşükken kırılım aranır.
    contraction=(a4/h4.close).shift()<(.9*(a4/h4.close).shift().rolling(30).median())
    sq_up=chan_up&contraction&(h4.volume>=vol4)
    sq_dn=chan_dn&contraction&(h4.volume>=vol4)
    x["squeeze_channel"]=np.select([at_4h&(align(sq_up)==True),at_4h&(align(sq_dn)==True)],[1,-1],default=0)
    x["at_4h"]=at_4h
    x["channel_strength"]=np.maximum(align(up_dist),align(dn_dist)).fillna(0)
    # 3.3: her parite aynı kapanmış 4h zamanına hizalanır.
    x["mom7"]=align(h4.close.pct_change(42))
    rel_atr=a4/h4.close
    x["vol_ratio7"]=align(rel_atr/rel_atr.shift().rolling(42).median())
    x["confirmed_strength"]=np.where(x.confirmed_channel==1,(d.close-x.confirmed_level)/x.atr4,
                             np.where(x.confirmed_channel==-1,(x.confirmed_level-d.close)/x.atr4,0))
    return x
