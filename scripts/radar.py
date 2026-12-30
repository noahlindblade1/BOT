"""Read-only, resumable non-sports scans. No credentials or order submission."""
import sys, re, time, json, gzip
from collections import Counter
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
from email.utils import parsedate_to_datetime
from decimal import Decimal as D
from datetime import datetime, timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import scanner as sc
try:
    from .target_replay import forecast, order, MODELS
except ImportError:
    from target_replay import forecast, order, MODELS
import math

K='https://api.elections.kalshi.com/trade-api/v2/'
P=sc.P_API+'/'
SPORT=re.compile(r'\b(?:sports?|esports?|football|baseball|basketball|soccer|hockey|boxing|tennis|golf|cricket|mma|ufc|nba|wnba|nfl|mlb|nhl|mls|epl|ncaa\w*|fifa|nascar|formula (?:one|1)|premier league|super bowl|world series|champions league|olympics?|touchdowns?|playoffs?|quarterback|nfl draft)\b',re.I)
def eligible(category,title='',tags=()):
    if not isinstance(category,str) or category.strip().lower() in ('','uncategorized','unknown'):return False
    labels=' '.join(str(x.get('slug','') if isinstance(x,dict) else x) for x in (tags or []))
    return not SPORT.search(' '.join([category,title or '',labels]).replace('_',' '))

def get(url,**params):
    path=url+'?'+urlencode(params,doseq=True,safe=',')
    req=Request(path,headers={'User-Agent':'MarketLab/2.0 (public research)','Accept-Encoding':'gzip','Cache-Control':'no-cache'})
    for attempt in range(2):
        try:
            with urlopen(req,timeout=10) as r:
                at=int(parsedate_to_datetime(r.headers['Date']).timestamp())
                body=r.read()
                if r.headers.get('Content-Encoding')=='gzip':body=gzip.decompress(body)
                if not -2<=time.time()-at<=90:raise ValueError('stale')
                return json.loads(body),at
        except HTTPError as e:
            delay=e.headers.get('Retry-After','2')
            if attempt or e.code not in (408,429,500,502,503,504) or not delay.isdigit() or int(delay)>5:raise
            time.sleep(max(1,int(delay)))
        except (OSError,ValueError):
            if attempt:raise
            time.sleep(.6)

def status(name,cursor):
    return dict(venue=name,cursor=cursor,resumed=bool(cursor),pages=0,listed=0,quoted=0,
                categories=Counter(),tight=0,watchCount=0,watch=[],skipped=0,complete=False,errors=[],lastPage=None)

def record(out,category,bid,ask,key):
    out['listed']+=1
    out['categories'][category]+=1
    try:
        if 0<float(bid)<float(ask)<1:
            out['quoted']+=1
            b,a=math.floor(float(bid)*100+1e-7),math.ceil(float(ask)*100-1e-7)
            if 0<b<a<100 and a-b<=5:
                out['tight']+=1
                # Cross-venue research diagnostic only. Do not route this to alerts or fills.
                side,price,p=('YES',a,(b+a)/200) if a+b>=100 else ('NO',100-b,1-(b+a)/200)
                estimated=forecast(MODELS[2],p,category,0,{})
                cost=order(estimated,price,1)
                if cost:
                    out['watchCount']+=1
                    out['watch'].append(dict(ticker=key,category=category,side=side,ask=price,spread=a-b))
                    out['watch']=sorted(out['watch'],key=lambda x:(x['spread'],x['ticker']))[:5]
            return True
    except (ValueError,TypeError):pass
    return False

def poly(cursor,until,fetch=get):
    offset=cursor if type(cursor)==int and 0<=cursor<=10000000 else 0
    out=status(sc.POLY,offset)
    seen=set()
    try:
        while time.monotonic()<until:
            page,at=fetch(P+'markets',active='true',closed='false',limit=500,offset=offset)
            markets=page['markets']
            before=len(seen)
            for m in markets:
                slug=m['slug']
                if slug in seen:continue
                seen.add(slug)
                category=m.get('category')
                if (not m.get('active') or m.get('closed') or m.get('archived') or m.get('status')!='MARKET_STATUS_OPEN'
                    or not eligible(category,m.get('question'),m.get('tags'))):
                    out['skipped']+=1
                    continue
                record(out,category.title(),(m.get('bestBidQuote') or {}).get('value'),(m.get('bestAskQuote') or {}).get('value'),slug)
            if markets and len(seen)==before:raise ValueError('offset stalled')
            out['pages']+=1
            out['lastPage']=at
            offset+=len(markets)
            out['cursor']=offset
            if len(markets)<500:
                out.update(cursor=0,complete=True)
                break
            time.sleep(.15)
    except Exception as e:
        out['errors'].append(sc._problem('Markets',e))
        if isinstance(e,(HTTPError,ValueError)) and getattr(e,'code',400)==400:out['cursor']=0
    return out

def kalshi(cursor,until,fetch=get):
    start=cursor if isinstance(cursor,str) and len(cursor)<1800 else ''
    out=status(sc.KALSHI,start)
    seen=set()
    past=set()
    candidates=[]
    try:
        # Series fee metadata must exist before pricing an event.
        series={x['ticker']:x for x in fetch(K+'series')[0]['series']}
        while time.monotonic()<until:
            page,at=fetch(K+'events',status='open',limit=200,with_nested_markets='true',
                           **({'cursor':out['cursor']} if out['cursor'] else {}))
            stamp=sc.stamp(datetime.fromtimestamp(at,timezone.utc))
            for e in page['events']:
                if e['event_ticker'] in seen:continue
                seen.add(e['event_ticker'])
                cat=e.get('category')
                meta=series.get(e['series_ticker'],{})
                markets=e.get('markets') or []
                if not eligible(cat,e['title'],(meta.get('tags') or [])+(meta.get('categories') or [])):
                    out['skipped']+=len(markets)
                    continue
                clean=[]
                for m in markets:
                    if m['status']!='active' or m.get('result') or not eligible(cat,m.get('title')):
                        out['skipped']+=1
                        continue
                    clean.append(m)
                    record(out,cat,m.get('yes_bid_dollars'),m.get('yes_ask_dollars'),m['ticker'])
                if len(clean)<2 or meta.get('fee_type') not in sc.FEE_TYPES:continue
                try:
                    mult=D(str(meta['fee_multiplier']))
                    if not mult.is_finite() or mult<=0:continue
                    rate=D('.07')*max(D('1'),mult)
                    if not 0<rate<=1:continue
                    for row in sc._kalshi_event(dict(e,markets=clean),stamp,rate,D(10),D('.01')):
                        if row['kind']=='basket':
                            out['baskets']=out.get('baskets',0)+1
                        if row['kind']=='basket' and row['net']>0:
                            candidates.append(row)
                except sc.BAD_DATA:
                    out['invalidEvents']=out.get('invalidEvents',0)+1
            out['pages']+=1
            out['lastPage']=at
            token=page.get('cursor')
            if not token:
                out.update(cursor='',complete=True)
                break
            if token in past or token==out['cursor']:raise ValueError('cursor stalled')
            past.add(token)
            out['cursor']=token
            time.sleep(.15)
    except Exception as e:
        out['errors'].append(sc._problem('Events',e))
        if isinstance(e,(HTTPError,ValueError)) and getattr(e,'code',400)==400:out['cursor']=''
    return out,candidates

def confirm(row,fetch=get,clock=time.time):
    """Second independent order-book read. All legs must fit at the listed limit."""
    ids=[leg['id'] for leg in row['legs']]
    if len(set(ids))!=len(ids) or not 2<=len(ids)<=6:return
    response,at=fetch(K+'markets/orderbooks',tickers=ids)
    now=int(clock())
    if not 0<=now-at<=15 or sc.parse(row['close']).timestamp()<=now+120:return
    books={b['ticker']:b['orderbook_fp'] for b in response['orderbooks']}
    if set(books)!=set(ids) or len(books)!=len(response['orderbooks']):return
    legs=[]
    for leg in row['legs']:
        book=books[leg['id']]
        yes,no=[max((D(str(p)),int(D(str(q)))) for p,q in book[x+'_dollars']) for x in ('yes','no')]
        if yes[0]+no[0]>=1 or min(yes[1],no[1])<1:return
        other=no if leg['side']=='YES' else yes
        price=1-other[0]
        if price!=D(str(leg['price'])) or other[1]<row['qty']:return
        legs.append(dict(leg,size=min(leg['size'],other[1])))
    floor=len(legs)-1 if row['basket_type']=='exclusive' else 1
    checked=sc._price_set(legs,floor,D(str(row['fee_rate'])),D(10),D('.01'))
    if not checked or checked['net']<=0 or checked['qty']!=row['qty']:return
    return dict(row,**checked,verifiedAt=at,expiresAt=at+90)

def sweep(previous,budget=158,fetch=get):
    until=time.monotonic()+budget
    cursors={s['venue']:s['cursor'] for s in previous.get('venues',[]) if 'cursor' in s}
    start=int(time.time())
    with ThreadPoolExecutor(max_workers=2) as pool:
        other=pool.submit(poly,cursors.get(sc.POLY),until,fetch)
        k,hits=kalshi(cursors.get(sc.KALSHI),until,fetch)
        p=other.result()
    for venue in [k,p]:
        prior=next((v for v in previous.get("venues",[]) if v["venue"]==venue["venue"]),{})
        venue["cycleStart"]=prior.get("cycleStart",start) if venue["resumed"] else start
        venue["lastComplete"]=int(time.time()) if venue["complete"] else prior.get("lastComplete")
        totals=Counter(prior.get("cycleCategories",{})) if venue["resumed"] else Counter()
        totals.update(venue["categories"])
        venue["cycleCategories"]=dict(totals)
    return dict(start=start,asOf=int(time.time()),venues=[k,p],positive=len(hits),
                pending=sorted(hits,key=lambda r:-r['net'])[:4])

def verify_hits(scan,fetch=get):
    pending=scan.pop('pending',[])
    scan['opportunities']=[]
    def check(row):
        try:return confirm(row,fetch)
        except Exception:return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        for r in pool.map(check,pending):
            if r:scan['opportunities'].append(r)
    return scan

if __name__=='__main__':
    req=json.load(sys.stdin)
    if 'verify' in req:result=verify_hits(req['verify'])
    else:result=sweep(req.get('previous',{}),req.get('budget',158))
    print(json.dumps(result,separators=(',',':'),allow_nan=False))

