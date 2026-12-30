"""Download the existing frozen manifests, plus the first 49 hours of bid/ask paths."""
import history as h
import json, gzip, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT=Path(__file__).resolve().parents[1]/'data'
CACHE=ROOT/'cache-target'
def run():
    CACHE.mkdir(exist_ok=True)
    ids={**h.universe(True),**h.universe()}
    def read(name,url,params):
        f=CACHE/(name+'.json.gz')
        if not f.exists():
            raw=h.request(url,**params)
            with gzip.open(str(f)+'.tmp','wt') as fp:json.dump(raw,fp)
            os.replace(str(f)+'.tmp',f)
            return raw
        return json.load(gzip.open(f))
    def batch(n,ts):
        p=read('m'+str(n),'markets',dict(tickers=','.join(ts)))
        found={m['ticker']:m for m in p['markets'] if m['ticker'] in ts}
        if set(ts)!=set(found):
            missing=sorted(set(ts)-set(found))
            p=read('old'+str(n),'historical/markets',dict(tickers=','.join(missing)))
            found.update({m['ticker']:m for m in p['markets'] if m['ticker'] in missing})
        return found
    def quotes(n,job):
        start,end,ts=job
        p=read('q'+str(n),'markets/candlesticks',dict(start_ts=start,end_ts=end,period_interval=60,market_tickers=','.join(ts)))
        return {r['market_ticker']:h.compact(r['candlesticks']) for r in p['markets'] if r['market_ticker'] in ts}
    def collect(fn,batches):
        out={}
        with ThreadPoolExecutor(max_workers=8) as pool:
            fs={pool.submit(fn,n,q):n for n,q in enumerate(batches)}
            for i,f in enumerate(as_completed(fs),1):
                try:out.update(f.result())
                except Exception as e:print('Failure',fn.__name__,fs[f],str(e)[:96],flush=True)
                if i%20==0 or i==len(fs):print(fn.__name__,i,len(fs),len(out),flush=True)
        return out
    markets=collect(batch,h.batches(ids))
    jobs=list(h.current_jobs(markets,set(markets)))
    books=collect(quotes,jobs)
    data=[]
    for t in sorted(set(books)&set(markets)):
        m=markets[t]
        if m['status']!='finalized' or m['result'] not in ('yes','no') or m['event_ticker']!=ids[t]['id'] or m['market_type']!='binary' or float(m['notional_value_dollars'])!=1:continue
        start,close,settled=[int(h.parse(m[k]).timestamp()) for k in ('open_time','close_time','settlement_ts')]
        if not h.parse('2026-11-14T00:00:00Z').timestamp()<=start<settled<=h.parse(h.CUTOFF).timestamp():continue
        path=[]
        for at,bid,ask in sorted(books[t]):
            if not start<at<min(close,settled) or at>start+48*3600 or at%3600 or bid is None or ask is None:continue
            b,a=float(bid)*100,float(ask)*100
            if 0<b<a<100:path.append([at,b,a])
        if path:data.append(dict(**ids[t],start=start,settled=settled,y=int(m['result']=='yes'),path=path))
    print('Usable contracts',len(data),'of',len(ids),'markets found',len(markets),'candle records',len(books))
    (ROOT/'target.json').write_text(json.dumps(data))
if __name__=='__main__':run()
