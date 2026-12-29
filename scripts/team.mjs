// Independent hypothetical books. All money is in cents.
const START=1_000_000
const mandates=[
  {id:'stable',name:'Stable',limit:2500,ceiling:20_000,kelly:.05,spread:2,maxShares:40,stop:.02},
  {id:'target',name:'Target 10%',limit:12500,ceiling:100_000,kelly:.25,spread:5,maxShares:200,stop:.10},
  {id:'lab',name:'Lab',limit:500,ceiling:100_000,kelly:.15,spread:6,maxShares:20,stop:.10}
]
const int=Number.isSafeInteger
const usd=n=>(n<0?'-$':'$')+(Math.abs(n)/100).toFixed(2)
const fee=(n,price)=>Math.ceil(7*n*price*(100-price)/10000)
const vote=(role,ok,text)=>({role,ok,text})
const entry=(at,a,q,decision,steps)=>({at,account:a.id,ticker:String(q.ticker||'').slice(0,100),
  title:String(q.title||q.ticker||'Unknown contract').slice(0,200),decision,steps})

export function initial(){
  return {version:1,asOf:0,cycles:0,stations:0,books:0,signals:0,errors:[],reviews:[],
    brief:'Waiting for the first verified snapshot.',
    accounts:mandates.map(m=>({...m,cash:START,equity:START,peak:START,realized:0,exposure:0,
      closed:0,staleMarks:0,positions:[],seen:[],history:[]}))}
}
function balance(a){
  a.exposure=a.positions.reduce((s,h)=>s+h.cost,0)
  a.equity=a.positions.reduce((s,h)=>s+h.mark*h.qty,a.cash)
  a.staleMarks=a.positions.filter(h=>h.stale).length
  if(!int(a.equity)||!int(a.cash)||a.cash<0||a.cash+a.exposure!==START+a.realized)
    throw new Error('Cash and positions do not reconcile')
  a.peak=Math.max(a.peak,a.equity)
}
function settle(a,f,log){
  a.positions=a.positions.filter(h=>{
    const result=f.settled?.[h.ticker]
    if(result===0||result===1){
      const payout=result*100*h.qty, profit=payout-h.cost
      a.realized+=profit
      a.cash+=payout
      a.closed++
      log.push(entry(f.asOf,a,h,'Settled',[
        vote('CFO',true,`${result?'YES':'NO'} final · ${usd(payout)} payout on ${h.qty} contracts.`),
        vote('CEO',true,`${usd(profit)} realized after costs.`)
      ]))
      return false
    }
    const bid=f.marks?.[h.ticker]
    h.stale=!(int(bid)&&bid>=0&&bid<100)
    if(!h.stale){h.mark=bid;h.markAt=f.asOf}
    return true
  })
  balance(a)
}
function risk(a,q,f){
  const capital=Math.min(START+a.realized,a.equity)
  const budget=Math.min(a.limit,a.cash,Math.floor(a.ceiling*Math.min(capital,START)/START)-a.exposure)
  const veto=f.errors.length?'Incomplete feed. New entries paused.':
    a.seen.includes(q.event)?'Already traded this station and date.':
    Object.hasOwn(f.settled||{},q.ticker)?'Outcome already reported or under review.':
    a.staleMarks?'A held contract lacks a current bid.':
    a.id==='target'&&a.realized>=100_000?'10% realized target reached.':
    a.equity<=a.peak*(1-a.stop)?'Drawdown limit reached.':
    budget<1?'No remaining risk budget.':''
  return {budget,capital,check:vote('CFO',!veto,veto||`${usd(budget)} ticket limit · ${usd(a.exposure)} committed.`)}
}
function research(q,at,now){
  const lag=q.at-q.observed
  const ok=typeof q.event==='string'&&/^KXLOWT[A-Z0-9]+-\d\d[A-Z]{3}\d\d$/.test(q.event)
    &&typeof q.ticker==='string'&&q.ticker.startsWith(q.event+'-')&&/^-B-?\d{1,3}\.5$/.test(q.ticker.slice(q.event.length))
    &&[q.ask,q.bid,q.size,q.at,q.close,q.observed].every(int)
    &&q.size>0&&q.bid>0&&q.bid<q.ask&&q.ask>=53&&q.ask<=95&&q.ask-q.bid<=6
    &&q.observed>0&&lag>=900&&lag<=5400&&q.at<=at&&now-q.at<=120&&now<q.close
    &&Number.isFinite(q.p)&&Math.abs(q.p-Math.min(.985,(q.bid+q.ask)/200+.064))<1e-9
  return vote('Analyst',ok,ok?`${q.bid}–${q.ask}¢ · report ${Math.floor(lag/60)} min old. ${String(q.reason||'').slice(0,180)}`:
    'Quote, report timing, contract or weather forecast failed verification.')
}
function size(a,q,budget,capital){
  const price=q.ask+1
  for(let qty=Math.min(q.size,a.maxShares,Math.floor(budget/price));qty>=1;qty--){
    const fees=fee(qty,price),cost=qty*price+fees,unit=cost/(qty*100)
    if(cost>budget||q.p<=unit||cost>capital*a.kelly*(q.p-unit)/(1-unit))continue
    return {price,fee:fees,cost,qty}
  }
  return null
}
function challenge(a,q,order){
  if(q.ask-q.bid>a.spread)return vote('Skeptic',false,`Spread exceeds ${a.spread}¢.`)
  if(a.id==='stable'&&q.ask<70)return vote('Skeptic',false,'Stable requires a YES ask of at least 70¢.')
  const n=order.qty, stress=q.ask+2
  const margin=q.p*100-stress-fee(n,stress)/n
  const required=a.id==='stable'?1:0
  // Lab keeps the published base entry rule. Its stress result is diagnostic.
  const ok=a.id==='lab'||margin>required
  return vote('Skeptic',ok,`${margin.toFixed(2)}¢ per share at 2¢ slippage. `+
    (a.id==='lab'?'Lab tracks stress separately.':`Must exceed ${required}¢.`))
}
function review(a,q,f,now){
  const {budget,capital,check}=risk(a,q,f)
  const analyst=research(q,f.asOf,now)
  const order=check.ok&&analyst.ok?size(a,q,budget,capital):null
  const quant=vote('Quant',!!order,order?
    `${(q.p*100).toFixed(1)}% forecast · ${100*a.kelly}% Kelly · ${order.qty} share${order.qty===1?'':'s'} at ${order.price}¢ plus ${order.fee}¢ fees.`:
    check.ok&&analyst.ok?'No whole share fits Kelly after costs.':'Sizing blocked by earlier review.')
  const skeptic=order?challenge(a,q,order):vote('Skeptic',false,'No eligible order to stress.')
  const steps=[check,analyst,quant,skeptic],block=steps.find(s=>!s.ok)
  steps.push(vote('CEO',!block,block?`Pass · ${block.role} · ${block.text}`:`Paper buy ${order.qty} YES · ${usd(order.cost)} all in.`))
  const record=entry(f.asOf,a,q,block?'Pass':'Buy',steps)
  if(!block){
    a.cash-=order.cost
    a.positions.push({ticker:q.ticker,event:q.event,title:record.title,at:f.asOf,close:q.close,
      mark:q.bid,markAt:q.at,stale:false,...order})
    a.seen.push(q.event)
    balance(a)
  }
  return record
}
export function step(state,feed,now=Math.floor(Date.now()/1000)){
  const next=state==null?initial():structuredClone(state)
  if(next.version!==1||!int(now)||!int(feed?.asOf)||feed.asOf<=0||feed.asOf>now||
    now-feed.asOf>120||!Array.isArray(feed.quotes)||!Array.isArray(feed.errors))
    throw new Error('Stale or invalid paper snapshot')
  if(feed.asOf<=next.asOf)return next
  Object.assign(next,{asOf:feed.asOf,cycles:next.cycles+1,stations:feed.stations,books:feed.books,
    signals:feed.quotes.length,errors:feed.errors.map(String)})
  const log=[]
  for(const a of next.accounts){
    settle(a,feed,log)
    for(const q of feed.quotes)log.push(review(a,q||{},feed,now))
    const point={at:feed.asOf,equity:a.equity}
    if(a.history.at(-1)?.equity!==point.equity||point.at-a.history.at(-1)?.at>=3600)
      a.history=[...a.history.slice(-719),point]
  }
  // Retain a separate, bounded series of fully marked balances for close-to-close P&L.
  // Skip incomplete scans and keep daily boundary data in local 3-minute mode too.
  next.checkpoints??=[]
  if(!next.errors.length&&next.accounts.every(a=>!a.staleMarks)){
    const point={at:feed.asOf,accounts:next.accounts.map(({id,equity,realized})=>({id,equity,realized}))}
    if(Math.floor(next.checkpoints.at(-1)?.at/900)===Math.floor(point.at/900))
      next.checkpoints.pop()
    next.checkpoints=[...next.checkpoints.slice(-191),point]
  }
  const count=d=>log.filter(r=>r.decision===d).length
  const net=next.accounts.map(a=>a.name+' '+usd(a.realized)).join(', ')
  const warning=next.errors.length?'Data issue. ':next.accounts.some(a=>a.staleMarks)?'Stale marks. ':''
  next.brief=`Paper only. ${warning}Bought ${count('Buy')}, passed ${count('Pass')}, settled ${count('Settled')}. `+
    `${next.accounts.reduce((n,a)=>n+a.positions.length,0)} open. Realized P&L | ${net}.`
  next.reviews=[...log.reverse(),...next.reviews].slice(0,240)
  return next
}
