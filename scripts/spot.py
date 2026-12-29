"""Walk-forward BTC experiments on one quote per event, with a sealed later partition."""
from pathlib import Path
from datetime import datetime, timezone
import math
import json
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
P = json.loads((ROOT/'scripts/spot-plan.json').read_text())


def midnight(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()


def observations(rows):
    seen=set()
    for r in rows:
        key=(r['ticker'],r['minute'])
        opening=r['at']-r['minute']*60
        if (key in seen or not r['ticker'].startswith(P['series']+'-') or r['minute'] not in P['minutes']
                or not midnight(r['day']) <= opening < midnight(r['day'])+86400 or opening%900
                or r['settled'] < opening+900 or not 0<r['bid']<r['ask']<1 or r['outcome'] not in [0,1]
                or not all(math.isfinite(r[x]) for x in ('sigma','move','short')) or r['sigma']<=0):
            raise ValueError('Invalid observation or repeated quote')
        seen.add(key)
    return sorted(rows,key=lambda r:r['at'])


def xrow(r):
    m=(r['bid']+r['ask'])/2
    # A final-minute average of a random walk has one third of that minute's
    # end-price variance. Only a model for a proxy, never a source of labels.
    units=((14-r['minute'])*60+20+P['lagSeconds'])/10
    z=r['move']/(r['sigma']*math.sqrt(units))
    return [1, math.log(m/(1-m)), max(-5,min(5,z)), max(-5,min(5,r['short']/r['sigma']/math.sqrt(6)))]


def fit(train,model):
    if model==P['models'][0]:
        return None
    k=3 if model==P['models'][1] else 4
    x=np.array([xrow(r)[:k] for r in train])
    y=np.array([r['outcome'] for r in train])
    base=np.zeros(k)
    base[1]=1
    b=base.copy()
    for _ in range(25):
        p=1/(1+np.exp(-np.clip(x@b,-25,25)))
        g=x.T@(p-y)+P['ridge']*(b-base)
        step=np.linalg.solve((x.T*(p*(1-p)))@x+P['ridge']*np.eye(k),g)
        b-=step
        if np.linalg.norm(step)<1e-9:
            break
    return b.tolist()


def predict(r,coef):
    x=xrow(r)
    if coef is None:
        return .5+.5*math.erf(x[2]/math.sqrt(2))
    return 1/(1+math.exp(-sum(a*b for a,b in zip(coef,x))))


def debit(r,prob,equity,exposure,edge,slip):
    if r['ask']-r['bid']>P['maxSpread']+1e-9:
        return None
    budget=min(P['cap'],equity*P['exposure']-exposure,equity-exposure)
    for side,ask,chance in [(1,r['ask'],prob),(0,1-r['bid'],1-prob)]:
        fill=round(ask+slip,6)
        if fill>=1 or chance<=fill+P['fee']*fill*(1-fill)+edge-1e-10:
            continue
        for q in range(min(10000,math.floor(budget/fill+1e-8)),0,-1):
            fees=math.ceil(P['fee']*100*q*fill*(1-fill)-1e-8)/100
            cost=math.ceil((q*fill+fees)*100-1e-8)/100
            unit=cost/q
            if unit>=chance or chance-unit+1e-9<edge:
                continue
            limit=P['kelly']*equity*(chance-unit)/(1-unit)
            if cost<=min(budget,limit)+1e-8:
                return dict(side=side,qty=q,fees=fees,cost=cost,fill=fill)
    return None


def replay(rows,rule,until,slip):
    bank=peak=P['bankroll']
    pending,done,curve=[],[],[]
    brier=benchmark=n=maxdd=loss=0
    def settle(t):
        nonlocal bank,peak,maxdd,loss
        while pending and pending[0][0]['settled']<t:
            r,o=pending.pop(0)
            pnl=round(o['qty']*int(o['side']==r['outcome'])-o['cost'],2)
            bank=round(bank+pnl,2)
            peak=max(peak,bank)
            maxdd=max(maxdd,1-bank/peak)
            loss=max(loss,peak-bank)
            done.append(dict(**o,ticker=r['ticker'],at=r['at'],settled=r['settled'],pnl=pnl,equity=bank))
    for r in rows:
        settle(r['at'])
        p=predict(r,rule['coefficients'])
        if r['settled']<until:
            brier+=(p-r['outcome'])**2
            benchmark+=((r['ask']+r['bid'])/2-r['outcome'])**2
            n+=1
        reserved=sum(o['cost'] for _,o in pending)
        order=debit(r,p,bank,reserved,rule['edge'],slip)
        if order:
            pending.append((r,order))
            pending.sort(key=lambda item:item[0]['settled'])
    settle(until)
    spent=round(sum(o['cost'] for o in done),2)
    pnl=round(bank-P['bankroll'],2)
    open_cost=round(sum(o['cost'] for _,o in pending),2)
    by_day={}
    for o in done:
        key=datetime.fromtimestamp(o['settled'],timezone.utc).date().isoformat()
        by_day[key]=round(by_day.get(key,0)+o['pnl'],2)
    return dict(count=len(done),wins=sum(t['pnl']>0 for t in done),pnl=pnl,cost=spent,
                fees=round(sum(o['fees'] for o in done),2),maxDrawdown=round(maxdd,7),
                brier=round(brier/n,9) if n else None,marketBrier=round(benchmark/n,9) if n else None,
                scored=n,days=len(by_day),daily=by_day,openCost=open_cost,score=round(pnl-.25*loss-open_cost,6)),done


def select(development):
    boundary=midnight(P['validationStart'])
    stop=midnight(P['testStart'])
    if any(r['at']>=stop for r in development):
        raise ValueError('Test inputs in model selection')
    trials=[]
    for minute in P['minutes']:
        subset=[r for r in development if r['minute']==minute]
        train=[r for r in subset if r['settled']<boundary]
        valid=[r for r in subset if r['at']>=boundary]
        if len(train)<350 or len(valid)<220:
            raise ValueError('Insufficient development coverage')
        for model in P['models']:
            coefficients=fit(train,model)
            for edge in P['minEdges']:
                rule=dict(minute=minute,model=model,coefficients=coefficients,edge=edge)
                summary,_=replay(valid,rule,stop,P['slip'])
                trials.append(dict(rule=rule,validation=summary))
    return sorted(trials,key=lambda x:(x['validation']['count']>=20,x['validation']['score']),reverse=True)


def dump(path,value):
    (ROOT/path).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf8')


def main():
    rows=observations(json.loads((ROOT/'data/spot.json').read_bytes()))
    start,cut,end=map(midnight,[P['fitStart'],P['testStart'],P['endExclusive']])
    dev=[r for r in rows if start<=r['at']<cut]
    trials=select(dev)
    lock=trials[0]
    (ROOT/'dist').mkdir(exist_ok=True)
    dump('dist/spot-selection.json',trials)
    rule=lock['rule']
    v=lock['validation']
    test=[r for r in rows if cut<=r['at']<end and r['minute']==rule['minute']]
    if len(test)<300 or {r['ticker'] for r in dev}&{r['ticker'] for r in test}:
        raise ValueError('Insufficient or overlapping final sample')
    a,orders=replay(test,rule,end,P['slip'])
    b,stress=replay(test,rule,end,P['stressSlip'])
    flags=[v['count']>=20,v['score']>0,a['count']>=30,a['pnl']>0 and b['pnl']>0,
           a['scored']>0 and a['brier']<a['marketBrier']]
    data=dict(name='Bitcoin spot',source='Kalshi and Binance BTCUSDT',trials=len(trials),plan=P,
              events=len({r['ticker'] for r in rows}),quotes=len(rows),testEvents=len(test),
              selected=rule,validation=v,test=a,stress=b,passed=all(flags),checks=dict(zip(P['checks'],flags)))
    dump('docs/spot.json',data)
    dump('dist/spot-trades.json',dict(test=orders,stress=stress))
    print(json.dumps(data,indent=2))


if __name__=='__main__':
    main()
