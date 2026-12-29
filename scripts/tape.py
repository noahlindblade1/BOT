"""Screen recent Polymarket public taker flow. No trading or participant tracking."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gzip
import json
import math
import os
from pathlib import Path
import re
from statistics import median
import tempfile
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
EVENTS = 'https://gamma-api.polymarket.com/events'
TRADES = 'https://data-api.polymarket.com/v2/trades'
WINDOW = 15 * 60
LOOKBACK = 24
CATEGORIES = [('Geopolitics',{'geopolitics','military','diplomacy-ceasefire'}),
              ('Elections',{'elections','world-elections'}), ('Economics',{'economy','fed','fomc'}),
              ('Crypto',{'crypto','crypto-prices','bitcoin','ethereum'}), ('Technology',{'tech','ai','compute'}),
              ('Finance',{'finance','business'}),('Politics',{'politics'}),('Culture',{'pop-culture','movies'})]
EXCLUDED = {'sports','esports','soccer','basketball','football','nfl','nba','nhl','mlb','ufc','games'}
LIMIT = 500


def iso(epoch):
    return datetime.fromtimestamp(epoch,timezone.utc).isoformat().replace('+00:00','Z')


class Client:
    def __init__(self):
        self.lock = threading.Lock()
        self.ready = 0

    def get(self, endpoint, **params):
        url = endpoint + '?' + urlencode(params)
        for attempt in range(3):
            with self.lock:
                time.sleep(max(0, self.ready-time.monotonic()))
                self.ready = time.monotonic()+.5
            try:
                req = Request(url, headers={'Accept':'application/json','Accept-Encoding':'gzip',
                                           'User-Agent':'Market Lab research / github.com/noahlindblade1/BOT'})
                with urlopen(req,timeout=30) as response:
                    payload=response.read()
                    if response.getheader('Content-Encoding')=='gzip':
                        payload=gzip.decompress(payload)
                    return json.loads(payload)
            except HTTPError as e:
                if e.code not in (429,500,502,503,504) or attempt==2:
                    raise
                if e.code==429:
                    with self.lock:
                        self.ready=max(self.ready,time.monotonic()+max(10,int(e.headers.get('Retry-After',10))))
            except (URLError,TimeoutError):
                if attempt==2:
                    raise
            time.sleep(2**(attempt+1))


def universe(events, cap=60):
    out={}
    for e in events:
        tags={t if isinstance(t,str) else t['slug'] for t in e['tags']}
        if tags & EXCLUDED or not re.fullmatch(r'[a-zA-Z0-9._-]+', e['slug']):
            continue
        category=next((name for name,keys in CATEGORIES if keys & tags),None)
        if not category:
            continue
        valid=[]
        for m in e['markets']:
            if not (m.get('active') and not m.get('closed') and m.get('acceptingOrders')):
                continue
            if (not re.fullmatch(r'0x[0-9a-fA-F]{64}',m.get('conditionId') or '')
                    or not re.fullmatch(r'[0-9]+',str(m.get('id'))) or not m.get('question')):
                continue
            outcomes=m.get('outcomes')
            if isinstance(outcomes,str):
                outcomes=json.loads(outcomes)
            if outcomes and sorted(outcomes)==['No','Yes']:
                valid.append(m)
        if not valid:
            continue
        m=max(valid,key=lambda x:float(x.get('volume24hr') or 0))
        out[m['conditionId']]=dict(ticker='PM-'+str(m['id']),title=m['question'],category=category,
                                   url='https://polymarket.com/event/'+e['slug'])
        if len(out)>=cap:
            break
    return out


def sample(client, condition):
    data=client.get(TRADES, condition=condition, limit=LIMIT, taker_only='true')
    rows=[]
    for t in data['data']:
        stamp=t['timestamp']
        size=float(t['size'])
        if (t['condition_id']!=condition or not isinstance(stamp,int)
                or not math.isfinite(size) or size<=0 or size>=1e12
                or (rows and stamp>rows[-1][0])):
            raise ValueError('Unexpected market, timestamp, volume or sort order')
        outcome=t.get('outcome')
        side=t.get('side')
        direction='Unknown'
        if outcome in ('Yes','No') and side in ('BUY','SELL'):
            direction='YES' if (outcome=='Yes')==(side=='BUY') else 'NO'
        # Retain no account information, trade IDs, transaction hashes or prices.
        rows.append((stamp,size,direction))
    return dict(rows=rows, truncated=bool(data['pagination'].get('has_more')
                                         or data['pagination'].get('next_cursor') or len(rows)>=LIMIT))


def collect(client, markets):
    def fetch(condition):
        try:
            return condition,sample(client,condition)
        except (KeyError,ValueError,URLError,TimeoutError,OSError,TypeError) as err:
            print('Excluded',markets[condition]['ticker'],type(err).__name__,flush=True)
            return condition,None
    with ThreadPoolExecutor(max_workers=6) as pool:
        return dict(pool.map(fetch,markets))


def compare(market, data, end):
    """Score one completed interval against strictly earlier, nonempty intervals."""
    if end%WINDOW:
        raise ValueError('Window boundary must be a multiple of 15 minutes')
    start=end-WINDOW
    earliest=start-LOOKBACK*WINDOW
    rows=data['rows']
    if not rows:
        return None
    if data['truncated']:
        # Do not extrapolate the oldest bucket of a bounded page.
        earliest=max(earliest,(rows[-1][0]//WINDOW+1)*WINDOW)
    past,current=Counter(),Counter()
    n=count=0
    for stamp,size,direction in rows:
        if not earliest<=stamp<end:
            continue
        if stamp<start:
            past[stamp//WINDOW]+=size
        else:
            current[direction]+=size
            count+=1
        n+=1
    if len(past)<8 or count<3:
        return None
    volume=sum(current.values())
    baseline=median(past.values())
    side='Mixed'
    if current['Unknown']:
        side='Unknown'
    elif current['YES']>=.7*volume:
        side='YES'
    elif current['NO']>=.7*volume:
        side='NO'
    ratio=volume/baseline
    return dict(**market,start=iso(start),end=iso(end),side=side,count=count,
                volume=round(volume,4),baseline=round(baseline,4),samples=len(past),
                multiple=round(ratio,3),flagged=ratio>=3 and volume>=100),n


def screen(markets, data, end):
    rows=[]
    trades=0
    missing=0
    for cid,market in markets.items():
        if data.get(cid) is None:
            missing+=1
            continue
        result=compare(market,data[cid],end)
        if result:
            row,n=result
            trades+=n
            rows.append(row)
    if not markets or missing>len(markets)/4:
        raise ValueError('Incomplete market coverage. Previous snapshot preserved.')
    rows.sort(key=lambda r:(not r['flagged'],-r['multiple'],-r['volume'],r['ticker']))
    stats=dict(markets=len(markets),trades=trades,eligible=len(rows),
               flagged=sum(r['flagged'] for r in rows),unavailable=missing)
    return dict(asOf=iso(end),source='Polymarket · Public Data API v2',
                scope='15-minute share volume vs the median of up to 24 earlier active 15-minute windows. At least 8 comparisons and 3 current fills. Flags require 3× volume and 100 shares.',
                stats=stats,rows=rows)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=ROOT/'data/tape.json')
    args=parser.parse_args()
    # Freeze the comparison horizon before issuing any API requests.
    end=(int(time.time())-120)//WINDOW*WINDOW
    client=Client()
    events=client.get(EVENTS, limit=100,closed='false',active='true',order='volume24hr',
                      ascending='false',exclude_tag_id=1)
    markets=universe(events)
    report=screen(markets,collect(client,markets),end)
    text=json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+'\n'
    args.out.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile('w',dir=args.out.parent,encoding='utf8',delete=False) as f:
        f.write(text)
    try:
        os.replace(f.name,args.out)
    finally:
        Path(f.name).unlink(missing_ok=True)
    print(report['asOf'],report['stats'])


if __name__=='__main__':
    main()
