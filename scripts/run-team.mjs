import {execFileSync} from 'node:child_process'
import {readFileSync,writeFileSync,mkdirSync,existsSync,renameSync,openSync,closeSync,rmSync} from 'node:fs'
import {setTimeout as wait} from 'node:timers/promises'
import {intervalSeconds,nextSlot} from './clock.mjs'
import {step,exitStep} from './team.mjs'
import {fileURLToPath} from 'node:url'
process.chdir(fileURLToPath(new URL('../',import.meta.url)))
import {resolve} from 'node:path'
const loop=process.argv.includes('--loop')
const cloud=process.argv.includes('--hosted')
const seconds=intervalSeconds(process.env.MARKET_LAB_INTERVAL)
const dir=cloud&&process.env.MARKET_LAB_STATE_DIR?resolve(process.env.MARKET_LAB_STATE_DIR):'private'
const output=resolve(dir,'team.json')
mkdirSync(dir,{recursive:true,mode:0o700})
const quick=process.argv.includes('--exits-only')
if(quick&&(loop||cloud))throw Error('A single exit check requires a local ledger')
let watching=false
async function run(exitsOnly=false){
  const lock=resolve(dir,'team.lock')
  const file=openSync(lock,'wx',0o600)
  try{
    writeFileSync(file,String(process.pid))
    const state=existsSync(output)?JSON.parse(readFileSync(output)):null
    if(cloud&&!state)throw Error('The hosted ledger must be explicitly seeded')
    const tickers=[...new Set(state?.accounts.flatMap(a=>a.positions.map(p=>p.ticker))||[])]
    const target=[...new Set(state?.accounts.find(a=>a.id==='target')?.positions.map(p=>p.ticker)||[])]
    watching=target.length>0
    if(exitsOnly&&!watching)return
    const startedAt=Math.floor(Date.now()/1000)
    const runner=cloud?(process.env.MARKET_LAB_RUNNER==='windows'?'windows':'github'):'local'
    // A healthy PC takes priority over queued Actions jobs. The publish step also checks the parent.
    if(runner==='github'&&state.runner==='windows'&&state.startedAt>startedAt-420&&state.startedAt<=startedAt){
      console.log('Windows runner active, skipping backup.')
      return
    }
    const call=(script,req,timeout)=>JSON.parse(execFileSync(process.env.PYTHON||'python3',['scripts/'+script+'.py'],{
      input:JSON.stringify(req),encoding:'utf8',timeout,killSignal:'SIGKILL',maxBuffer:2**22,
      env:{...process.env,PYTHONIOENCODING:'utf-8'}
    }))
    let radar
    if(!exitsOnly){
      try{
        radar=call('radar',{previous:state?.radar,budget:145},169000)
      }catch{
        radar={start:startedAt,asOf:null,venues:state?.radar?.venues||[],errors:['Discovery incomplete. Earlier coverage retained.'],pending:[]}
      }
    }
    const request={open:exitsOnly?target:tickers,target,exitsOnly}
    let feed
    try{feed=call('agent_feed',request,exitsOnly?12000:64000)}
    catch(error){
      if(exitsOnly)throw error
      feed=call('agent_feed',{...request,marksOnly:true},26000)
    }
    const next=exitsOnly?exitStep(state,feed):step(state,feed)
    if(!exitsOnly){
      if(next.asOf<=Number(state?.asOf||0))throw Error('Clock did not advance')
      radar.opportunities=[]
      if(radar.pending.length){
        try{radar=call('radar',{verify:radar},14000)}
        catch{radar.verificationError=true}
      }
      delete radar.pending
      next.runner=runner
      next.startedAt=startedAt
      next.radar=radar
      next.recentScans=[...(state?.recentScans||[]).slice(-287),
        {start:startedAt,at:next.asOf,runner,marks:!next.markErrors.length&&!next.accounts.some(a=>a.staleMarks),
         signals:!next.errors.length,coverage:!!radar.asOf&&radar.venues.every(v=>!v.errors.length)}]
      for(const v of radar.venues)console.log(v.venue,v.listed,'listings',v.quoted,'two-sided',v.complete?'end of catalog':'partial',v.errors)
      console.log('Reconfirmed baskets:',radar.opportunities.length)
    }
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
