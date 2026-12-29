"""BES paper research: two prepublished entry alternatives, 100-point experimental score.
No account access or order execution. Frozen signals; 1m OHLC replay.
"""
import math,json,argparse
from pathlib import Path
from datetime import datetime,timedelta,timezone
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
import numpy as np
import paper4h as p
M=Path(__file__).resolve().parent/'scan_analysis_preview.json'
ASOF=datetime.fromisoformat('2026-12-29T07:00:00+03:00')
END=datetime.fromisoformat('2026-12-29T11:00:00+03:00')
def bars(sym,interval,n,end=ASOF,kind='MARKET'):
    step={'15m':15,'1H':60,'4H':240,'1m':1}[interval]
    start=end-timedelta(minutes=step*n)
    raw=p.req('candles',symbol=sym,interval=interval,type=kind,endTime=p.ms(end)-1,limit=n+1)
    rows={int(x[0]):list(map(float,x[1:7])) for x in raw if p.ms(start)<=int(x[0])<p.ms(end)}
    d=pd.DataFrame.from_dict(rows,orient='index',columns=['open','high','low','close','volume','turnover']).sort_index()
    d.index=pd.to_datetime(d.index,unit='ms',utc=True)
    exp=pd.date_range(start.astimezone(timezone.utc),end.astimezone(timezone.utc),freq=f'{step}min',inclusive='left')
    if not d.index.equals(exp): raise ValueError(f'{sym}/{interval} coverage {len(d)}/{n}')
    if not ((d.low>0)&(d.high>=d[['open','close','low']].max(axis=1))&(d.low<=d[['open','close']].min(axis=1))).all():raise ValueError('invalid OHLC')
    return d
def tier(score):return 1 if score<40 else 2 if score<55 else 3 if score<70 else 4 if score<85 else 5
def score_parts(s,f4,f1,d1,ticker,funding,oi,btc,breadth):
    side=1 if s['side']=='LONG' else -1
    aligned=lambda x:side*x>0
    trend=10*aligned(f4['ema20']-f4['ema50'])+10*aligned(f1['ema20']-f1['ema50'])
    momentum=5*aligned(f4['rsi']-50)+5*aligned(f4['macd_hist'])+5*aligned(f1['macd_hist'])
    a,b=d1.iloc[-6:-3],d1.iloc[-3:]
    structure=10*aligned(b.high.max()-a.high.max())+10*aligned(b.low.min()-a.low.min())
    liquidity=0;spread=None
    if ticker:
        try:
            ask,bid=float(ticker['ask1Price']),float(ticker['bid1Price'])
            spread=(ask-bid)/((ask+bid)/2)
            liquidity+=5*(0<=spread<=.001)
            liquidity+=5*(float(ticker['turnover24h'])>=5e6)
        except (ValueError,KeyError,ZeroDivisionError):pass
    liquidity+=5*(aligned(f1['last_change']) and d1.turnover.iloc[-1]>=d1.turnover.iloc[-21:-1].median())
    market=10*aligned(btc['close']-btc['ema20'])+10*aligned(breadth)
    crowd=0
    if funding is not None and abs(funding)<=.001 and side*funding<=.0001:crowd+=5
    if oi is not None and oi>0 and aligned(f1['last_change']):crowd+=5
    return dict(trend=int(trend),momentum=int(momentum),structure=int(structure),volume_liquidity=int(liquidity),market=int(market),funding_oi=int(crowd)),spread
REFERENCE_SYMBOLS=tuple(dict.fromkeys((*p.SYMBOLS,'LINKUSDT','ETHUSDT')))
def generate(start, candidates):
    candidates=tuple(dict.fromkeys(candidates))
    if not candidates or len(candidates)>30:raise ValueError('candidate count must be 1..30')
    if M.exists():raise FileExistsError(M)
    if datetime.now(p.TZ)>=start:raise ValueError('start must be future')
    rules={x['symbol']:x for x in p.req('instruments')}
    try: ticks={r['symbol']:r for r in p.req('tickers')}
    except Exception: ticks={}
    try: funds={r['symbol']:float(r['fundingRate']) for r in p.req('current-fund-rate')}
    except Exception: funds={}
    snapshot=datetime.now(p.TZ).isoformat()
    def get(sym):
        try:
            d4=bars(sym,'4H',250,ASOF);d1=bars(sym,'1H',150,ASOF);d15=bars(sym,'15m',40,ASOF)
            return sym,(p.calc(d4),p.calc(d1),d1,d15),None
        except Exception as e:return sym,None,str(e)
    with ThreadPoolExecutor(max_workers=7) as pool: rs=list(pool.map(get,tuple(dict.fromkeys((*candidates,*REFERENCE_SYMBOLS,'BTCUSDT')))))
    data={k:v for k,v,e in rs if v};errors=[f'{k}: {e}' for k,v,e in rs if e]
    if 'BTCUSDT' not in data:raise ValueError('BTC data unavailable')
    btc=data['BTCUSDT'][1];breadth=float(np.median([data[s][1]['last_change'] for s in REFERENCE_SYMBOLS if s in data]))
    def oi(s):
        try:
            raw=p.req('open-interest-history',symbol=s,period='1H')['list']
            rows=sorted([(int(x['timestamp']),float(x['openInterest'])) for x in raw if int(x['timestamp'])<=p.ms(ASOF)],reverse=True)
            if len(rows)<2 or rows[0][0]-rows[1][0]!=3600000 or p.ms(ASOF)-rows[0][0]>3600000:return None
            return rows[0][1]/rows[1][1]-1
        except Exception:return None
    with ThreadPoolExecutor(max_workers=7) as pool: ois=dict(zip(candidates,pool.map(oi,candidates)))
    out=[]
    for sym in candidates:
        if sym not in data:continue
        try:
            rule=rules[sym];f4,f1,d1,d15=data[sym]
            s=p.signal(sym,f4,rule);side=1 if s['side']=='LONG' else -1
            parts,spread=score_parts(s,f4,f1,d1,ticks.get(sym),funds.get(sym),ois.get(sym),btc,breadth)
            score=sum(parts.values());strength=tier(score);lev=5*strength
            tick=float(rule['priceMultiplier']);roundp=lambda x:p.rounded(x,tick)
            a=f4['atr'];risk=abs(s['entry']-s['stop'])
            A=dict(entry=s['entry'],zone_low=s['zone_low'],zone_high=s['zone_high'],stop=s['stop'],tp1=s['tp1'],tp2=s['tp2'])
            # Continuation alternative: fixed last-four-15m breakout level plus one tick,
            # not allowed if already too close to A's first target or >0.8ATR from 4h close.
            hi=float(d15.high.iloc[-4:].max());lo=float(d15.low.iloc[-4:].min())
            b=roundp((hi+tick) if side==1 else (lo-tick))
            dist=side*(b-f4['close'])
            B=None;reason=None
            if 0<=dist<=.8*a and side*(A['tp1']-b)>=.15*a:
                bs=roundp(b-side*risk);br=side*(b-bs)
                B=dict(entry=b,zone_low=roundp(b-min(.08*a,.15*risk)) if side==-1 else b,
                       zone_high=roundp(b+min(.08*a,.15*risk)) if side==1 else b,stop=bs,tp1=roundp(b+side*br),tp2=roundp(b+side*2*br))
            else:reason='breakout already too near initial TP1 / too far from signal close'
            # Conservative paper-only distance proxy, not exchange liquidation calculation.
            safe=100*(1/lev-.01)
            def valid(z):return z is not None and abs(z['entry']-z['stop'])/z['entry']*100+.5<safe and lev<=s['exchange_max_leverage']
            if not valid(A):A=None
            if not valid(B):B=None;reason=reason or 'stop/liquidation buffer'
            out.append(dict(symbol=sym,side=s['side'],mode=s['mode'],score=score,points=parts,strength=strength,leverage=lev,margin=5.,fee=s['fee'],
                tick=tick,atr=a,close=f4['close'],adx=f4['adx'],rsi=f4['rsi'],funding=funds.get(sym),oi_change=ois.get(sym),spread=spread,
                A=A,B=B,B_disabled_reason=reason,approx_liq_distance_pct=safe,prev15_high=hi,prev15_low=lo))
        except Exception as e:errors.append(f'{sym}: {e}')
    j=dict(strategy='scan_candidate_dual_entry_100_preview',indicator_asof=ASOF.isoformat(),snapshot=snapshot,asof=start.isoformat(),end=END.isoformat(),
        scores='20 EMA alignment 4h/1h; 15 RSI/MACD 4h and MACD 1h; 20 higher/lower highs/lows of recent 3 vs preceding 3 hourly candles; 15 prior hourly directional volume + 24h turnover + spread; 20 BTC 1h trend + median independent reference universe hourly return; 10 funding+OI. Missing factors zero.',
        entry_rule='A pullback near edge, B breakout previous four closed 15m high/low plus tick; one cancels other, exact level touch; same minute both A first; no favorable TP on entry minute. Gap beyond level with no exact touch not filled. B refused if within .15ATR of A TP1 or >.8ATR from close; stop/TP precomputed. Approx liquidation buffer only; no actual liquidation/funding/slippage simulation.',
        market_breadth_1h=breadth,breadth_reference=list(REFERENCE_SYMBOLS),btc_1h=btc['last_change'],signals=out,errors=errors)
    if datetime.now(p.TZ)>=start:raise ValueError('missed start; choose later future start')
    M.write_text(json.dumps(j,indent=2));return j

def replay(s,d):
    # Entry test with known touch only; if both trigger same minute use A.
    # Unlike previous round, exact trigger must be in the candle range; no lookahead.
    chosen=None
    for ts,r in d.iterrows():
        for label in ('A','B'):
            z=s[label]
            if z is not None and float(r.low)<=z['entry']<=float(r.high):
                chosen=(label,z,ts);break
        if chosen:break
    if not chosen:return dict(symbol=s['symbol'],side=s['side'],strength=s['strength'],leverage=s['leverage'],score=s['score'],entry_type=None,status='NO_ENTRY' if s['A'] or s['B'] else 'BLOCKED',entry=None,entry_time=None,price=float(d.close.iloc[-1]),events=[],open_fraction=0.,realized=0.,unrealized=0.,paid_fees=0.,net=0.,fixed5_net=0.,exit_fee=0.)
    label,z,ts=chosen
    # p.replay sees exact chosen entry in first candle; narrow zone to entry for this replay.
    q=dict(s,**z);q['zone_low']=q['zone_high']=z['entry']
    data=d.loc[ts:];r=p.replay(q,data);fixed=p.replay(dict(q,leverage=5),data)
    exit_fee=r['open_fraction']*r['price']/r['entry']*s['fee']*s['margin']*s['leverage'] if r['entry'] else 0.
    return dict(**r,entry_type=label,score=s['score'],strength=s['strength'],leverage=s['leverage'],fixed5_net=fixed['net'],exit_fee=exit_fee)
def evaluate(end):
    j=json.loads(M.read_text());start=datetime.fromisoformat(j['asof']);end=min(end,datetime.fromisoformat(j['end']))
    if end<=start or datetime.now(p.TZ)<end:raise ValueError('invalid evaluation time')
    def get(s):
        try:return replay(s,p.candles(s['symbol'],'1m',start,end,int((end-start).total_seconds()/60)+3)),None
        except Exception as e:return None,f"{s['symbol']}: {e}"
    with ThreadPoolExecutor(max_workers=7) as pool:rs=list(pool.map(get,j['signals']))
    out=[r for r,e in rs if r];errors=[e for r,e in rs if e]
    total={k:sum(r[k] for r in out) for k in ('realized','unrealized','paid_fees','net','fixed5_net','exit_fee')}
    total['net_closed']=total['net']-total['exit_fee']
    total['fixed5_closed']=total['fixed5_net']-sum(r['exit_fee']*5/r['leverage'] for r in out)
    return dict(asof=start.isoformat(),end=end.isoformat(),results=out,errors=errors,signal_errors=j['errors'],totals=total)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--candidates',required=True);a.add_argument('--asof',required=True);a.add_argument('--out',required=True);z=a.parse_args()
    ASOF=datetime.fromisoformat(z.asof);END=ASOF+timedelta(hours=4);M=Path(z.out)
    # This is a scan preview, not a published forward test.
    result=generate(datetime.now(p.TZ)+timedelta(minutes=10),json.loads(Path(z.candidates).read_text())['candidate_symbols'])
    print(json.dumps(result,indent=2))
