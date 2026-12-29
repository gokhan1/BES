"""Official announcements only, no paid news APIs or AI-generated claims."""
import json,re,time
from datetime import datetime,timezone,timedelta
from urllib.request import urlopen,Request
from urllib.parse import urlencode
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from html import unescape
KEY=re.compile(r'listing|list .*trading|delist|mainnet|testnet|upgrade|hard fork|tokenomics|unlock|governance|proposal|merged mining|security|exploit|migration|roadmap|partnership|chain launch',re.I)
IGNORE=re.compile(r'dividend|stock futures|stock[- ]related|ETF|trading competition|giveaway|candydrop|coupon|bonus|reward campaign|VIP|maintenance|deposit and withdrawal|trade and win|copy trading|price prediction',re.I)
def classify(title):
    if IGNORE.search(title):return None
    if re.search(r'delist|exploit|security|unlock',title,re.I):return 'Risk / arz'
    if re.search(r'listing|list .*trading',title,re.I):return 'Yeni listeleme'
    if KEY.search(title):return 'Proje / protokol'
    return None
def fetch(url,post=None):
    req=Request(url,data=None if post is None else json.dumps(post).encode(),headers={'Content-Type':'application/json','User-Agent':'BES-public-research/1.0'})
    with urlopen(req,timeout=20) as f:return f.read(2_000_000)
def item(source,id,title,url,stamp):
    title=unescape(re.sub('<[^>]+>','',str(title))).strip()[:300];category=classify(title)
    if not category or not str(url).startswith('https://'):return None
    return dict(id=f'{source}:{id}',source=source,category=category,title=title,url=url,published=datetime.fromtimestamp(stamp,timezone.utc).isoformat())
def bitget():
    out=[]
    for typ in ('coin_listings','symbol_delisting','security','latest_news','product_updates'):
        url='https://api.bitget.com/api/v3/public/annoucements?'+urlencode(dict(language='en_US',annType=typ,limit=10))
        j=json.loads(fetch(url))
        if j.get('code')!='00000':raise ValueError('Bitget announcements error')
        d=j['data'];rows=d.get('list',[]) if isinstance(d,dict) else d
        for x in rows:
            a=item('Bitget',x['annId'],x['annTitle'],x['annUrl'],int(x['createdTime'])/1000)
            if a:out.append(a)
    return out
def gate():
    j=json.loads(fetch('https://api.gateio.ws/api/v4/ann/list_article',{'page':'1','size':'50','lang':'en','pinned':0,'timer':'2'}))
    if j.get('code')!=0:raise ValueError('Gate announcements error')
    return [a for x in j['data']['list'] if (a:=item('Gate',x['id'],x['title'],'https://www.gate.com/announcements/article/'+str(x['id']),int(x.get('release_timestamp') or x.get('created_t') or 0)))]
def rss(name,url):
    root=ET.fromstring(fetch(url));out=[]
    for x in root.findall('.//item'):
        try:
            link=x.findtext('link');title=x.findtext('title');stamp=parsedate_to_datetime(x.findtext('pubDate')).timestamp()
            a=item(name,x.findtext('guid') or link,title,link,stamp)
            if a:out.append(a)
        except (TypeError,ValueError):continue
    return out
def scan(now=None):
    now=now or datetime.now(timezone.utc);sources={'Bitget':bitget,'Gate':gate,'Starknet forum':lambda:rss('Starknet forum','https://community.starknet.io/latest.rss'),'Ethereum Foundation':lambda:rss('Ethereum Foundation','https://blog.ethereum.org/feed.xml')}
    errors=[];items=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs={k:pool.submit(f) for k,f in sources.items()}
        for k,f in jobs.items():
            try:items+=f.result()
            except Exception as e:errors.append(f'{k}: {type(e).__name__}')
    # Only newly published items, up to 24h catch-up; state dedup avoids repeats.
    good={x['id']:x for x in items if now-timedelta(hours=24)<=datetime.fromisoformat(x['published'])<=now+timedelta(minutes=2)}
    return dict(items=sorted(good.values(),key=lambda x:x['published'],reverse=True),sources=list(sources),errors=errors)
