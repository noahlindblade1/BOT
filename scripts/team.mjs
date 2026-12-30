// Independent hypothetical books. All money is in cents.
const START=1_000_000
const mandates=[
  {id:'stable',name:'Stable',limit:2500,ceiling:20_000,kelly:.05,spread:2,maxShares:40,stop:.02},
  {id:'target',name:'Target 10%',entryMin:.10,takeProfit:.10,sold:0,limit:12500,ceiling:100_000,kelly:.25,spread:5,maxShares:200,stop:.10},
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
  if(a.id==='target'&&!targetEntry(q.p,order.qty,order.cost)){
    const roi=100*(q.p*100*order.qty/order.cost-1)
    return vote('Skeptic',false,`Expected net return ${roi.toFixed(2)}% falls below 10% per trade after costs.`)
  }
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
    Object.assign(record,order,{side:'YES',forecast:q.p})
    a.cash-=order.cost
    a.positions.push({ticker:q.ticker,event:q.event,title:record.title,at:f.asOf,close:q.close,
      mark:q.bid,markAt:q.at,stale:false,...order})
    if(a.id==='target')a.positions.at(-1).requiredBid=requiredBid(order.qty,order.cost)
    a.seen.push(q.event)
    balance(a)
  }
  return record
}
export function step(state,feed,now=Math.floor(Date.now()/1000)){
  const next=migrate(state)
  const last=Math.max(next.asOf,next.exitAsOf||0)
  if(next.version!==1||!int(now)||!int(feed?.asOf)||feed.asOf<=0||feed.asOf>now||
    now-feed.asOf>120||!Array.isArray(feed.quotes)||!Array.isArray(feed.errors))
    throw new Error('Stale or invalid paper snapshot')
  if(feed.asOf<=next.asOf||feed.asOf<last)return next
  Object.assign(next,{asOf:feed.asOf,cycles:next.cycles+1,stations:feed.stations,books:feed.books,
    signals:feed.quotes.length,markErrors:feed.markErrors??feed.errors,signalErrors:feed.signalErrors??[],errors:feed.errors.map(String),exitErrors:(feed.exitErrors||[]).map(String)})
  const log=[]
  for(const a of next.accounts){
    settle(a,feed,log)
    if(a.id==='target')sales(a,feed,now,log,last,false)
    for(const q of feed.quotes)log.push(review(a,q||{},feed,now))
    recordPoint(a,feed.asOf)
  }
  // Retain a separate, bounded series of fully marked balances for close-to-close P&L.
  // Skip incomplete scans and keep daily boundary data for local runs too.
  next.checkpoints??=[]
  if(!next.markErrors.length&&next.accounts.every(a=>!a.staleMarks)){
    const point={at:feed.asOf,accounts:next.accounts.map(({id,equity,realized})=>({id,equity,realized}))}
    if(Math.floor(next.checkpoints.at(-1)?.at/900)===Math.floor(point.at/900))
      next.checkpoints.pop()
    next.checkpoints=[...next.checkpoints.slice(-191),point]
  }
  const count=d=>log.filter(r=>r.decision===d).length
  const net=next.accounts.map(a=>{
    const valid=!next.markErrors.length&&!a.staleMarks
    return a.name+' '+(valid?usd(a.equity-START):'unavailable')
  }).join(', ')
  const warning=next.errors.length?'Data issue. ':next.accounts.some(a=>a.staleMarks)?'Stale marks. ':''
  next.brief=`Paper only. ${warning}Bought ${count('Buy')}, passed ${count('Pass')}, sold ${count('Sell')}, settled ${count('Settled')}. `+
    `${next.accounts.reduce((n,a)=>n+a.positions.length,0)} open. P&L since launch | ${net}.`
  next.reviews=[...log.reverse(),...next.reviews].slice(0,240)
  return next
}

// Compare purchase cost with the expected binary payout at final settlement.
// Bid-based exits are evaluated separately, without assuming a future fill.
export function targetEntry(p,qty,cost){
  return Number.isFinite(p)&&p>=0&&p<=1&&int(qty)&&qty>0&&int(cost)&&cost>0&&
    p>=11*cost/(1000*qty)
}

function migrate(state){
  const next=state==null?initial():structuredClone(state)
  if(next.version!==1)throw new Error('Unsupported paper ledger')
  const a=next.accounts.find(x=>x.id==='target')
  Object.assign(a,{name:'Target 10%',entryMin:.10,takeProfit:.10,sold:a.sold??0})
  for(const h of a.positions)if(!a.seen.includes(h.event))a.seen.push(h.event)
  for(const r of next.reviews)if(r.account==='target'){
    for(const s of r.steps)s.text=s.text.replace('10% realized target reached.','Legacy account limit applied before per-trade rules.')
  }
  return next
}

function recordPoint(a,at){
  const point={at,equity:a.equity}
  if(a.history.at(-1)?.equity!==point.equity||point.at-a.history.at(-1)?.at>=3600)
    a.history=[...a.history.slice(-719),point]
}

// Show the first whole-cent YES bid that covers the complete position after sale costs.
export function requiredBid(qty,cost){
  if(!int(qty)||qty<1||!int(cost)||cost<1)return null
  for(let bid=2;bid<=99;bid++){
    const price=bid-1
    if(10*(qty*price-fee(qty,price))>=11*cost)return bid
  }
  return null
}

function sales(a,f,now,log,last,fast){
  for(const h of a.positions){
    h.requiredBid=requiredBid(h.qty,h.cost)
    h.bidSize=null
  }
  const marks=f.markErrors??f.errors
  if(!Array.isArray(marks)||marks.length||!Array.isArray(f.errors)||f.exitErrors?.length)return
  if(f.errors.length&&(!Array.isArray(f.signalErrors)||f.errors.length!==f.signalErrors.length||
    !f.errors.every((e,i)=>e===f.signalErrors[i])))return
  a.positions=a.positions.filter(h=>{
    const b=f.exitBooks?.[h.ticker]
    if(Object.hasOwn(f.settled||{},h.ticker)||!int(h.close)||now>=h.close||
       !int(b?.at)||b.at<=last||b.at<=h.at||b.at>f.asOf||now-b.at>15||
       !int(b.bid)||b.bid<1||b.bid>=100||!int(b.size)||b.size<1){
      if(fast)h.stale=true
      return true
    }
    h.bidSize=b.size
    h.mark=b.bid
    h.markAt=b.at
    h.stale=false
    if(b.size<h.qty||b.bid<=1)return true
    const price=b.bid-1,fees=fee(h.qty,price)
    const proceeds=price*h.qty-fees
    if(10*proceeds<11*h.cost)return true
    const profit=proceeds-h.cost
    const steps=[
      vote('CFO',true,`${h.qty} YES held · ${usd(h.cost)} total entry cost.`),
      vote('Analyst',true,`${b.bid}¢ bid · ${b.size} available · ${now-b.at}s old.`),
      vote('Quant',true,`${price}¢ after slippage · ${fees}¢ sale fee · ${usd(proceeds)} net proceeds.`),
      vote('Skeptic',true,`${(profit/h.cost*100).toFixed(2)}% net meets the 10% threshold for the entire position.`),
      vote('CEO',true,`Paper sell ${h.qty} YES · ${usd(profit)} realized after both sides' costs.`)
    ]
    log.push({...entry(f.asOf,a,h,'Sell',steps),qty:h.qty,bid:b.bid,bookAt:b.at,price,fee:fees,
      cost:h.cost,proceeds,profit})
    a.cash+=proceeds
    a.realized+=profit
    a.closed++
    a.sold++
    return false
  })
  balance(a)
}

// Faster local exit polling never fills an entry, settles a contract, or advances
// a full-book checkpoint. A new timestamp cannot make an old bid tradable.
export function exitStep(state,feed,now=Math.floor(Date.now()/1000)){
  const next=migrate(state)
  const last=Math.max(next.asOf,next.exitAsOf||0)
  if(!int(feed?.asOf)||!int(now)||feed.asOf<=last||feed.asOf>now||now-feed.asOf>15||
    !Array.isArray(feed.errors)||feed.errors.length||feed.exitErrors?.length||!feed.exitBooks)return next
  const a=next.accounts.find(x=>x.id==='target')
  const log=[]
  sales(a,feed,now,log,last,true)
  next.exitAsOf=feed.asOf
  recordPoint(a,feed.asOf)
  if(log.length){
    next.brief=`Paper only. Target sold ${log.length} position${log.length===1?'':'s'} for ${usd(log.reduce((n,r)=>n+r.profit,0))} net profit. ${a.positions.length} Target positions open.`
    next.reviews=[...log.reverse(),...next.reviews].slice(0,240)
  }
  return next
}
