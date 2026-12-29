import {execFileSync} from 'node:child_process'
import {readFileSync,writeFileSync,mkdirSync,existsSync,renameSync,openSync,closeSync,rmSync} from 'node:fs'
import {setTimeout as wait} from 'node:timers/promises'
import {step} from './team.mjs'
import {fileURLToPath} from 'node:url'
process.chdir(fileURLToPath(new URL('../',import.meta.url)))
const output='private/team.json'
const loop=process.argv.includes('--loop')
const cloud=process.argv.includes('--hosted')
const seconds=180
mkdirSync('private',{recursive:true,mode:0o700})
async function run(){
  const lock='private/team.lock'
  const file=openSync(lock,'wx',0o600)
  try{
    writeFileSync(file,String(process.pid))
    const state=existsSync(output)?JSON.parse(readFileSync(output)):null
    if(cloud&&!state)throw Error('The hosted ledger must be explicitly seeded')
    const tickers=[...new Set(state?.accounts.flatMap(a=>a.positions.map(p=>p.ticker))||[])]
    const feed=JSON.parse(execFileSync(process.env.PYTHON||'python3',['scripts/agent_feed.py'],{
      input:JSON.stringify({open:tickers}),encoding:'utf8',timeout:110000,maxBuffer:2**22,
      env:{...process.env,PYTHONIOENCODING:'utf-8'}
    }))
    const next=step(state,feed)
    if(feed.markets&&Object.keys(feed.markets).length)next.listings={asOf:feed.asOf,markets:feed.markets}
    next.interval=cloud?3600:seconds
    next.source=cloud?'hosted':'local'
    writeFileSync(output+'.tmp',JSON.stringify(next)+'\n',{mode:0o600})
    renameSync(output+'.tmp',output)
    console.log(new Date(next.asOf*1000).toISOString(),next.brief)
    if(next.errors?.length)console.warn('Some quotes were unavailable. Check the Agents page.')
  }finally{closeSync(file);rmSync(lock,{force:true})}
}
do{
  try{await run()}catch(e){
    if(!loop||e.code==='EEXIST')throw e
    console.error('Paper scan failed. Last saved state retained.',e.message.slice(0,150))
  }
  if(loop)await wait(seconds*1000)
}while(loop)
