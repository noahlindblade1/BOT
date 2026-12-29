import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync,existsSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {backtest} from '../engine.mjs'
const root=new URL('../',import.meta.url)
const bytes=f=>readFileSync(new URL(f,root))
const json=f=>JSON.parse(bytes(f))
const extension=json('docs/replication.json')
const finalists=json('docs/sweep.json').finalists

test('the additional window uses frozen rules and publishes only aggregates',()=>{
  assert.equal(extension.results.length,5)
  assert.equal(extension.events,extension.contracts)
  assert.ok(Date.parse(extension.lastSettlement)<=Date.parse('2026-11-14T00:00:00Z'))
  assert.ok(!JSON.stringify(extension).match(/"(id|ticker|label|yes|no|title|trades|positions|rows)"\s*:/))
  const byName=Object.fromEntries(extension.results.map(r=>[r.name,r]))
  for(const trial of finalists)
    assert.deepEqual(byName[trial.settings.model+'Finalist'].settings,trial.settings)
  assert.deepEqual(byName.favorite.settings,json('favorite-paper.json'))
  assert.deepEqual(byName.original.settings,{...byName.favorite.settings,model:'reversion'})
  let records=0
  for(const item of extension.results) {
    assert.equal(item.categories.reduce((a,c)=>a+c.count,0),item.standard.count)
    assert.equal(Math.round(item.categories.reduce((a,c)=>a+c.pnl,0)*100),Math.round(item.standard.pnl*100))
    records+=item.standard.count+item.stress.count
  }
  assert.equal(extension.checked,records)
})

test('archive observations reproduce the separate check under both price assumptions',
  {skip:!existsSync(new URL('data/extension.json',root))},()=>{
  const rows=json('data/extension.json')
  assert.equal(createHash('sha256').update(bytes('data/extension.json')).digest('hex'),extension.sourceSHA256)
  assert.equal(new Set(rows.map(r=>r.id)).size,rows.length)
  for(const result of extension.results) {
    for(const [condition,slip] of [['standard',.01],['stress',.02]]){
      const {summary}=backtest(rows,{...result.settings,slip})
      for(const key of ['count','wins','cost','fees','pnl','unsettled'])
        assert.equal(summary[key],result[condition][key])
    }
  }
})
