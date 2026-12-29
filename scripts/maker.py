"""Frozen-grid ETH maker replay. Uses integer cents and separates fitting from both later slices."""

from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
import heapq
from itertools import product
import json
from pathlib import Path
from statistics import stdev
from typing import NamedTuple

import numpy as np

if __package__:
    from .maker_history import ROOT, CACHE, DAYS, ts, markets, candles, history
else:
    from maker_history import ROOT, CACHE, DAYS, ts, markets, candles, history

DIST = ROOT/'dist'
PROTOCOL = 'ab77089c2dbd3b48e2ab75790c2f0b9942eb9edfb789d98fb6888773dc81686e'
CAPITAL = 50000


class Rule(NamedTuple):
    minute: int
    offsetCents: int
    length: int
    spreadCents: int
    tailCents: int


def rules():
    for row in product([1,3,5,7,9,11],[0,1,2,4,6,9,12,16],[1,2,3,5],[1,2,4],[20,35]):
        if row[0]+1+row[2]<=14:
            yield Rule(*row)


def ticks(x):
    if x is None:
        return None
    value = Decimal(x)*10000
    if not 0<=value<=10000 or int(value)!=value:
        raise ValueError('Invalid market price')
    return int(value)


def extract(m, raw):
    opening = history.parse(m['open_time']).timestamp()
    settled = history.parse(m['settlement_ts']).timestamp()
    if settled<opening+900:
        raise ValueError('Settlement precedes close')
    if not any(Decimal(r['start'])<=Decimal('.10') and Decimal(r['end'])>=Decimal('.90')
               and Decimal(r['step'])==Decimal('.01') for r in m['price_ranges']):
        raise ValueError('Unexpected tick grid')
    bars = {}
    for row in raw:
        elapsed = row['end_period_ts']-opening
        if not 0<elapsed<=840:
            continue
        minute = int(elapsed/60)
        if elapsed%60 or minute in bars:
            raise ValueError('Misaligned candle')
        quote = tuple(ticks(row[k].get('close_dollars')) for k in ('yes_bid','yes_ask'))
        trades = row.get('price') or {}
        lo,hi = [ticks(trades.get(k+'_dollars')) for k in ('low','high')]
        if Decimal(row['volume_fp'])<2:
            lo=hi=None
        elif lo is None or hi is None or lo>hi:
            raise ValueError('Invalid OHLC')
        bars[minute] = (*quote,lo,hi)
    return dict(ticker=m['ticker'], time=int(opening), settled=settled, day=m['settlement_ts'][:10],
                yes=m['result']=='yes', bars=bars)


def load(days):
    rows=[]
    for day in days:
        ms=markets(day)
        for i in range(0,len(ms),16):
            batch=ms[i:i+16]
            raw=candles((day,i,batch))
            rows.extend(extract(m,raw[m['ticker']]) for m in batch)
    if len({r['ticker'] for r in rows})!=len(rows) or len(rows)<80*len(days):
        raise ValueError('Repeated identifier or insufficient exchange coverage')
    return rows


def bids(bars, rule):
    m, off, length, minimum, tail=rule
    quote=bars.get(m)
    next_quote=bars.get(m+1)
    if not quote or not next_quote:
        return
    b,a=quote[:2]
    rb,ra=next_quote[:2]
    if any(x is None or not 0<x<10000 for x in (b,a,rb,ra)):
        return
    if b>=a or rb>=ra or a-b<minimum*100 or not 200*tail<=b+a<=200*(100-tail):
        return
    y,n=b//100-off, (10000-a)//100-off
    if min(y,n)<12 or max(y,n)>88 or y+n+2>=100:
        return
    if y*100>=ra or n*100>=10000-rb:
        return
    return y,n


def fills(bars, rule, prices, through):
    start=rule.minute+1
    yes,no=prices
    y=n=None
    for minute in range(start+1,start+rule.length+1):
        if minute not in bars:
            raise ValueError('Missing candle while orders are active')
        _,_,lo,hi=bars[minute]
        if lo is not None and y is None and lo<=(yes-through)*100:
            y=minute
        if hi is not None and n is None and hi>=(100-no+through)*100:
            n=minute
    return y,n


def replay(events, rule, start, stop, through=1, fee=1, ledger=None):
    begin,cutoff=ts(start),ts(stop)
    days={str(start+timedelta(days=i)):0 for i in range((stop-start).days)}
    pending=[]
    active=set()
    balance=peak=CAPITAL
    max_loss=fees=cost=locked=max_locked=posted=both=single=wins=paired_profit=0
    drawdown=0.
    def release(until):
        nonlocal balance,peak,max_loss,fees,cost,locked,both,single,wins,paired_profit,drawdown
        while pending and pending[0][0]<until:
            _,_,reserved,r,p,q=heapq.heappop(pending)
            locked-=reserved
            count=sum(x is not None for x in q)
            if not count:
                continue
            spent=sum(price for price,t in zip(p,q) if t is not None)+fee*count
            payout=100 if q[0 if r['yes'] else 1] is not None else 0
            net=payout-spent
            if count==2:
                both+=1
                paired_profit+=net
            else:
                single+=1
            wins+=net>0
            cost+=spent
            fees+=count*fee
            balance+=net
            days[r["day"]]+=net
            active.add(r["day"])
            peak=max(peak,balance)
            max_loss=max(max_loss,peak-balance)
            drawdown=max(drawdown,1-balance/peak)
            if ledger is not None:
                ledger.append(dict(ticker=r['ticker'],settled=r['settled'],posted=r['time']+(rule.minute+1)*60,
                    yesCents=p[0],noCents=p[1],yesMinute=q[0],noMinute=q[1],
                    reserved=reserved/100,cost=spent/100,fees=fee*count/100,pnl=net/100,equity=balance/100))
    for r in events:
        when=r['time']+(rule.minute+1)*60
        if not begin<=when<cutoff:
            raise ValueError('Observation outside evaluation dates')
        release(when)
        p=bids(r['bars'],rule)
        if p is None:
            continue
        reserved=sum(p)+2*fee
        if balance-locked<reserved:
            continue
        locked+=reserved
        max_locked=max(max_locked,locked)
        posted+=1
        q=fills(r['bars'],rule,p,through)
        heapq.heappush(pending,(r['settled'],r['ticker'],reserved,r,p,q))
    release(cutoff)
    pnl=balance-CAPITAL
    adjusted=pnl-locked-.25*max_loss
    score=adjusted-(stdev(days.values())*len(days)**.5 if len(days)>1 else 0)
    return dict(count=both+single, wins=wins, posted=posted, paired=both, oneSided=single,
        pending=len(pending), pnl=pnl/100, cost=cost/100, fees=fees/100, maxDrawdown=drawdown,
        maxDrawdownDollars=max_loss/100, reserved=locked/100, peakReserved=max_locked/100,
        adjusted=round(adjusted/100,5), score=round(score/100,6), through=through, feeCents=fee,
        pairedPnl=paired_profit/100, oneSidedPnl=(pnl-paired_profit)/100,
        activeDays=len(active), daily={day:net/100 for day,net in days.items()})


def save(path, payload):
    path.write_text(json.dumps(payload,indent=2,allow_nan=False)+'\n', encoding='utf8')


def fit(rows):
    if sha256(Path(__file__).with_suffix('.md').read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=PROTOCOL:
        raise ValueError('Rule protocol differs from frozen document')
    DIST.mkdir(exist_ok=True)
    trials=[]
    for rule in rules():
        base,stress=[replay(rows,rule,DAYS[0],DAYS[10],t,t) for t in (1,2)]
        eligible=all(run['count']>=40 and run['activeDays']>=5 for run in (base,stress))
        trials.append(dict(rule=rule._asdict(), eligible=eligible,score=min(base['score'],stress['score']),
                           base=base,stress=stress))
    save(DIST/'maker-grid.json',trials)
    winner=max((r for r in trials if r['eligible']),key=lambda r:r['score'])
    lock=dict(**winner, protocol=PROTOCOL, trials=len(trials), eligibleTrials=sum(t['eligible'] for t in trials),
              fitDigest=sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest())
    path=DIST/'maker-lock.json'
    if path.exists() and json.loads(path.read_bytes())!=lock:
        raise ValueError('Selection changed. Preserve the existing result before repeating.')
    save(path,lock)
    return lock


def sample(days):
    values=np.array(list(days.values()))
    n=len(values)
    starts=np.random.default_rng(20261229).integers(0,n,(50000,(n+1)//2))
    indices=(starts[:,:,None]+np.arange(2)).reshape(50000,-1)[:,:n]%n
    profits=values[indices].sum(axis=1)
    return dict(paths=len(profits),p05=round(float(np.quantile(profits,.05)),2),
                p95=round(float(np.quantile(profits,.95)),2), lossRate=float(np.mean(profits<-1e-8)))


def main():
    training=load(DAYS[:10])
    lock=fit(training)
    print('Frozen',lock['rule'],lock['score'],flush=True)
    rule=Rule(**lock['rule'])
    validation=load(DAYS[10:17])
    later=load(DAYS[17:])
    records={}
    def segment(label,rows,first,last,ticks,fee):
        records[label]=[]
        return replay(rows,rule,first,last,ticks,fee,records[label])
    v=segment('validation',validation,DAYS[10],DAYS[17],1,1)
    w=segment('validationStress',validation,DAYS[10],DAYS[17],2,2)
    def test(name,t,f):
        return segment(name,later,DAYS[17],date(2026,12,29),t,f)
    a=test('test',1,1)
    b=test('stress',2,2)
    c=test('feeOnly',1,2)
    d=test('depthOnly',2,1)
    boot=sample(a['daily'])
    checks={
        'Positive fit after risk penalty':lock['score']>0,
        'At least 20 validation fills':v['count']>=20,
        'Positive adjusted validation':v['adjusted']>0,
        'Positive stressed validation':w['pnl']-w['reserved']>0,
        'At least 30 later fills':a['count']>=30,
        'Positive later profit':a['pnl']-a['reserved']>0,
        'Positive two-tick and fee stress':b['pnl']-b['reserved']>0,
        'Positive with 10% off paired gains':a['pnl']-.1*a['pairedPnl']-a['reserved']>0,
        'Positive fifth percentile of daily resamples':boot['p05']>0,
    }
    result=dict(name='ETH passive spread', events=len(training)+len(validation)+len(later),
        trials=lock['trials'], settings=lock['rule'], protocol=PROTOCOL,
        fit=lock['base'], fitStress=lock['stress'], validation=v, validationStress=w, test=a, stress=b,
        feeOnly=c, depthOnly=d, resampling=boot, passed=all(checks.values()), checks=checks,
        limits='Minute trade ranges cannot establish execution, queue priority or simultaneous acceptance. '
               'One-sided fills settle at the binary payout. Daily resampling uses only the observed period.')
    save(DIST/'maker-fills.json',records)
    save(ROOT/'docs/maker.json',result)
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
