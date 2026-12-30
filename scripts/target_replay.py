"""One forecast per event. Time-separated price calibration and net 10% exit replay."""
from collections import defaultdict,Counter
from datetime import datetime,timezone
from pathlib import Path
import json,math,random

ROOT=Path(__file__).resolve().parents[1]
def ts(s):return int(datetime.fromisoformat(s+'T00:00:00+00:00').timestamp())
VALID=ts('2026-12-05')
TEST=ts('2026-12-15')
END=ts('2026-12-29')+12*3600
MODELS=['Price bands','Category bands','Favorite tilt','Mean reversion','Momentum']
def fee(n,cents):return (7*n*cents*(100-cents)+9999)//10000

def groups(data):
    events=defaultdict(list)
    for r in data:events[r['id']].append(r)
    return sorted((min(r['path'][0][0] for r in rows),eid,rows) for eid,rows in events.items())

def features(rows,at):
    for r in rows:
        path=r['path']
        if path[0][0]!=at:continue
        for idx,(t,b,a) in enumerate(path[:2]):
            if t!=at+idx*3600:continue
            b=math.floor(b+1e-7)
            a=math.ceil(a-1e-7)
            if not 0<b<a<100 or a-b>5:continue
            for side in ['YES','NO']:
                bid,ask=(b,a) if side=='YES' else (100-a,100-b)
                p=(bid+ask)/200
                delta=(sum(path[0][1:])/200)
                shift=p-(delta if side=='YES' else 1-delta)
                yield r,side,idx,bid,ask,p,shift

def train(events):
    # Weight each event equally within a cell. No future labels or overlapping train events.
    cells=defaultdict(lambda:[0,0.0])
    for at,_,rows in events:
        if at>=VALID or max(r['settled'] for r in rows)>=VALID:continue
        per=defaultdict(list)
        for r,side,idx,b,a,p,_ in features(rows,at):
            if idx:continue
            y=r['y'] if side=='YES' else 1-r['y']
            for key in (('*',int(p*10)),(r['category'],int(p*10))):
                per[key].append(y-p)
        for key,vals in per.items():
            cells[key][0]+=1
            cells[key][1]+=sum(vals)/len(vals)
    return {key:(n,delta/(n+20)) for key,(n,delta) in cells.items()}

def forecast(model,p,category,shift,training):
    if model in MODELS[:2]:
        key=('*' if model==MODELS[0] else category,int(p*10))
        n,d=training.get(key,(0,0))
        if n<20:return None
        value=p+d
    elif model==MODELS[2]:
        value=p**1.7/(p**1.7+(1-p)**1.7)
    elif model in MODELS[3:]:
        if abs(shift)<.05-1e-8:return None
        value=p+(-1 if model==MODELS[3] else 1)*min(.15,max(-.15,shift*.75))
    else:raise ValueError(model)
    return min(.985,max(.015,value))

def order(p,ask,slip):
    # A fixed ten-share probe keeps models comparable. Historical depth is unknown.
    n=10
    price=ask+slip
    if not 0<price<100:return
    cost=price*n+fee(n,price)
    if 10*p*n*100+1e-8<11*cost:return
    return cost

def realize(r,side,idx,cost,slip,delay):
    path=r['path']
    n=10
    for j,(at,b,a) in enumerate(path[idx+1:],idx+1):
        if at>=r['settled']:break
        price=math.floor((b if side=='YES' else 100-a)+1e-7)-slip
        if price<1:continue
        revenue=price*n-fee(n,price)
        if revenue*10<11*cost:continue
        if delay:
            if j+1>=len(path) or path[j+1][0]!=at+3600 or at+3600>=r['settled']:continue
            _,b,a=path[j+1]
            price=math.floor((b if side=='YES' else 100-a)+1e-7)-slip
            if price<1:continue
            revenue=price*n-fee(n,price)
            if revenue*10<11*cost:continue
        return revenue-cost,True
    win=r['y'] if side=='YES' else 1-r['y']
    return n*100*win-cost,False

def replay(events,training,model,start,end,slip=1,delay=False):
    trades=[]
    for at,eid,rows in events:
        idx=int(model in MODELS[3:])
        entry=at+3600*idx
        if not start<=entry<end:continue
        best=None
        for r,side,i,bid,ask,p,shift in features(rows,at):
            if i!=idx:continue
            q=forecast(model,p,r['category'],shift,training)
            cost=order(q,ask,slip) if q is not None else None
            if cost is None:continue
            rank=(q*1000/cost,r['ticker'],side)
            if best is None or rank>best[0]:best=(rank,r,side,cost)
        if best:
            _,r,side,cost=best
            net,hit=realize(r,side,idx,cost,slip,delay)
            trades.append(dict(event=eid,ticker=r['ticker'],category=r['category'],side=side,entry=entry,
                               settled=r['settled'],cost=cost,net=net,hit=hit))
    return trades

def summary(trades):
    cost=sum(t['cost'] for t in trades)
    net=sum(t['net'] for t in trades)
    byday=defaultdict(int)
    for t in trades:byday[t['entry']//86400]+=t['net']
    rng=random.Random(1229)
    days=list(byday.values())
    lower=sorted(sum(rng.choices(days,k=len(days))) for _ in range(4000))[39] if days else None
    return dict(trades=len(trades),cost=cost,net=net,roi=round(net/cost,5) if cost else None,
                exits=sum(t['hit'] for t in trades),wins=sum(t['net']>0 for t in trades),
                days=len(days),lower=lower,byCategory=dict(Counter(t['category'] for t in trades)))

def run(data):
    events=groups(data)
    training=train(events)
    out=[]
    for model in MODELS:
        row=dict(model=model)
        for name,start,end in [('validation',VALID,TEST),('later',TEST,END)]:
            normal=replay(events,training,model,start,end)
            # Embargo unresolved validation events instead of using later outcomes to select a model.
            if name=='validation':normal=[r for r in normal if r['settled']<TEST]
            row[name]=summary(normal)
            stress=replay(events,training,model,start,end,2,True)
            if name=='validation':stress=[r for r in stress if r['settled']<TEST]
            row[name]['stress']=summary(stress)['net']
            row[name]['stressTrades']=len(stress)
        row['passed']=all(s['trades']>=50 and s['days']>=7 and s['net']>0 and s['lower']>0 and
                          s['stressTrades']>=30 and s['stress']>0 for s in (row['validation'],row['later']))
        out.append(row)
    return dict(contracts=len(data),events=len(events),categories=dict(Counter(r['category'] for r in data)),
                start=VALID,split=TEST,end=END,models=out,
                calibration=[dict(category=k,band=b,events=n,adjustment=round(d,7)) for (k,b),(n,d) in sorted(training.items()) if n>=20])
if __name__=='__main__':
    report=run(json.loads((ROOT/'data/target.json').read_text()))
    (ROOT/'docs/target.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    for r in report['models']:print(r['model'],r['passed'],r['validation'],r['later'])

