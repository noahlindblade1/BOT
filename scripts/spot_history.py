"""Rebuild intraday BTC reference observations and Kalshi bid/ask history."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta, datetime, timezone
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile
import json
import time
import numpy as np
if __package__:
    from . import history
else:
    import history

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT/'data/cache-spot'
DATES = [date(2026,11,30)+timedelta(days=i) for i in range(28)]
MINUTES = [2,6,10,13,14]


def fetch(url):
    for i in range(4):
        try:
            with urlopen(url,timeout=45) as r:
                return r.read()
        except Exception:
            if i==3:
                raise
            time.sleep(3**i)


def spot(day):
    target=CACHE/f'{day}.npy'
    if target.exists():
        return
    file=f'BTCUSDT-1s-{day}'
    uri='https://data.binance.vision/data/spot/daily/klines/BTCUSDT/1s/'+file+'.zip'
    content=fetch(uri)
    if sha256(content).hexdigest()!=fetch(uri+'.CHECKSUM').decode().split()[0]:
        raise ValueError('Spot checksum mismatch')
    with ZipFile(BytesIO(content)) as z:
        a=np.loadtxt(z.open(file+'.csv'),delimiter=',',usecols=(0,4))
    if len(a)!=86400 or not np.array_equal(a[:,0]/1e6,ts(day)+np.arange(86400)) or not np.all(a[:,1]>0):
        raise ValueError(f'Missing or invalid spot prices {day}')
    np.save(target,a[:,1])


def ts(day):
    return int(datetime.combine(day,datetime.min.time(),timezone.utc).timestamp())


def markets(day):
    p=CACHE/f'{day}.json'
    if not p.exists():
        page=history.request('markets',status='settled',series_ticker='KXBTC15M',
                             min_close_ts=ts(day)+1,max_close_ts=ts(day)+86400,limit=150)
        if not page['markets'] or page.get('cursor'):
            raise ValueError(f'Incomplete market metadata {day}')
        history.save(page['markets'],p)
    data=json.loads(p.read_bytes())
    return sorted([m for m in data if m['status']=='finalized' and m['result'] in ('yes','no')
        and ts(day)<=int(history.parse(m['open_time']).timestamp())<ts(day)+86400
        and (history.parse(m['close_time'])-history.parse(m['open_time'])).total_seconds()==900
        and m.get('strike_type')=='greater_or_equal'],key=lambda x:x['open_time'])


def candles(job):
    day,idx,group=job
    target=CACHE/f'{day}-{idx}.json'
    if not target.exists():
        start=int(history.parse(group[0]['open_time']).timestamp())
        end=int(history.parse(group[-1]['close_time']).timestamp())
        symbols=[m['ticker'] for m in group]
        try:
            page=history.request('markets/candlesticks',start_ts=start,end_ts=end,
                             market_tickers=','.join(symbols),period_interval=1)
        except HTTPError as e:
            if e.code!=400 or len(group)<2:
                raise
            half=len(group)//2
            return {**candles((day,str(idx)+'a',group[:half])),**candles((day,str(idx)+'b',group[half:]))}
        history.save({m['market_ticker']: history.compact(m['candlesticks']) for m in page['markets']},target)
    return json.loads(target.read_bytes())


def features(series,opening,decision):
    # series[i] is the closing trade of UTC second i. A ten-second delay
    # means the final permitted interval ends at decision minus 10.
    j=decision-10
    base=series[opening-60:opening].mean()
    lagged=series[j-1]
    vol=np.diff(np.log(series[j-3601:j:10]))*10000
    scale=max(.15,float(np.sqrt(np.mean(vol**2))))
    return dict(move=float(np.log(lagged/base)*10000),sigma=scale,
                short=float(np.log(lagged/series[j-61])*10000))


def build():
    CACHE.mkdir(exist_ok=True,parents=True)
    days=DATES[1:]
    with ThreadPoolExecutor(3) as pool:
        jobs=[pool.submit(spot,d) for d in DATES]
        with ThreadPoolExecutor(4) as api:
            allrows=list(api.map(markets,days))
            batches=[(d,i,m[i:i+16]) for d,m in zip(days,allrows) for i in range(0,len(m),16)]
            print(len(batches),'quote pages',flush=True)
            quotes={}
            for i,part in enumerate(api.map(candles,batches)):
                quotes.update(part)
                if i%20==0:
                    print(i,'quote calls completed',flush=True)
        for j in as_completed(jobs):
            j.result()
    records=[]
    for day,items in zip(days,allrows):
        prices=np.concatenate([np.load(CACHE/f'{d}.npy') for d in (day-timedelta(days=1),day)])
        for m in items:
            opening=int(history.parse(m['open_time']).timestamp())
            settled=history.parse(m['settlement_ts']).timestamp()
            if settled<opening+900:
                raise ValueError('Premature settlement')
            quotes_by_time={stamp:(bid,ask) for stamp,bid,ask in quotes.get(m['ticker'],[])}
            for minute in MINUTES:
                stamp=opening+60*minute
                bid,ask=quotes_by_time.get(stamp,(None,None))
                if bid is None or ask is None or not 0<float(bid)<float(ask)<1:
                    continue
                k=opening-ts(day)+86400
                records.append(dict(ticker=m['ticker'],at=stamp,settled=settled,minute=minute,
                    day=str(day),outcome=int(m['result']=='yes'),bid=float(bid),ask=float(ask),
                    **features(prices,k,k+minute*60)))
    if len(records)<8000:
        raise RuntimeError('Coverage too low to evaluate the registered experiment')
    history.save(records,ROOT/'data/spot.json')
    print('Samples',len(records),'events',len(set(r['ticker'] for r in records)))


if __name__=='__main__':
    build()
