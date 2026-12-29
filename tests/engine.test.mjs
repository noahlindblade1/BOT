import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {validate,defaults,kelly,order,size,prepare,arbScreen,research,backtest} from '../engine.mjs'

const hour=3600000
const at=h=>new Date(Date.UTC(2025,0,1)+h*hour).toISOString()
const quote=(i,overrides={})=>({id:'X'+i,ticker:'X'+i+'-A',category:'Economics',title:'Fixture',
  at:at(i),settled:at(i+3),yes:.14,no:.87,outcome:i%4===0?1:0,...overrides})
const fixtures=Array.from({length:120},(_,i)=>quote(i))
test('Kelly is a budget fraction and does not create an edge',()=>{
  assert.ok(Math.abs(kelly(.6,.5)-.2)<1e-10)
  assert.equal(kelly(.5,.5),0)
  assert.equal(kelly(.95,1),0)
  assert.equal(size(.51,.50,{},500),null)
  assert.equal(size(.70,.50,{kelly:0},500),null)
})
test('debits include the price buffer and rounded fees',()=>{
  assert.deepEqual(order(5,.49,.01),{qty:5,price:.49,fill:.5,fees:.09,cost:2.59})
  const s=size(.70,.49,{},500,0,5)
  assert.equal(s.qty,5);assert.equal(s.cost,2.59)
  assert.equal(size(.70,.49,{},500,99.75,5),null)
  assert.ok(size(.70,.49,{},500).cost<=10)
})
test('malformed settings and duplicate, crossed or post-close observations fail closed',()=>{
  assert.throws(()=>validate({model:'invalid'}))
  assert.throws(()=>validate({kelly:-.2}))
  assert.throws(()=>prepare([quote(1),quote(1)]))
  assert.throws(()=>prepare([quote(1,{yes:.1})]))
  assert.throws(()=>prepare([quote(1,{settled:at(1)})]))
  assert.throws(()=>prepare([quote(1,{close:at(1)})]))
})
test('one trade per event, no financing with future wins',()=>{
  const r=backtest([quote(1),quote(1,{ticker:'X1-B'}),quote(2),quote(3)],{model:'shrink',maxExposure:.02,kelly:1})
  assert.equal(r.trades.length,1)
  assert.ok(r.summary.maxOpen<=10)
  assert.equal(r.summary.equity,500+r.trades[0].pnl)
})
test('results and event order cannot leak backward into model selection',()=>{
  const a=research(fixtures)
  const t=Date.parse(a.overall.cut)
  const altered=fixtures.map(x=>Date.parse(x.settled)>=t?{...x,outcome:1-x.outcome}:x).reverse()
  const b=research(altered)
  assert.deepEqual(a.grid,b.grid)
  assert.deepEqual(a.test.s,b.test.s)
  assert.deepEqual(a.validation,b.validation)
})
test('a benchmark midpoint does not justify buying either ask',()=>{
  const r=research(fixtures,{model:'market'})
  assert.equal(r.test.summary.count,0)
  assert.equal(r.test.summary.pnl,0)
  assert.equal(r.test.summary.brier,r.test.summary.marketBrier)
})
test('exclusive NO sets are screened but never credited as filled',()=>{
  const rows=[quote(1,{yes:.62,no:.41,exclusive:true}),quote(1,{ticker:'X1-B',yes:.61,no:.42,exclusive:true})]
  assert.equal(arbScreen([{rows}],defaults).positive,1)
  assert.equal(arbScreen([{rows:rows.map(r=>({...r,exclusive:false}))}],defaults).positive,0)
  assert.equal(arbScreen([{rows}],{...defaults,slip:.10}).positive,0)
  assert.equal(backtest(rows,{model:'market'}).summary.pnl,0)
})
test('published report has no raw orders, market quotes, or private ledgers',()=>{
  const out=JSON.parse(readFileSync(new URL('../docs/report.json',import.meta.url)))
  assert.ok(!out.base.test.trades&&!out.base.validation.trades&&!out.scan?.rows&&!out.ledger&&!out.extra?.trades)
  assert.equal(out.base.grid.length,15)
  for(const x of [out.base.test,out.base.validation,out.extra].filter(Boolean)) {
    assert.ok(Math.abs(x.s.bankroll+x.summary.pnl-x.summary.equity)<1e-6)
    assert.equal(x.categories.reduce((a,c)=>a+c.count,0),x.summary.count)
    assert.ok(Math.abs(x.categories.reduce((a,c)=>a+c.pnl,0)-x.summary.pnl)<.001)
  }
})
