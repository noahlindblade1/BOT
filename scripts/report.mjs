import {mkdirSync, readFileSync, writeFileSync, existsSync} from 'node:fs'
import {resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {research,backtest,dailyRange} from '../engine.mjs'
export const root=fileURLToPath(new URL('../',import.meta.url))
export const read=p=>readFileSync(resolve(root,p),'utf8')
const json=p=>existsSync(resolve(root,p))?JSON.parse(read(p)):null
export function scanStats(scan) {
  if(!scan)return null
  const {venues,as_of,stake_cap,slip_per_leg,rows}=scan
  const categories=new Map()
  for (const r of rows){
    const category=r.category||'Other'
    const k=category
    const c=categories.get(k)||{category,kalshi:0,poly:0,baskets:0,positive:0}
    if(r.kind==='basket')c.baskets++
    else if(r.venue==='Kalshi')c.kalshi++
    else c.poly++
    if(r.net>0)c.positive++
    categories.set(k,c)
  }
  return {as_of,stake_cap,slip_per_leg,venues,categories:[...categories.values()].sort((a,b)=>b.kalshi+b.poly-a.kalshi-a.poly)}
}
// Keep raw quotes, contract names, per-position fills and user settings out of Pages.
export function aggregate(report) {
  const result=structuredClone(report)
  for (const segment of [result.validation,result.test]) {
    delete segment.trades
    const bins=new Map()
    const start=Date.parse(segment.summary.from)
    for(const p of segment.curve) {
      const offset=Math.ceil((Date.parse(p.time)-start)/3600000)
      bins.set(offset,{...p,time:new Date(start+offset*3600000).toISOString()})
    }
    segment.curve=[...bins.values()]
  }
  return result
}
export function privateBundle() {
  return {prior:json('data/prior.json'),history:json('data/history.json'),scan:json('data/scan.json'),ledger:json('private/ledger.json')}
}
export function build(history,scan) {
  const dir=resolve(root,"dist")
  mkdirSync(dir,{recursive:true})
  const out=research(history)
  const report={base:aggregate(out),scan:scanStats(scan),scenarios:{}}
  for(const kelly of [.1,.5,1]){
    const alt=aggregate(research(history,{...out.test.s,kelly}))
    // Show the original validation leaderboard on sizing sensitivity runs.
    alt.grid=report.base.grid
    report.scenarios[kelly]=alt
  }
  const prior=json('data/prior.json')
  if (prior?.length) {
    const first=new Set(history.map(r=>r.id))
    if(prior.some(r=>first.has(r.id)||Date.parse(r.settled)>=Date.parse(out.overall.start)))throw Error('Periods overlap')
    const combined=[...prior,...history]
    const sweep=json('docs/sweep.json')
    if(sweep?.finalists) {
      const finalists=Object.fromEntries(sweep.finalists.map(({settings:rule})=>{
        const {validation,test}=research(history,rule)
        const stress=research(history,{...rule,slip:rule.slip+.01}).test
        return [rule.model,{validation,test,stress,prior:backtest(prior,rule)}]
      }))
      writeFileSync(resolve(dir,'finalists.json'),JSON.stringify(finalists,null,2)+'\n')
    }
    const fav={model:'favorite',minEdge:.02}
    const paper=backtest(combined,fav)
    writeFileSync(resolve(dir,'favorite.json'),JSON.stringify(paper,null,2)+'\n')
    const {trades, ...snapshot}=paper
    report.extra={...snapshot,range:dailyRange(trades),raw:combined.length,stress:backtest(combined,{...fav,slip:.02}).summary,
      originalWindow:research(history,fav).test.summary,originalStress:research(history,fav).stress}
    report.robustness=['global','category','shrink','favorite','reversion'].map(model=>{
      const cfg={model,minEdge:.02}
      const early=backtest(prior,cfg).summary,main=backtest(history,cfg).summary
      const stress=backtest(history,{...cfg,slip:.02}).summary
      return {model,early,main,stress}
    })
    console.table(report.robustness.map(r=>({model:r.model,prior:r.early.pnl,n:r.early.count,main:r.main.pnl,N:r.main.count,stress:r.stress.pnl})))
  }
  writeFileSync(resolve(root,'docs/report.json'),JSON.stringify(report)+'\n')
  writeFileSync(resolve(dir,'backtest.json'),JSON.stringify(out,null,2)+'\n')
  console.log(JSON.stringify({sample:out.overall,arbitrage:out.arbitrage,selected:out.test.s,validation:out.validation.summary,
    test:out.test.summary,stress:out.stress,passed:out.passed},null,2))
  return report
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)) {
  const {history,scan}=privateBundle()
  build(history,scan)
}
