"""Weather robustness experiment. Run --lock before --evaluate. All records stay local."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from datetime import datetime
import hashlib
import argparse
import json
if __package__:
    from . import weather as w, weather_confirm as archive
else:
    import weather as w, weather_confirm as archive

ROOT=w.ROOT
file=ROOT/'data/season.json'
lock_file=ROOT/'dist/season-lock.json'
h=w.history


def download():
    existing, _=archive.manifest()
    cities={k.split('-')[0]:v for k,v in existing.items()}
    def page(series):
        listed=h.request('historical/markets',series_ticker=series,limit=1000)['markets']
        conditions=defaultdict(list)
        for m in listed:
            event=m['event_ticker']
            dt=event.split('-')[1]
            if dt[:5] not in ('26SEP','26OCT') or m['status']!='finalized' or m['result'] not in ('yes','no'):
                continue
            day=datetime.strptime(dt,'%y%b%d').date().isoformat()
            if '2026-09-18'<=day<='2026-10-18' and 'The Weather Company' in m['rules_primary']:
                conditions[event].append(m)
        return [m for g in conditions.values() if len(g)==6 for m in g]
    with ThreadPoolExecutor(4) as pool:
        markets={m['ticker']:m for p in pool.map(page,sorted(cities)) for m in p}
    ids={t:cities[t.split('-')[0]] for t in markets}
    print('Markets',len(ids),'cities',len(set(ids.values())),flush=True)
    if len(ids)<3000 or set(ids)&set(existing):
        raise ValueError('Overlapping or insufficient records')
    obs=w.fetch_obs(ids,'2026-09-17','2026-10-20')
    quotes={t:[] for t in ids}
    eligible=archive.prune(w.normalize(markets,quotes,obs,ids))
    print('Archive candidates',len(eligible),flush=True)
    # Filter solely on information available from weather and strike specifications.
    quotes.update(h.quotes({t:markets[t] for t in sorted(eligible)},set()))
    h.save(w.normalize(markets,quotes,obs,ids),file)




def candidates(bundle,period):
    rows=w.candidates(bundle,period,lag=900)['Low inside range']
    lookup=defaultdict(list)
    for station,at,temp,dew in bundle['observations']:
        lookup[station].append((at,temp))
    out=[]
    for row in rows:
        stamp,event,ask,ticker,obs,yes,p,mid,m=row
        reports=[x for t,x in lookup[m['station']] if m['start']<=t<=obs]
        lead=(stamp-m['start'])//3600
        spread=round(200*(ask/100-mid))
        out.append((row,lead,spread,reports[-1]-min(reports)))
    return out


def subset(rows,rule):
    out=[]
    for row,lead,spread,warming in rows:
        time,event,ask,ticker,obs,yes,p,mid,m=row
        if lead>=rule['hour'] and spread<=rule['spread'] and warming>=rule['rebound'] and ask<=rule['ask']:
            out.append((*row[:6],min(.985,mid+rule['premium']),mid,m))
    return out


def evaluate(rows,period,rule):
    series=subset(rows,rule)
    _,a,log=w.replay(series,period,1)
    _,b,stress=w.replay(series,period,2)
    return a,b,log,stress


def lock(save=True):
    recent=json.loads(w.SOURCE.read_bytes())
    earlier=json.loads(archive.PRIVATE.read_bytes())
    cases={k:candidates(d,k) for k,d in [('discovery',recent),('validation',recent),('test',recent),('confirmation',earlier)]}
    trials=[]
    # Require evidence across all previous regimes. No input from the new month.
    for values in product([10,11,12],[2,4,6],[1.5,3,5],[80,90,95],[.045,.055,.064]):
        rule=dict(zip(['hour','spread','rebound','ask','premium'],values))
        results={period:list(evaluate(rows,period,rule)[:2]) for period,rows in cases.items()}
        summary=[s for pair in results.values() for s in pair]
        worst=min(s['score'] for s in summary)
        eligible=(all(s['count']>=12 for s in summary) and results['confirmation'][0]['count']>=20
                  and results['confirmation'][0]['score']>0)
        key=(eligible,worst,sum(s['score'] for s in summary))
        trials.append((key,rule,results))
    key,selected,results=max(trials,key=lambda t:t[0])
    out=dict(eligible=key[0],trials=len(trials),settings=selected,worst=key[1],results=results)
    lock_file.parent.mkdir(exist_ok=True,parents=True)
    if save:
        h.save(out,lock_file)
    print(key,selected,{k:(v[0]['count'],v[0]['pnl'],v[1]['pnl']) for k,v in results.items()})
    return out


def attribution(trades, slip):
    """Explain actual selected fills in integer cents, without changing their sizes."""
    shares=sum(t['qty'] for t in trades)
    fees=sum(t['fee'] for t in trades)
    gross=sum(t['qty']*(100*t['won']-t['ask']) for t in trades)
    net=sum(t['pnl'] for t in trades)
    if net!=gross-shares*slip-fees:
        raise ValueError('Cost reconciliation failed')
    return dict(shares=shares, gross=gross/100, slippage=shares*slip/100,
                fees=fees/100, net=net/100)


def assess():
    frozen=json.loads(lock_file.read_text())
    if frozen!=lock(False) or frozen['eligible'] or frozen['settings']!=dict(
            hour=12, spread=4, rebound=1.5, ask=95, premium=.064):
        raise ValueError('Selection changed')
    raw=json.loads(file.read_bytes())
    known={line.split('\t')[0] for path in ('weather.tsv','weather_confirm.tsv','history_universe.tsv',
           'extension.tsv','history_prior.tsv') for line in (ROOT/'scripts'/path).read_text().splitlines()}
    if set(raw['events'])&known:
        raise ValueError('Previously used event')
    eligible=archive.prune(raw)
    if (len(raw['events'])!=744 or len(eligible)!=469
            or any(len(group)!=6 for group in raw['events'].values())
            or any(m['quotes'] for group in raw['events'].values() for m in group if m['ticker'] not in eligible)):
        raise ValueError('Archive coverage changed')
    rows=candidates(raw,'seasonal')
    test,stress,orders,other=evaluate(rows,'seasonal',frozen['settings'])
    validation=frozen['results']['confirmation'][0]
    checks=w.checks(validation,test,stress)
    checks['Minimum support in all development windows']=frozen['eligible']
    report=dict(name='Temperature filters',trials=frozen['trials'],events=len(raw['events']),
          contracts=sum(len(g) for g in raw['events'].values()),candidates=len(eligible),
          sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
          passed=all(checks.values()),checks=checks,settings=frozen['settings'],validation=validation,
          test=test,stress=stress,development=frozen['results'])
    report['attribution']=dict(test=attribution(orders,1),stress=attribution(other,2))
    earlier=json.loads(archive.PRIVATE.read_bytes())
    if set(earlier['events']) & set(raw['events']):
        raise ValueError('Prior archive overlap')
    v=json.loads(w.OUTPUT.read_bytes())['sensitivity']['validation']
    tests={'filters':dict(test=orders,stress=other)}
    fixed=[x[0] for x in rows]
    first=w.candidates(earlier,'confirmation',lag=900)['Low inside range']
    for key,window,subset_rows in [('replication','seasonal',fixed),('combined','confirmation',first+fixed)]:
        _,result,trades=w.replay(subset_rows,window,1)
        _,higher,risk=w.replay(subset_rows,window,2)
        gate=w.checks(v,result,higher)
        report[key]=dict(validation=v,test=result,stress=higher,checks=gate,passed=all(gate.values()))
        report[key]['attribution']=dict(test=attribution(trades,1),stress=attribution(risk,2))
        tests[key]=dict(test=trades,stress=risk)
        print(key,gate,result['count'],result['pnl'],higher['pnl'])
    h.save(tests,ROOT/'dist/season-orders.json')
    h.save(report,ROOT/'docs/season.json')
    print('filters',checks,test['count'],test['pnl'],stress['pnl'])
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download',action='store_true')
    parser.add_argument('--lock',action='store_true')
    parser.add_argument('--evaluate',action='store_true')
    args=parser.parse_args()
    if args.download:
        download()
    if args.lock:
        lock()
    if args.evaluate:
        assess()
