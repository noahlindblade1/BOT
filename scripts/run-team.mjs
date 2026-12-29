import {execFileSync} from 'node:child_process'
import {readFileSync,writeFileSync,mkdirSync,existsSync,renameSync,openSync,closeSync,rmSync} from 'node:fs'
import {setTimeout as wait} from 'node:timers/promises'
import {intervalSeconds,nextSlot} from './clock.mjs'
import {step,exitStep} from './team.mjs'
import {fileURLToPath} from 'node:url'
process.chdir(fileURLToPath(new URL('../',import.meta.url)))
const output='private/team.json'
const loop=process.argv.includes('--loop')
const cloud=process.argv.includes('--hosted')
const seconds=intervalSeconds(process.env.MARKET_LAB_INTERVAL)
mkdirSync('private',{recursive:true,mode:0o700})
const quick=process.argv.includes('--exits-only')
if(quick&&(loop||cloud))throw Error('A single exit check requires a local ledger')
let watching=false
async function run(exitsOnly=false){
  const lock='private/team.lock'
  const file=openSync(lock,'wx',0o600)
  try{
    writeFileSync(file,String(process.pid))
    const state=existsSync(output)?JSON.parse(readFileSync(output)):null
    if(cloud&&!state)throw Error('The hosted ledger must be explicitly seeded')
    const tickers=[...new Set(state?.accounts.flatMap(a=>a.positions.map(p=>p.ticker))||[])]
    const target=[...new Set(state?.accounts.find(a=>a.id==='target')?.positions.map(p=>p.ticker)||[])]
    watching=target.length>0
    if(exitsOnly&&!watching)return
    const feed=JSON.parse(execFileSync(process.env.PYTHON||'python3',['scripts/agent_feed.py'],{
      input:JSON.stringify({open:exitsOnly?target:tickers,target,exitsOnly}),encoding:'utf8',timeout:exitsOnly?12000:55000,killSignal:'SIGKILL',maxBuffer:2**22,
      env:{...process.env,PYTHONIOENCODING:'utf-8'}
    }))
    const next=exitsOnly?exitStep(state,feed):step(state,feed)
    if(exitsOnly&&next.exitAsOf===state.exitAsOf){
      console.warn('No fresh Target exit check available.')
      return
    }
    watching=next.accounts.some(a=>a.id==='target'&&a.positions.length)
    if(feed.markets&&Object.keys(feed.markets).length)next.listings={asOf:feed.asOf,markets:feed.markets}
    next.interval=seconds
    next.source=cloud?'hosted':'local'
    writeFileSync(output+'.tmp',JSON.stringify(next)+'\n',{mode:0o600})
    renameSync(output+'.tmp',output)
    if(exitsOnly)console.log(new Date(next.exitAsOf*1000).toISOString(),'Target exit check |',next.accounts.find(a=>a.id==='target').positions.filter(h=>h.bidSize!=null).length,'verified bids on remaining positions |',next.accounts.find(a=>a.id==='target').positions.length,'open')
    else console.log(new Date(next.asOf*1000).toISOString(),next.brief)
    if(next.errors?.length)console.warn('Some quotes were unavailable. Check the Agents page.')
  }finally{closeSync(file);rmSync(lock,{force:true})}
}
let slot=Date.now()
do{
  console.log(new Date().toISOString(),quick?'Checking Target bids':'Starting paper scan')
  try{await run(quick)}catch(e){
    if(!loop||e.code==='EEXIST')throw e
    console.error('Paper scan failed. Last saved state retained.',e.message.slice(0,150))
  }
  if(loop){
    slot=nextSlot(slot,Date.now(),seconds)
    // Leave room for a timed-out quote check before the next broad scan.
    while(!cloud&&watching&&slot-Date.now()>17000){
      await wait(5000)
      if(slot-Date.now()<=12000)break
      try{await run(true)}catch(e){
        if(e.code==='EEXIST')throw e
        console.warn('Target check unavailable. Retaining the last good ledger.')
      }
    }
    await wait(Math.max(0,slot-Date.now()))
  }
}while(loop)
