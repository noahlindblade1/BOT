// Reproduce the frozen validation search with Node 22+ and a C++17 compiler.
// The outer loop's Python-free compiler path also works without OpenMP.
import {spawnSync} from 'node:child_process'
import {mkdirSync,readFileSync,writeFileSync,rmSync,statSync} from 'node:fs'
import {gzipSync} from 'node:zlib'
import {createHash} from 'node:crypto'
import {resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {endianness} from 'node:os'
import {prepare} from '../engine.mjs'
const root=fileURLToPath(new URL('../',import.meta.url))
const dir=resolve(root,'dist')
const native=resolve(dir,process.platform==='win32'?'sweep-native.exe':'sweep-native')
const schema=resolve(dir,'sweep-schema.json')
const rawFile=resolve(dir,'sweep-runs.bin')
const compFile=rawFile+'.gz'
const digest=data=>createHash('sha256').update(data).digest('hex')
const fd=x=>JSON.stringify(x,null,2)+'\n'
export const start='2026-12-07T16:00:00.000Z',cut='2026-12-16T05:00:00.000Z'
// Fixed grid. The least significant dimension (fastest index) is maxExposure.
export const grid={
  model:['shrink','favorite','reversion'],
  minEdge:[0,.0025,.005,.0075,.01,.0125,.015,.0175,.02,.0225,.025,.0275],
  maxSpread:[.01,.02,.03,.04,.05,.06,.07,.08],
  minTail:[0,.015,.025,.035,.05,.075,.1,.125],
  kelly:[.025,.05,.075,.1,.125,.15,.175,.2,.25,.3,.4,.5],
  cap:[1,2,3,4,5,6,7,8,10,12,15,20],
  maxExposure:[.01,.02,.03,.04,.05,.075,.1,.2]
}
const keys=Object.keys(grid)
export const trials=Object.values(grid).reduce((n,a)=>n*a.length,1)
export function decode(id){
  if(!Number.isInteger(id)||id<0||id>=trials)throw Error('Invalid row index')
  const config={bankroll:500,slip:.01}
  for(const name of [...keys].reverse()){
    const a=grid[name]
    config[name]=a[id%a.length]
    id=Math.floor(id/a.length)
  }
  return config
}
export function compile(output=native) {
  mkdirSync(dir,{recursive:true})
  const cc=process.env.CXX||'g++'
  const args=['-std=c++17','-O3','-ffp-contract=off',resolve(root,'scripts/sweep.cpp'),'-o',output]
  let p=spawnSync(cc,['-fopenmp',...args],{encoding:'utf8'})
  if(p.status!==0)p=spawnSync(cc,args,{encoding:'utf8'})
  if(p.status!==0) throw p.error || Error(p.stderr)
  return output
}
export function partition(rows,begin=-Infinity,until=Infinity) {
  const parsed=prepare(rows)
  const first=begin===-Infinity?Date.parse(parsed[0].at):begin
  const end=until===Infinity?1+parsed.reduce((t,r)=>Math.max(t,Date.parse(r.settled)),0):until
  const groups=new Map()
  for(const r of parsed) {
    const at=Date.parse(r.at)
    if(!groups.has(r.id))groups.set(r.id,{at,rows:[]})
    if(at===groups.get(r.id).at)groups.get(r.id).rows.push(r)
  }
  let g=0;const lines=[]
  for(const {at,rows:batch} of groups.values()) {
    if(at<first||at>=end)continue
    for(const r of batch) {
      const mid=(r.yes+1-r.no)/2, x=Math.log(mid/(1-mid))
      const settled=Math.min(end,Date.parse(r.settled))
      const y=settled<end?r.outcome:-1
      const qty=n=>Math.max(0,Math.min(10000,Math.floor(n??10000)))
      const probs=[.8*mid+.1,1/(1+Math.exp(-1.35*x)),1/(1+Math.exp(-.65*x))]
      lines.push([g,lines.length+1,at,settled,y,r.yes,r.no,r.fee_rate??.07,Math.min(mid,1-mid),
        qty(r.yes_size),qty(r.no_size),...probs].join(' '))
    }
    g++
  }
  return {text:[lines.length+' '+first+' '+end,...lines].join('\n')+'\n',events:g,markets:lines.length,
    from:new Date(first).toISOString(),until:new Date(end).toISOString()}
}
function invoke(bin,args,input){
  const out=spawnSync(bin,args,{input,encoding:'utf8',env:{...process.env,OMP_NUM_THREADS:process.env.OMP_NUM_THREADS||'8'}})
  if(out.status!==0)throw out.error || Error('Simulation failed '+(out.stderr||out.signal))
  return JSON.parse(out.stdout)
}
export function runOne(data,settings,bin=native){
  const cfg={maxSpread:.08,minTail:0,slip:.01,...settings}
  const args=[grid.model.indexOf(cfg.model),...keys.slice(1).map(k=>cfg[k]),cfg.slip]
  if(args.some(x=>!Number.isFinite(x))||args[0]<0)throw Error('Missing setting')
  const [p,count,wins,unsettled,held,cost,fees,maxOpen,maxDrawdown,score,activeDays,fingerprint,daily]=
    invoke(bin,[],data.text+args.join(' ')+'\n')
  return {count,wins,pnl:p/100,equity:(50000+p)/100,unsettled,exposure:held/100,cost:cost/100,fees:fees/100,
    maxOpen:maxOpen/100,maxDrawdown,activeDays,score,fingerprint,daily}
}
function trim({daily,fingerprint,score,...safe}){return safe}
export function signFlip(daily){
  if(daily.length>20)throw Error('Exact enumeration needs a short validation window')
  const observed=daily.reduce((a,b)=>a+b,0)
  let count=0,possibilities=2**daily.length
  for(let i=0;i<possibilities;i++){
    let sum=0
    for(let j=0;j<daily.length;j++)sum+=(i>>j&1)?daily[j]:-daily[j]
    if(sum>=observed)count++
  }
  return count/possibilities
}
function main(){
  if(endianness()!=='LE')throw Error('The packed archive requires a little-endian host')
  const read=f=>readFileSync(resolve(root,'data',f))
  const mainBytes=read('history.json'), history=JSON.parse(mainBytes)
  const dev=partition(history,Date.parse(start),Date.parse(cut))
  compile()
  const spec=keys.slice(1).map(k=>[grid[k].length,...grid[k]].join(' ')).join('\n')+'\n'
  console.log('Validation grid',trials,'configurations,',dev.events,'events and',dev.markets,'markets')
  const rows=invoke(native,[rawFile],dev.text+spec)
  const distinctPaths=rows.pop()
  if(statSync(rawFile).size!==trials*32)throw Error('Truncated archive')
  const families=rows.map(([runs,active,settled,profitable,netPositive,eligible,trades,paths,winner],i)=>
    ({model:grid.model[i],runs,active,settled,profitable,netPositive,eligible,trades,distinctPaths:paths,winner}))
  const totals={}
  for(const key of ['runs','active','settled','profitable','netPositive','eligible','trades'])
    totals[key]=families.reduce((a,b)=>a+b[key],0)
  if(totals.runs!==trials)throw Error('Grid size mismatch')
  const locked=families.filter(f=>f.winner>=0).map(f=>{
    const settings=decode(f.winner)
    const val=runOne(dev,settings)
    const rawP=signFlip(val.daily)
    return {index:f.winner,settings,validation:trim(val),score:val.score,rawP,adjustedP:Math.min(1,rawP*trials)}
  }).sort((a,b)=>b.score-a.score||a.index-b.index)
  if(!locked.length)throw Error('No finalist met the minimum validation sample')
  const lock={start,cut,validationInputDigest:digest(dev.text),grid,locked}
  writeFileSync(resolve(dir,'sweep-lock.json'),fd(lock))
  console.log('Validation-only lock',JSON.stringify({totals,distinctPaths,locked}))
  // No later or earlier P&L enters selection. Only rerun the frozen finalists.
  const priorBytes=read('prior.json'), earlier=JSON.parse(priorBytes)
  const seen=new Set(history.map(r=>r.id))
  const first=Math.min(...history.map(r=>Date.parse(r.at)))
  if(earlier.some(r=>seen.has(r.id)||Date.parse(r.settled)>=first))throw Error('Earlier window overlaps')
  const test=partition(history,Date.parse(cut)),prior=partition(earlier)
  const finalists=locked.map(f=>({...f,test:trim(runOne(test,f.settings)),
    stress:trim(runOne(test,{...f.settings,slip:.02})),prior:trim(runOne(prior,f.settings))}))
  const selected=finalists[0]
  const passed=selected.adjustedP<.05&&selected.score>0&&selected.test.count>=30&&
    selected.test.pnl>0&&selected.stress.pnl>0&&selected.prior.pnl>0
  const meta=({events,markets,from,until})=>({events,markets,from,until})
  const report={...totals,distinctPaths,start,cut,grid,families,selected,finalists,passed,
    periods:{validation:meta(dev),test:meta(test),prior:meta(prior)},
    method:'Validation-only grid. Rank by profit after reserving unresolved costs and charging 25% of peak drawdown times initial capital, divided by daily variability. Require 20 settlements on five or more UTC days. One candidate per model. Exact one-sided day sign flips use settled P&L and a Bonferroni adjustment across all settings. Short, dependent samples limit inference. Prior results are retrospective. Unique nonempty paths are estimated by fill fingerprints.'}
  const compressed=gzipSync(readFileSync(rawFile),{level:4})
  writeFileSync(compFile,compressed)
  const archive={version:1,runs:trials,bankroll:500,slip:.01,grid,order:keys,bytesPerRecord:32,
    columns:['pnl:i32 cents','exposure:i32 cents','count:u16','wins:u16','unsettled:u16','activeDays:u16',
      'maxDrawdown:f32 fraction','score:f32','pathFingerprint:u64'],byteOrder:'little endian',
    sha256:{history:digest(mainBytes),prior:digest(priorBytes),archive:digest(compressed),lock:digest(fd(lock))}}
  writeFileSync(schema,fd(archive))
  writeFileSync(resolve(root,'docs/sweep.json'),fd(report))
  rmSync(rawFile);rmSync(native)
  console.log('Finished',JSON.stringify({selected,passed,compressed:compressed.length}))
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url))main()
