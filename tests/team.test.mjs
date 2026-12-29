import test from 'node:test'
import assert from 'node:assert/strict'
import {initial, step} from '../scripts/team.mjs'

const at=1_798_577_169
const event='KXLOWTCHI-26DEC29',ticker=event+'-B32.5'
const sample={ticker,event,title:'Station low',ask:74,bid:72,size:19,close:at+1800,
  at,observed:at-900,p:.794,reason:'Verified weather'}
const feed=(offset=0,quotes=[sample],more={})=>({asOf:at+offset,stations:24,books:1,
  quotes,marks:{[ticker]:72},settled:{},errors:[],...more})
const run=(f=feed(),s=null)=>step(s,f,f.asOf)
const open=state=>state.accounts.map(a=>a.positions.length)
const held=[1,1,1], empty=[0,0,0]

test('three independent cash ledgers and complete decision path',()=>{
  const original=initial()
  const bought=run(feed(),original)
  assert.deepEqual(original,initial())
  assert.deepEqual(bought.accounts.map(a=>a.cash),[998550,998550,999542])
  assert.equal(bought.reviews.length,3)
  for(const r of bought.reviews){
    assert.equal(r.decision,'Buy')
    assert.deepEqual(r.steps.map(s=>s.role),['CFO','Analyst','Quant','Skeptic','CEO'])
  }
  for(const a of bought.accounts){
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
  assert.ok(s2.reviews.slice(0,3).every(r=>!r.steps[0].ok))
  const done=run(feed(10,[q],{settled:{[ticker]:1}}),s2)
  assert.deepEqual(open(done),empty)
  assert.deepEqual(open(run(feed(20,[q]),done)),empty)
})
test('final outcomes pay exactly once and only the matching ticker',()=>{
  for(const value of [0,1]){
    const s=run()
    const pending=run(feed(10,[],{settled:{[ticker]:'yes',other:1}}),s)
    assert.deepEqual(open(pending),held)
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
    assert.equal(a.staleMarks,1)
    assert.equal(a.positions[0].mark,55)
    assert.equal(a.equity,a.cash+55*a.positions[0].qty)
  }
})
test('skeptic enforces different cost hurdles and respects small book depth',()=>{
  const q={...sample,bid:52,ask:54,p:.594,size:1}
  const s=run(feed(0,[q]))
  assert.deepEqual(open(s),[0,1,1])
  assert.equal(s.reviews.find(r=>r.account==='stable').steps[3].ok,false)
  assert.equal(s.accounts[1].positions[0].qty,1)
  const wide={...sample,bid:68,ask:74,p:.774}
  assert.deepEqual(open(run(feed(0,[wide]))),[0,0,1])
})
test('intraday limits, drawdown breaks and realized goal stop new buying',()=>{
  const s=initial()
  s.accounts[1].realized=100000
  s.accounts[1].cash+=100000
  s.accounts[0].peak=1_040_000
  assert.deepEqual(open(run(feed(),s)),[0,0,1])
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
