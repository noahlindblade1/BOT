// The CLI, browser and tests use this same pure event-time simulation.
export const defaults = Object.freeze({
  bankroll:500, cap:10, kelly:0.25, minEdge:0.02, slip:0.01, maxExposure:0.2, maxSpread:.08, minTail:0, model:'auto'
})
export const models={auto:'Auto selection', global:'Market calibration', category:'Category calibration',
  shrink:'Probability shrinkage', favorite:'Favorite tilt', reversion:'Contrarian tilt', market:'Market baseline'}
const ranges={maxSpread:[0,1],minTail:[0,.5],bankroll:[1,1e7],cap:[0.01,1e6],kelly:[0,1],minEdge:[0,1],slip:[0,0.5],maxExposure:[0,1]}
export function validate(settings={}) {
  if (!settings || typeof settings!=='object' || Array.isArray(settings)) throw Error('Expected a settings object')
  for (let k of Object.keys(settings)) if (!Object.hasOwn(defaults,k)) throw Error('Unexpected setting '+k)
  const s={...defaults,...settings}
  if(typeof s.model!=='string'||!Object.hasOwn(models,s.model)) throw Error('Select a supported model')
  for (let [k,[lo,hi]] of Object.entries(ranges)) {
    if(!Number.isFinite(s[k])||s[k]<lo||s[k]>hi) throw Error(k+' must be between '+lo+' and '+hi)
  }
  return s
}
const ms=t=>Date.parse(t)
const cents=x=>Math.round(x*100)/100
const up=x=>Math.ceil(x*100-1e-8)/100
const validPrice=p=>Number.isFinite(p)&&p>0&&p<1
const book=(y,n)=>validPrice(y)&&validPrice(n)&&y+n>=1-1e-8
const mid=(y,n)=>(y+1-n)/2
export const fee=(q,p,rate=.07)=>up(q*rate*p*(1-p))
export function kelly(p,c) {
  return p>=0 && p<=1 && validPrice(c) ? Math.max(0,(p-c)/(1-c)) : 0
}
// A fill at the buffered price. Round the entire debit upward to a cent.
export function order(q,ask,slip,rate=.07) {
  const fill=ask+slip
  const fees=fee(q,fill,rate)
  return {qty:q,price:ask,fill,fees,cost:up(q*fill+fees)}
}
export function size(p,ask,settings,equity,exposure=0,depth=Infinity,rate=.07) {
  const s=validate(settings)
  const fill=ask+s.slip
  if(!validPrice(ask)||!validPrice(fill)||!Number.isFinite(p)||p<=fill||p>1||
    !(depth>=1)||!(equity>0)||!(exposure>=0)||!Number.isFinite(rate)||rate<0) return null
  const budget=Math.min(s.cap,equity*s.maxExposure-exposure,equity-exposure)
  const bestCost=fill+rate*fill*(1-fill)
  const fraction=kelly(p,bestCost)
  if(p-bestCost+1e-9<s.minEdge||fraction<=0||budget<=0||s.kelly===0) return null
  const bound=Math.min(budget,equity*s.kelly*fraction)
  // Recalculate after rounding, which matters for tiny stakes. Bound the search
  // to avoid tying up a browser with an unusually large custom bankroll.
  for(let q=Math.min(Math.floor(bound/bestCost+1e-9),Math.floor(depth),10000);q>=1;q--) {
    const o=order(q,ask,s.slip,rate), unit=o.cost/q
    const fullKelly=kelly(p,unit)
    if(o.cost<=Math.min(budget,equity*s.kelly*fullKelly)+1e-8 && p-unit+1e-9>=s.minEdge && p>unit) {
      return {...o,probability:p,fullKelly,ev:q*p-o.cost,edge:p-unit}
    }
  }
  return null
}

const logistic=x=>1/(1+Math.exp(-x))
const logit=p=>Math.log(p/(1-p))
const prior=()=>({slope:1,precision:25,n:0})
// Each settled event contributes one unit of weight across its related contracts.
function learn(a,x,y,w) {
  const p=logistic(a.slope*x)
  a.precision+=w*p*(1-p)*x*x
  a.slope=Math.min(2,Math.max(.4,a.slope+w*(y-p)*x/a.precision))
  a.n+=w
}
function state() {
  const global=prior(), groups=new Map()
  function update(r,w) {
    const x=logit(mid(r.yes,r.no))
    const local=groups.get(r.category)||prior()
    learn(global,x,r.outcome,w);learn(local,x,r.outcome,w)
    groups.set(r.category,local)
  }
  function forecast(r) {
    const m=mid(r.yes,r.no), x=logit(m), local=groups.get(r.category)||prior()
    const share=local.n/(local.n+30)
    return {market:m,global:logistic(global.slope*x),category:logistic((global.slope*(1-share)+local.slope*share)*x),
      shrink:.8*m+.1,favorite:logistic(1.35*x),reversion:logistic(.65*x)}
  }
  return {update,forecast}
}
export function prepare(rows) {
  if(!Array.isArray(rows)||!rows.length||rows.length>100000) throw Error('Expected 1–100,000 markets')
  const ids=new Set()
  for(const r of rows) {
    if(!r||['id','ticker','category','at','settled'].some(k=>typeof r[k]!=='string'||!r[k])||
       !book(r.yes,r.no)||![0,1].includes(r.outcome)||!(ms(r.at)<ms(r.settled))||
       (r.close!=null&&!(ms(r.at)<ms(r.close)))||
       (r.open_time!=null&&!(ms(r.open_time)<ms(r.at)))||
       (r.fee_rate!=null&&(!Number.isFinite(r.fee_rate)||r.fee_rate<0||r.fee_rate>1))||
       ids.has(r.ticker)) throw Error('Missing, duplicate or invalid contract '+(r?.ticker||''))
    ids.add(r.ticker)
  }
  return [...rows].sort((a,b)=>ms(a.at)-ms(b.at)||a.ticker.localeCompare(b.ticker))
}
// Group sibling outcomes by event. Ignore later entries for that event, preventing
// both an event straddling a split and use of future quotes to decide today's trade.
function dataset(raw) {
  const groups=new Map()
  for(const r of prepare(raw)) {
    if(!groups.has(r.id))groups.set(r.id,{at:r.at,id:r.id,rows:[]})
    const g=groups.get(r.id)
    if(ms(g.at)===ms(r.at))g.rows.push(r)
  }
  const events=[...groups.values()]
  for (const e of events) {
    e.settled=e.rows.reduce((a,r)=>ms(r.settled)>ms(a)?r.settled:a,e.rows[0].settled)
  }
  const ordered=[...events].sort((a,b)=>ms(a.settled)-ms(b.settled))
  const st=state()
  let i=0
  function advance(time) {
    while(i<ordered.length&&ms(ordered[i].settled)<time) {
      const e=ordered[i++]
      for (const r of e.rows)st.update(r,1/e.rows.length)
    }
  }
  for(const e of events) {
    advance(ms(e.at))
    e.rows=e.rows.map(r=>({...r,p:st.forecast(r)}))
  }
  return {events,advance,st}
}
function proposal(r,s,equity,exposure) {
  if(r.yes+r.no>1+s.maxSpread+1e-8||Math.min(r.p.market,1-r.p.market)+1e-9<s.minTail)return null
  const p=r.p[s.model]
  const yes=size(p,r.yes,s,equity,exposure,r.yes_size,r.fee_rate)
  const no=size(1-p,r.no,s,equity,exposure,r.no_size,r.fee_rate)
  if(!yes&&!no) return null
  const {id,title,ticker,category,at,series,label}=r
  return {id,title,ticker,category,at,series,label,model:s.model,side:yes?'YES':'NO',...(yes||no),market:r.p.market}
}
function choose(e,s,equity,exposure) {
  let best
  for(const r of e.rows) {
    const t=proposal(r,s,equity,exposure)
    if(t&&(!best||t.ev>best.t.ev)) best={r,t}
  }
  return best
}
// A binary book cannot have a valid crossed quote. Additionally compare the NO
// contracts on distinct outcomes of a verified mutually exclusive event.
export function arbScreen(events,s) {
  let binary=0,baskets=0,positive=0,nearest=null
  for(const e of events) {
    binary+=e.rows.length
    const nos=e.rows.filter(r=>r.exclusive===true&&r.no+s.slip<1)
      .sort((a,b)=>a.no-b.no)
    if(nos.length<2)continue
    baskets++
    let best=-Infinity
    for(let k=2;k<=Math.min(nos.length,10);k++) {
      const set=nos.slice(0,k)
      const ask=set.reduce((a,r)=>a+r.no+s.slip,0)
      const limit=Math.min(s.cap,s.bankroll*s.maxExposure)
      for(let q=Math.min(10000,Math.floor(limit/ask));q>0;q--){
        const cost=set.reduce((a,r)=>a+order(q,r.no,s.slip,r.fee_rate).cost,0)
        if(cost>limit)continue
        const net=cents(q*(k-1)-cost)/q
        best=Math.max(best,net)
        if(net>0||ask>=k-1)break
      }
    }
    if(Number.isFinite(best)&&(nearest==null||best>nearest)) nearest=best
    if(best>0)positive++
  }
  return {binary,baskets,positive,nearest}
}
function simulate(events,s,until=Infinity) {
  const pending=[],trades=[],curve=[],cats=new Map()
  let equity=s.bankroll,exposure=0,peak=equity,expected=equity,maxDrawdown=0,maxOpen=0,wins=0
  const mark=time=>curve.push({time,equity,drawdown:1-equity/peak,expected,wins,count:trades.length})
  if(events.length)mark(events[0].at)
  function settle(before) {
    while(pending.length&&ms(pending[0].r.settled)<before) {
      const {r,t}=pending.shift()
      const won=r.outcome===Number(t.side==='YES'),payout=won?t.qty:0,pnl=cents(payout-t.cost)
      equity=cents(equity+pnl);exposure=cents(exposure-t.cost);expected+=t.ev
      peak=Math.max(peak,equity);maxDrawdown=Math.max(maxDrawdown,1-equity/peak)
      wins+=Number(won)
      trades.push({...t,settled:r.settled,status:won?'won':'lost',pnl,payout,equity})
      mark(r.settled)
      const c=cats.get(r.category)
      c.count++;c.wins+=Number(won);c.pnl=cents(c.pnl+pnl);c.cost=cents(c.cost+t.cost)
    }
  }
  let brier=0,marketBrier=0,n=0
  for(const e of events) {
    settle(ms(e.at))
    for(const r of e.rows) {
      const c=cats.get(r.category)||{category:r.category,markets:0,count:0,wins:0,pnl:0,cost:0}
      c.markets++;cats.set(r.category,c)
      if(ms(r.settled)<until) {
        brier+=(r.p[s.model]-r.outcome)**2;marketBrier+=(r.p.market-r.outcome)**2;n++
      }
    }
    const bet=choose(e,s,equity,exposure)
    if(!bet)continue
    exposure=cents(exposure+bet.t.cost)
    maxOpen=Math.max(maxOpen,exposure)
    pending.push(bet)
    pending.sort((a,b)=>ms(a.r.settled)-ms(b.r.settled))
  }
  settle(until)
  const sum=k=>trades.reduce((a,t)=>a+t[k],0)
  const cost=cents(sum('cost')),pnl=cents(equity-s.bankroll),count=trades.length
  const end=events.reduce((a,e)=>Math.max(a,ms(e.settled)),0)
  return {s,trades,curve,categories:[...cats.values()].sort((a,b)=>b.markets-a.markets),
    summary:{from:events[0]?.at,until:events.length?new Date(Math.min(end,until)).toISOString():null,
      markets:n,events:events.length,count,wins,winRate:count?wins/count:null,cost,
      fees:cents(sum('fees')),slippage:cents(s.slip*sum('qty')),equity,pnl,returnPct:pnl/s.bankroll,
      roi:cost?pnl/cost:null,ev:sum('ev'),maxDrawdown,maxOpen,unsettled:pending.length,
      brier:n?brier/n:null,marketBrier:n?marketBrier/n:null}}
}
export function backtest(rows,settings={}) {
  const s=validate(settings)
  if(s.model==='auto')return research(rows,s).test
  return simulate(dataset(rows).events,s)
}
export function research(rows,settings={}) {
  const s=validate(settings),{events}=dataset(rows)
  if(events.length<10)throw Error('Need at least 10 distinct events for a chronological split')
  const start=ms(events[Math.floor(events.length*.4)].at),cut=ms(events[Math.floor(events.length*.7)].at)
  const dev=events.filter(e=>ms(e.at)>=start&&ms(e.at)<cut),test=events.filter(e=>ms(e.at)>=cut)
  if(!dev.length||!test.length)throw Error('Need distinct validation and test periods')
  const grid=[]
  for(const model of ['global','category','shrink','favorite','reversion']) {
    for(const minEdge of new Set([s.minEdge,Math.min(.99,s.minEdge+.02),Math.min(.99,s.minEdge+.04)])) {
      const {summary}=simulate(dev,{...s,model,minEdge},cut)
      grid.push({model,minEdge,...summary})
    }
  }
  // Rank on prior settlements only. Penalize drawdown and mark unresolved
  // positions at zero for selection. Never promote based on the test ranking.
  const score=r=>r.pnl-r.maxDrawdown*s.bankroll*.25-r.unsettled*s.cap
  grid.sort((a,b)=>Number(b.count>=20)-Number(a.count>=20)||score(b)-score(a))
  const winner=grid[0]
  const rule=s.model==='auto'?{...s,model:winner.model,minEdge:winner.minEdge}:s
  const validation=simulate(dev,rule,cut)
  const result=simulate(test,rule)
  const stress=simulate(test,{...rule,slip:Math.min(.5,rule.slip+.01)})
  const ok=winner.count>=20&&score(winner)>0&&result.summary.count>=30&&result.summary.pnl>0&&
    stress.summary.pnl>0&&result.summary.brier<result.summary.marketBrier
  const categories=Object.create(null)
  for(const r of rows)categories[r.category]=(categories[r.category]||0)+1
  return {test:result,validation,grid,stress:stress.summary,passed:ok&&s.model==='auto',
    arbitrage:arbScreen(events,s),overall:{raw:rows.length,used:events.reduce((a,e)=>a+e.rows.length,0),
      events:events.length,categories,start:events[0].at,validation:new Date(start).toISOString(),cut:new Date(cut).toISOString()}}
}
export function signals(history,snapshot,settings={},bankroll,exposure=0) {
  let s=validate(settings)
  const stamp=ms(snapshot.as_of)
  if(!Number.isFinite(stamp))return []
  if(s.model==='auto') {
    if(history.some(r=>ms(r.settled)>=stamp))return []
    const report=research(history,s)
    if(!report.passed)return []
    s=report.test.s
  }
  const {events,advance,st}=dataset(history.filter(r=>ms(r.at)<stamp))
  advance(stamp)
  const seen=new Set(events.map(e=>e.id)),groups=new Map()
  for(const r of snapshot.rows||[]) {
    if(r.venue!=='Kalshi'||r.kind!=='binary'||!r.event||seen.has(r.event)||!r.id||!r.category||
       !book(r.yes,r.no)||!Number.isFinite(r.yes_size)||!Number.isFinite(r.no_size)||
       !Number.isFinite(ms(r.as_of))||Math.abs(stamp-ms(r.as_of))>120000||
       !((Math.floor(ms(r.open_time)/3600000)+1)*3600000<=ms(r.as_of)&&ms(r.as_of)-ms(r.open_time)<=48*3600000&&ms(r.close)>stamp))continue
    const row={...r,id:r.event,ticker:r.id,at:r.as_of,p:st.forecast(r)}
    if(!groups.has(r.event)) groups.set(r.event,{rows:[]})
    groups.get(r.event).rows.push(row)
  }
  const out=[]
  for(const id of [...groups.keys()].sort()) {
    const pick=choose(groups.get(id),s,bankroll??s.bankroll,exposure)
    if(pick){out.push(pick.t);exposure=cents(exposure+pick.t.cost)}
  }
  return out
}

// A descriptive, seeded resampling diagnostic. This preserves within-day
// dependence, not serial dependence, and does not re-size earlier positions.
export function dailyRange(trades) {
  if(!trades.length)return null
  const daily=new Map()
  for(const t of trades) {
    const day=new Date(t.settled).toISOString().slice(0,10)
    daily.set(day,(daily.get(day)||0)+t.pnl)
  }
  let seed=42
  const days=[...daily.values()]
  const pick=()=>Math.floor(((seed=(1664525*seed+1013904223)>>>0)/4294967296)*days.length)
  const q=Array.from({length:5000},()=>days.reduce(sum=>sum+days[pick()],0)).sort((a,b)=>a-b)
  return {days:days.length,low:cents(q[125]),high:cents(q[4875])}
}
