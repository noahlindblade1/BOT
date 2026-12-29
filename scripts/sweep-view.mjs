// Inspect all portfolio summaries without loading any historical markets.
import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {gunzipSync} from 'node:zlib'
import {once} from 'node:events'
import {decode,trials,grid} from './sweep.mjs'
const root=new URL('../dist/',import.meta.url)
const read=file=>readFileSync(new URL(file,root))
const schema=JSON.parse(read('sweep-schema.json'))
const compressed=read('sweep-runs.bin.gz')
if(createHash('sha256').update(compressed).digest('hex')!==schema.sha256.archive)
  throw Error('Compressed archive checksum mismatch')
const buf=gunzipSync(compressed)
if(buf.length!==trials*32||schema.version!==1||JSON.stringify(grid)!==JSON.stringify(schema.grid))
  throw Error('Archive and grid definitions do not match')
const summary=index=>{
  const o=index*32
  return {index,...decode(index),pnl:buf.readInt32LE(o)/100,exposure:buf.readInt32LE(o+4)/100,
    count:buf.readUInt16LE(o+8),wins:buf.readUInt16LE(o+10),unsettled:buf.readUInt16LE(o+12),
    activeDays:buf.readUInt16LE(o+14),maxDrawdown:buf.readFloatLE(o+16),score:buf.readFloatLE(o+20),
    pathFingerprint:'0x'+buf.readBigUInt64LE(o+24).toString(16).padStart(16,'0')}
}
if(process.argv[2]==='--csv'){
  const keys=Object.keys(summary(0))
  process.stdout.write(keys.join(',')+'\n')
  for(let i=0;i<trials;i++){
    if(!process.stdout.write(Object.values(summary(i)).join(',')+'\n'))await once(process.stdout,'drain')
  }
}else if(process.argv[2]==='--verify'){
  const report=JSON.parse(readFileSync(new URL('../docs/sweep.json',import.meta.url)))
  const totals={active:0,settled:0,eligible:0,profitable:0,netPositive:0,trades:0}
  const paths=new Set()
  for(let o=0;o<buf.length;o+=32){
    const n=buf.readUInt16LE(o+8),open=buf.readUInt16LE(o+12),pnl=buf.readInt32LE(o)
    totals.trades+=n
    if(n+open){totals.active++;paths.add(buf.readBigUInt64LE(o+24))}
    if(n)totals.settled++
    if(n>=20&&buf.readUInt16LE(o+14)>=5)totals.eligible++
    if(pnl>0)totals.profitable++
    if(pnl>buf.readInt32LE(o+4))totals.netPositive++
  }
  totals.distinctPaths=paths.size
  for(const key of Object.keys(totals))if(totals[key]!==report[key])throw Error('Mismatch in '+key)
  console.log({verified:trials,...totals})
}else{
  const indices=process.argv.slice(2).map(Number)
  if(!indices.length) indices.push(JSON.parse(read('sweep-lock.json')).locked[0].index)
  console.log(JSON.stringify(indices.map(summary),null,2))
}
