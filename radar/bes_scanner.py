"""BES candidate universe scanner. No orders; does not produce trading signals.
Stage 1 accepts public Bitget instruments/tickers; Stage 2 (BES) owns direction,
confidence, entry/exit and risk. Candidate scores are not win probabilities.
"""
import json,math,argparse
from datetime import datetime,timezone
from pathlib import Path
from collections import Counter
import paper4h as p
def clip(v):return max(0.,min(1.,v))
def eligible(rule,ticker,now_ms):
    if rule.get('category')!='USDT-FUTURES' or rule.get('type')!='perpetual' or rule.get('status')!='online':return None,'not_online_perpetual'
    if rule.get('instrumentType',rule.get('symbolType'))!='crypto' or rule.get('isRwa','NO').upper()=='YES':return None,'not_crypto'
    if rule.get('baseCoin') in ('BTC','ETH'):return None,'market_reference'
    try:
        c=float(ticker['lastPrice']);hi=float(ticker['highPrice24h']);lo=float(ticker['lowPrice24h'])
        ask=float(ticker['ask1Price']);bid=float(ticker['bid1Price']);turn=float(ticker['turnover24h'])
        ch=float(ticker['price24hPcnt']);ts=int(ticker['ts']);lev=float(rule['maxLeverage'])
        if not all(math.isfinite(v) for v in (c,hi,lo,ask,bid,turn,ch,lev)) or not(0<lo<=c<=hi and 0<bid<=ask and turn>0):return None,'bad_data'
        if now_ms-ts>120000 or ts-now_ms>10000:return None,'stale_ticker'
        if lev<5:return None,'leverage_unavailable'
        spread=(ask-bid)/((ask+bid)/2);rng=(hi-lo)/lo
        if turn<5e6:return None,'turnover_below_5m'
        if spread>.0015:return None,'spread_above_0.15pct'
        if not .03<=rng<=.35:return None,'range_outside_3_35pct'
        if abs(ch)>.25:return None,'extreme_24h_move'
        # Scores favor liquid, moderately volatile instruments; no trade side implied.
        vol=40*clip(rng/.15)
        liq=25*clip(math.log10(turn/5e6)/math.log10(20))
        tight=20*clip(1-spread/.0015)
        move=15*clip(abs(ch)/.08)
        score=vol+liq+tight+move
        group='rising' if ch>=.02 else 'falling' if ch<=-.02 else 'range'
        return dict(symbol=rule['symbol'],price=c,turnover24h=turn,spread_pct=spread*100,range24h_pct=rng*100,change24h_pct=ch*100,max_leverage=lev,
            group=group,scan_score=score,parts=dict(volatility=vol,liquidity=liq,spread=tight,movement=move),ticker_ts=ts),None
    except (KeyError,TypeError,ValueError,ZeroDivisionError):return None,'missing_ticker_data'
def scan(instruments,tickers,now_ms,per_group=4):
    tm={x['symbol']:x for x in tickers}
    rows=[];reject=Counter()
    for r in instruments:
        v,e=eligible(r,tm.get(r['symbol'],{}),now_ms)
        if e:reject[e]+=1
        else:rows.append(v)
    rows.sort(key=lambda x:(-x['scan_score'],x['symbol']))
    groups={k:[r for r in rows if r['group']==k][:per_group] for k in ('rising','falling','range')}
    picked=[r for k in groups for r in groups[k]]
    # Fill sparse buckets from remaining eligible candidates, never force a quota through filters.
    used={r['symbol'] for r in picked}
    picked += [r for r in rows if r['symbol'] not in used][:max(0,3*per_group-len(picked))]
    return dict(timestamp=datetime.fromtimestamp(now_ms/1000,timezone.utc).isoformat(),instrument_count=len(instruments),ticker_count=len(tickers),
        eligible_count=len(rows),rejected=dict(reject),group_counts=dict(Counter(r['group'] for r in rows)),
        selected=picked,candidate_symbols=[r['symbol'] for r in picked],note='24h categories do not determine LONG/SHORT. BES separate stage confirms 4h/1h/15m, score/risk and entry. No backtest or live orders.')
def main():
    a=argparse.ArgumentParser();a.add_argument('--per-group',type=int,default=4);a.add_argument('--out');z=a.parse_args()
    if z.per_group<1:raise ValueError('per group must be positive')
    instruments=p.req('instruments');tickers=p.req('tickers');now_ms=int(datetime.now(timezone.utc).timestamp()*1000)
    result=scan(instruments,tickers,now_ms,z.per_group)
    out=json.dumps(result,indent=2)
    if z.out:Path(z.out).write_text(out)
    print(out)
if __name__=='__main__':main()
