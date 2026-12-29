import test,{before,after} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync,existsSync,mkdtempSync,rmSync} from 'node:fs'
import {gunzipSync} from 'node:zlib'
import {tmpdir} from 'node:os'
import {fileURLToPath} from 'node:url'
import {spawnSync} from 'node:child_process'
import {join} from 'node:path'
import {compile,partition,runOne,grid,decode,trials,signFlip,start,cut} from '../scripts/sweep.mjs'
import {research,backtest} from '../engine.mjs'

const root=fileURLToPath(new URL('../',import.meta.url))
const get=file=>JSON.parse(readFileSync(join(root,file)))
const present=file=>existsSync(join(root,file))
const report=get('docs/sweep.json')
const cc=spawnSync(process.env.CXX||'g++',['--version']).status===0
const real=present('data/history.json')&&present('data/prior.json')
const archive=present('dist/sweep-runs.bin.gz')
let dir,exe
before(()=>{
  if(cc) {
    dir=mkdtempSync(join(tmpdir(),'sweep-'))
    exe=compile(join(dir,process.platform==='win32'?'test.exe':'test'))
  }
})
after(()=>{ if(dir)rmSync(dir,{recursive:true,force:true}) })

test('frozen aggregate covers the full Cartesian grid with no embedded market data',()=>{
  assert.equal(trials,2654208)
  assert.equal(report.runs,trials)
  assert.deepEqual(report.grid,grid)
  assert.equal(report.start,start)
  assert.equal(report.cut,cut)
  for(const key of ['runs','active','settled','eligible','trades','profitable','netPositive'])
    assert.equal(report[key],report.families.reduce((sum,x)=>sum+x[key],0))
  assert.ok(report.distinctPaths>0 && report.distinctPaths<=report.active)
  assert.deepEqual(report.selected,report.finalists[0])
  assert.ok(!JSON.stringify(report).match(/"(ticker|yes|no|label|title|positions|rows)"\s*:/))
  for(const [i,row] of report.finalists.entries()) {
    assert.deepEqual(row.settings,decode(row.index))
    assert.ok(row.validation.count>=20 && row.validation.activeDays>=5)
    assert.ok(!i || report.finalists[i-1].score>=row.score)
    assert.equal(row.adjustedP,Math.min(1,trials*row.rawP))
  }
  assert.throws(()=>decode(trials))
  assert.equal(signFlip([100,200,0]),.25)
})

test('validation inputs censor settlements on or after the boundary and ignore later siblings',()=>{
  const row={id:'E',ticker:'A',category:'Other',yes:.3,no:.72,at:start,settled:cut,outcome:1}
  const other={...row,ticker:'B',at:'2026-12-08T08:00:00Z'}
  const selection=rows=>partition(rows,Date.parse(start),Date.parse(cut))
  const censored=selection([row])
  assert.ok(censored.text.includes(' -1 '))
  assert.deepEqual(censored,selection([other,{...row,outcome:0,settled:'2026-12-18T14:00:00Z'}]))
})

const parity=(actual,expected)=>{
  for(const k of ['pnl','equity','count','wins','cost','fees','unsettled','maxOpen','maxDrawdown'])
    assert.equal(actual[k],expected[k],k+' differed')
}
test('native replay matches JS on simultaneous siblings, tie settlement, scarce depth and fee rounding',{skip:!cc},()=>{
  const t=h=>new Date(Date.UTC(2026,0,1)+h*3600000).toISOString()
  const rows=Array.from({length:120},(_,i)=>({
    id:'Event'+Math.floor(i/3),ticker:'T'+i,category:'Other',at:t(Math.floor(i/6)),settled:t(2+Math.floor(i/6)),
    yes:.03+((i*11)%90)/100,no:.98-((i*11)%90)/100,
    fee_rate:[.035,.07,.08][i%3],outcome:i%5===0?1:0,yes_size:5+(i%25),no_size:7+(i%40)
  }))
  for(const model of grid.model) {
    const s={bankroll:500,model,slip:.01,minEdge:0,cap:8,kelly:.2,maxExposure:.02}
    const expected=backtest(rows,s)
    assert.ok(expected.trades.length>0)
    parity(runOne(partition(rows),s,exe),expected.summary)
  }
})

test('archived grid rows and finalists match the JS engine on real validation, later, stress and earlier periods',
  {skip:!cc||!real,timeout:120000},()=>{
  const history=get('data/history.json'),prior=get('data/prior.json')
  const dev=partition(history,Date.parse(start),Date.parse(cut))
  const later=partition(history,Date.parse(cut))
  const data=archive?gunzipSync(readFileSync(join(root,'dist/sweep-runs.bin.gz'))):null
  if(data)assert.equal(data.length,trials*32)
  const indices=[0,trials-1,...report.finalists.map(x=>x.index),...Array.from({length:12},(_,i)=>(i*239479+54321)%trials)]
  for(const index of indices) {
    const s=decode(index)
    const expected=research(history,s)
    assert.equal(expected.overall.validation,start)
    assert.equal(expected.overall.cut,cut)
    const result=runOne(dev,s,exe)
    parity(result,expected.validation.summary)
    if(data){
      const pos=index*32
      assert.equal(data.readInt32LE(pos)/100,result.pnl)
      assert.equal(data.readInt32LE(pos+4)/100,result.exposure)
      assert.equal(data.readUInt16LE(pos+8),result.count)
      assert.equal(data.readFloatLE(pos+20),Math.fround(result.score))
      assert.equal(data.readBigUInt64LE(pos+24).toString(),result.fingerprint)
    }
    const finalist=report.finalists.find(x=>x.index===index)
    if(finalist){
      parity(result,finalist.validation)
      assert.equal(signFlip(result.daily),finalist.rawP)
      parity(runOne(later,s,exe),expected.test.summary)
      parity(runOne(later,{...s,slip:.02},exe),expected.stress)
      parity(finalist.test,expected.test.summary)
      parity(finalist.stress,expected.stress)
      parity(finalist.prior,backtest(prior,s).summary)
    }
  }
})
