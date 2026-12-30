import test from 'node:test'
import assert from 'node:assert/strict'
import {initial, step, exitStep, targetEntry, requiredBid} from '../scripts/team.mjs'

const at=1_798_577_169
const event='KXLOWTCHI-26DEC29',ticker=event+'-B32.5'
const sample={ticker,event,title:'Station low',ask:74,bid:72,size:19,close:at+1800,
  at,observed:at-900,p:.794,reason:'Verified weather'}
const feed=(offset=0,quotes=[sample],more={})=>({asOf:at+offset,stations:24,books:1,
  quotes,marks:{[ticker]:72},settled:{},errors:[],...more})
const run=(f=feed(),s=null)=>step(s,f,f.asOf)
const open=state=>state.accounts.map(a=>a.positions.length)
const held=[1,0,1], empty=[0,0,0]

test('three independent cash ledgers and complete decision path',()=>{
  const original=initial()
  const bought=run(feed(),original)
  assert.deepEqual(original,initial())
  assert.deepEqual(bought.accounts.map(a=>a.cash),[998550,1000000,999542])
  assert.equal(bought.reviews.length,3)
  for(const r of bought.reviews){
    assert.equal(r.decision,r.account==='target'?'Pass':'Buy')
    assert.deepEqual(r.steps.map(s=>s.role),['CFO','Analyst','Quant','Skeptic','CEO'])
  }
  for(const a of bought.accounts){
    if(a.id==='target'){assert.equal(a.exposure,0);continue}
    const p=a.positions[0]
    assert.equal(p.price,75)
    assert.equal(a.equity,a.cash+p.qty*72)
    assert.equal(p.fee,Math.ceil(p.qty*75*25*.0007))
    assert.ok(p.cost<=a.limit&&p.qty<=sample.size)
    assert.equal(a.exposure,p.cost)
    assert.equal(a.cash+a.exposure,1e6)
    assert.equal(a.realized,0)
  }
})
test('same snapshot, adjacent strikes and closed events cannot duplicate exposure',()=>{
  const s=run()
  assert.deepEqual(run(feed(),s),s)
  const q={...sample,ticker:event+'-B30.5'}
  const s2=run(feed(5,[q]),s)
  assert.deepEqual(open(s2),held)
  assert.ok(s2.reviews.slice(0,3).every(r=>r.decision==='Pass'))
  const done=run(feed(10,[q],{settled:{[ticker]:1}}),s2)
  assert.deepEqual(open(done),empty)
  assert.deepEqual(open(run(feed(20,[q]),done)),empty)
})
test('final outcomes pay exactly once and only the matching ticker',()=>{
  for(const value of [0,1]){
    const s=legacy()
    const pending=run(feed(10,[],{settled:{[ticker]:'yes',other:1}}),s)
    assert.deepEqual(open(pending),[1,1,1])
    const f=feed(1900,[],{settled:{[ticker]:value}})
    const end=run(f,pending)
    const replay=run({...f,asOf:f.asOf+1},end)
    for(const [i,a] of replay.accounts.entries()){
      const p=s.accounts[i].positions[0]
      assert.equal(a.realized,100*value*p.qty-p.cost)
      assert.equal(a.closed,1)
      assert.equal(a.equity,1e6+a.realized)
      assert.equal(a.cash,a.equity)
    }
  }
})
test('reject stale, future, spoofed, incorrect or unconfirmed input',()=>{
  assert.throws(()=>step(null,feed(),at+121))
  assert.throws(()=>step(null,feed(),at-1))
  for(const bad of [{at:at+1},{observed:at-899},{observed:at-5401},{size:0},{ask:99},{p:.795},
    {close:at},{size:1.5},{event:'KXFOOTBALL-26DEC29'},{ticker:'MISMATCH'},{bid:74}]){
    assert.deepEqual(open(run(feed(0,[{...sample,...bad}]))),empty)
  }
  assert.deepEqual(open(run(feed(0,[sample],{errors:['bad batch']}))),empty)
})
test('stale marks are flagged, last bid retained and fresh risk blocked',()=>{
  const next=run(feed(5,[],{marks:{[ticker]:55}}),run())
  const event2='KXLOWTBOS-26DEC29'
  const other={...sample,event:event2,ticker:event2+'-B32.5'}
  const stale=run(feed(10,[other],{marks:{}}),next)
  assert.deepEqual(open(stale),held)
  for(const a of stale.accounts){
    if(a.id==='target'){assert.equal(a.staleMarks,0);continue}
    assert.equal(a.staleMarks,1)
    assert.equal(a.positions[0].mark,55)
    assert.equal(a.equity,a.cash+55*a.positions[0].qty)
  }
})
test('skeptic enforces different cost hurdles and respects small book depth',()=>{
  const q={...sample,bid:52,ask:54,p:.594,size:1}
  const s=run(feed(0,[q]))
  assert.deepEqual(open(s),[0,0,1])
  assert.equal(s.reviews.find(r=>r.account==='stable').steps[3].ok,false)
  assert.equal(s.accounts[2].positions[0].qty,1)
  const wide={...sample,bid:68,ask:74,p:.774}
  assert.deepEqual(open(run(feed(0,[wide]))),[0,0,1])
})
test('intraday limits and drawdown brakes still apply without the old portfolio goal',()=>{
  const s=initial()
  s.accounts[1].realized=100000
  s.accounts[1].cash+=100000
  s.accounts[0].peak=1_040_000
  const next=run(feed(),s)
  assert.deepEqual(open(next),[0,0,1])
  assert.ok(next.reviews.find(r=>r.account==='target').steps[0].ok)
  const many=Array.from({length:100},(_,i)=>{
    const id='KXLOWTX'+i+'-26DEC29'
    return {...sample,event:id,ticker:id+'-B32.5',size:500}
  })
  const result=run(feed(0,many))
  assert.equal(result.reviews.length,240)
  for(const a of result.accounts){
    assert.ok(a.exposure<=a.ceiling)
    assert.ok(a.positions.every(p=>p.cost<=a.limit))
  }
})

test('close-to-close P&L separates valuation changes from settlement on the same trade',()=>{
  const entry=run()
  const bad=run(feed(60,[],{marks:{}}),entry)
  const missed=run(feed(300,[],{errors:['no data']}),bad)
  assert.deepEqual(missed.checkpoints,entry.checkpoints)
  const end=run(feed(1900,[],{settled:{[ticker]:1}}),missed)
  const [before,after]=end.checkpoints.map(x=>x.accounts[0])
  const net=after.equity-before.equity, realized=after.realized-before.realized
  assert.equal(net,19*(100-72))
  assert.equal(realized,19*100-1450)
  assert.equal(net-realized,1450-19*72)
  assert.deepEqual(Object.keys(after),['id','equity','realized'])
})
test('the next scan upgrades old hosted state and retains at least two days of quarter hours',()=>{
  let state=run()
  delete state.checkpoints
  for(let i=1;i<=200;i++)state=run(feed(i*900,[],{settled:{[ticker]:0}}),state)
  assert.equal(state.checkpoints.length,192)
  assert.equal(state.checkpoints.at(-1).at,at+180000)
  assert.equal(state.checkpoints[0].at,at+8100)
})

function legacy(){
  const state=run()
  const a=state.accounts[1]
  const h={...state.accounts[0].positions[0]}
  delete a.entryMin
  delete a.takeProfit
  delete a.sold
  Object.assign(a,{positions:[h],seen:[h.event],cash:1e6-h.cost,equity:1e6-h.cost+h.mark*h.qty,exposure:h.cost})
  return state
}
const exitFeed=(offset=5,book={},extra={})=>feed(offset,[],{exitBooks:{[ticker]:{bid:87,size:19,at:at+offset,...book}},...extra})
const quick=(s,f)=>exitStep(s,f,f.asOf)

test('exact expected net return threshold, including current model range',()=>{
  assert.ok(targetEntry(.55,1,50))
  assert.ok(!targetEntry(.54999,1,50))
  assert.ok(targetEntry(.551,1,50))
  let best=-Infinity
  for(let ask=53;ask<=95;ask++)for(let spread=1;spread<=6;spread++)for(let qty=1;qty<=200;qty++){
    const p=Math.min(.985,(2*ask-spread)/200+.064)
    const cost=(ask+1)*qty+Math.ceil(7*qty*(ask+1)*(99-ask)/10000)
    best=Math.max(best,p*100*qty/cost-1)
    assert.equal(targetEntry(p,qty,cost),false)
  }
  assert.ok(best>.05671&&best<.05672)
  assert.match(run().reviews.find(r=>r.account==='target').steps[3].text,/Expected net return/)
})
test('live positions migrate and sell only for a full after-cost return',()=>{
  const old=legacy()
  const held=quick(old,exitFeed(5,{bid:85}))
  assert.equal(held.accounts[1].positions.length,1)
  assert.equal(held.accounts[1].entryMin,.10)
  assert.equal(held.accounts[1].takeProfit,.10)
  assert.equal(held.accounts[1].positions[0].mark,85)
  assert.equal(held.accounts[1].positions[0].bidSize,19)
  assert.equal(held.accounts[1].positions[0].requiredBid,86)
  assert.equal(requiredBid(1,57),66)
  assert.equal(requiredBid(1,97),null)
  const missing=quick(held,exitFeed(9,{},{exitBooks:{}}))
  assert.equal(missing.accounts[1].positions[0].bidSize,null)
  assert.equal(held.accounts[1].realized,0)
  const sold=quick(held,exitFeed(10,{bid:86}))
  const a=sold.accounts[1],r=sold.reviews[0]
  assert.equal(r.decision,'Sell')
  assert.equal(r.price,85)
  assert.equal(r.fee,17)
  assert.equal(r.proceeds,1598)
  assert.equal(a.realized,148)
  assert.equal(a.cash,1000148)
  assert.equal(a.equity,a.cash)
  assert.deepEqual([a.exposure,a.closed,a.sold],[0,1,1])
  assert.deepEqual(r.steps.map(x=>x.role),['CFO','Analyst','Quant','Skeptic','CEO'])
  assert.equal(sold.asOf,old.asOf)
  assert.equal(sold.cycles,old.cycles)
  assert.deepEqual(sold.checkpoints,old.checkpoints)
  for(const i of [0,2])assert.deepEqual(sold.accounts[i],old.accounts[i])
  assert.deepEqual(quick(sold,exitFeed(10)),sold)
  assert.deepEqual(quick(sold,exitFeed(9)),sold)
  const updated=run(feed(12,[sample],{settled:{[ticker]:1}}),sold)
  assert.equal(updated.accounts[1].realized,148)
  assert.equal(updated.accounts[1].closed,1)
  assert.equal(updated.checkpoints.at(-1).accounts[1].realized,148)
  assert.equal(updated.reviews.find(r=>r.account==='target').steps[0].ok,false)
})
test('no fills from stale, mismatched, future, shallow, expired or incomplete books',()=>{
  for(const f of [exitFeed(30,{at:at+14}),exitFeed(30,{at:at+31}),exitFeed(30,{size:18}),
    exitFeed(30,{bid:99.9}),exitFeed(30,{size:20.5}),exitFeed(30,{bid:100}),exitFeed(1800),
    exitFeed(30,{},{errors:['timeout']}),exitFeed(30,{},{exitErrors:['timeout']}),exitFeed(30,{},{exitBooks:{}})]){
    for(const out of [quick(legacy(),f),run(f,legacy())]){
      assert.equal(out.accounts[1].positions.length,1)
      assert.equal(out.accounts[1].realized,0)
    }
  }
  const missed=quick(legacy(),exitFeed(30,{bid:70}))
  assert.deepEqual(quick(missed,exitFeed(25)),missed)
  assert.equal(quick(missed,exitFeed(40,{at:at+27})).accounts[1].sold,0)
})
test('settlement wins priority while the fast path never settles or buys',()=>{
  const f=exitFeed(10,{},{quotes:[sample],settled:{[ticker]:0}})
  const quickState=quick(legacy(),f)
  assert.equal(quickState.accounts[1].positions.length,1)
  assert.equal(quickState.accounts[1].realized,0)
  const full=run(f,quickState)
  assert.equal(full.accounts[1].realized,-1450)
  assert.equal(full.accounts[1].sold,0)
  const sold=run(exitFeed(10),legacy())
  assert.equal(sold.accounts[1].closed,1)
  assert.equal(sold.reviews[0].decision,'Sell')
})

test('one cent below the exit threshold holds, exactly 10% after both fees sells',()=>{
  const old=legacy(),a=old.accounts[1]
  Object.assign(a.positions[0],{qty:1,price:58,fee:2,cost:60,mark:56})
  Object.assign(a,{exposure:60,cash:999940,equity:999996})
  const under=quick(old,exitFeed(4,{bid:68,size:1}))
  assert.equal(under.accounts[1].sold,0)
  const exact=quick(under,exitFeed(20,{bid:69,size:1,at:at+5}))
  assert.equal(exact.accounts[1].realized,6)
  assert.equal(exact.reviews[0].proceeds,66)
  assert.equal(exact.reviews[0].fee,2)
})

test('a signal-only timeout cannot freeze a separately verified exit',()=>{
  const problem=['Station unavailable']
  const f=exitFeed(10,{},{errors:problem,signalErrors:problem,markErrors:[],quotes:[sample]})
  const out=run(f,legacy())
  assert.equal(out.accounts[1].sold,1)
  assert.equal(out.reviews.find(x=>x.decision==='Buy'&&x.at===f.asOf),undefined)
  for(const problemFeed of [{...f,markErrors:['bad']},{...f,signalErrors:['mismatch']}]){
    assert.equal(run(problemFeed,legacy()).accounts[1].sold,0)
  }
})
