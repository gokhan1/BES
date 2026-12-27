"""BES kaldıraç laboratuvarı. Sadece sanal işlemler, API anahtarı/emir yok."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
import math
from collections import Counter

# Bitget herkese açık instruments yanıtı, 27.12.2026.
# Geçmişe güncel limit uygulanır (tarihi limitler bilinmiyor).
LOT = {"BTCUSDT": .0001, "ETHUSDT": .01, "SOLUSDT": .1,
       "XRPUSDT": 1, "ADAUSDT": 1, "LINKUSDT": 1, "DOGEUSDT": 1}
MIN_VALUE=5
# Gerçek MMR/mark fiyat serisi yok: muhafazakar model varsayımı.
MMR=.01
MARK_BUFFER=.005

@dataclass
class LeveragePolicy:
    mode: str
    risk: float
    min_orders: bool=True

    def __post_init__(self):
        if self.mode not in ("fixed5", "adaptive") or not 0 < self.risk <= .02:
            raise ValueError("Geçersiz araştırma ayarı")
        self.skips=Counter()

    def signal_leverage(self,r,side,rows):
        if self.mode=="fixed5": return 5
        # Sadece kapanmış mum bilgisi. Bu puan kazanma olasılığı DEĞİL.
        breadth=sum(getattr(x,"trend4_direction",0)==side for x in rows.values())/len(rows)
        score=sum((getattr(r,"adx",0)>=25,
                   getattr(r,"confirmed_strength",0)>=.25,
                   breadth>=.7,
                   side*getattr(r,"mom7",0)>=.05))
        return 5+5*score

    def plan(self,s,side,entry,dist,eq,used,requested,fee,slip,funding):
        # 8h funding için azami 10 günlük yaklaşık rezerv; koruma marjı.
        reserve=MMR+fee+30*funding
        wanted=[v for v in (25,20,15,10,5) if v<=requested]
        lev=next((v for v in wanted if 1/v-reserve > dist/entry+MARK_BUFFER+2*slip),None)
        if lev is None:
            self.skips["stop_tasfiye"]+=1
            return None
        # Kaldıraç riski otomatik yükseltmez. İlk teminat + çift yön ücret rezervi.
        qty=min(eq*self.risk/(dist+entry*2*(fee+slip)+entry*30*funding),
                max(0,eq-used)/(entry*(1/lev+2*fee+slip)))
        if self.min_orders:
            step=Decimal(str(LOT[s]))
            qty=float((Decimal(str(qty))/step).to_integral_value(rounding=ROUND_DOWN)*step)
            if qty<LOT[s] or qty*entry<MIN_VALUE:
                self.skips["minimum_emir"]+=1
                return None
        if qty<=0 or not math.isfinite(qty):
            self.skips["teminat"]+=1
            return None
        return qty,lev,entry*qty/lev

def liquidation_price(p,fee):
    # Basitleştirilmiş izole teminat: funding teminatı azaltır;
    # güncel MMR + ücret sabit varsayımı. Borsanın kesin fiyatı değildir.
    side,entry,qty=p["side"],p["entry"],p["qty"]
    margin=max(0,p["margin"]-p["funding"])
    return (entry-side*margin/qty)/(1-side*(MMR+fee))
