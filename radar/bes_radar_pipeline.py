"""Normal radar + early burst radar -> one candidate pool for BES.
All stages are read-only or local paper simulation. No exchange order API.
"""
import argparse,json
from pathlib import Path
from datetime import datetime,timedelta,timezone
import paper4h as p
import bes_scanner as normal
import bes_burst_radar as burst
import bes_candidate_analysis as bes

def combine(a,b,max_candidates=30):
    names=burst.merge(a,b,max_candidates)
    x=set(a['candidate_symbols']);y=set(b['candidate_symbols'])
    return dict(candidate_symbols=names,sources={s:[k for k,group in [('normal',x),('burst',y)] if s in group] for s in names},
                normal_scan=a,burst_scan=b,notes='BES independent direction, score, leverage and risk determine eligibility; burst candidates do not override it.')
def align_burst_sources(combined,analysis):
    # Burst radar is an upward momentum discovery tool. A burst-only coin
    # cannot become a short just because the slower BES trend is bearish.
    for signal in analysis['signals']:
        sources=combined['sources'].get(signal['symbol'],[])
        signal['candidate_sources']=sources
        if sources==['burst'] and signal['side']!='LONG':
            signal['A']=None;signal['B']=None
            signal['source_gate']='burst_upward_but_BES_not_long'
    return analysis

def run(existing_burst=None, burst_version=1):
    instruments=p.req('instruments');tickers=p.req('tickers')
    a=normal.scan(instruments,tickers,p.ms(datetime.now(timezone.utc)))
    if existing_burst:
        b=json.loads(Path(existing_burst).read_text())
    elif burst_version==2:
        import bes_burst_radar_v2
        b=bes_burst_radar_v2.scan()
    elif burst_version==1:
        b=burst.scan()
    else:
        raise ValueError('unsupported burst radar version')
    return combine(a,b)
if __name__=='__main__':
    q=argparse.ArgumentParser();q.add_argument('--out',required=True);q.add_argument('--burst-snapshot');q.add_argument('--burst-version',type=int,choices=[1,2],default=1);q.add_argument('--analysis-preview');q.add_argument('--chart-preview');z=q.parse_args()
    j=run(z.burst_snapshot,z.burst_version);Path(z.out).write_text(json.dumps(j,indent=2))
    if z.chart_preview and j['candidate_symbols']:
        import bes_chart_analysis
        Path(z.chart_preview).write_text(json.dumps(bes_chart_analysis.analyze_symbols(j['candidate_symbols']),indent=2))
    if z.analysis_preview and j['candidate_symbols']:
        utc=datetime.now(timezone.utc);closed=utc.replace(hour=utc.hour//4*4,minute=0,second=0,microsecond=0).astimezone(p.TZ)
        bes.ASOF=closed;bes.END=closed+timedelta(hours=4);bes.M=Path(z.analysis_preview)
        # Preview only, no actual test window published or started.
        preview=bes.generate(datetime.now(p.TZ)+timedelta(minutes=10),j['candidate_symbols'])
        bes.M.write_text(json.dumps(align_burst_sources(j,preview),indent=2))
    print(json.dumps({'candidates':j['candidate_symbols'],'sources':j['sources']},indent=2))
