import {createServer} from 'node:http'
import {readFileSync} from 'node:fs'
import {privateBundle} from './report.mjs'
const host='127.0.0.1',port=8787
const assets={'/replication.json':'application/json','/glass.svg':'image/svg+xml','/sweep.json':'application/json','/audit.json':'application/json','/':'text/html','/index.html':'text/html','/style.css':'text/css','/app.mjs':'text/javascript',
  '/engine.mjs':'text/javascript','/inter.woff2':'font/woff2','/report.json':'application/json'}
if (process.send) process.once('disconnect', () => process.exit(0))
createServer((req,res)=>{
  res.setHeader('Cache-Control','no-store')
  res.setHeader('X-Content-Type-Options','nosniff')
  res.setHeader('Cross-Origin-Resource-Policy','same-origin')
  res.setHeader('Content-Security-Policy',"default-src 'self'; font-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
  const path=req.url
  if(req.method!=='GET'||req.headers.host!==host+':'+port||req.headers['sec-fetch-site']==='cross-site')
    return res.writeHead(403).end()
  try{
    if(path==='/local.json'){
      const b=privateBundle()
      return res.writeHead(200,{'Content-Type':'application/json'}).end(JSON.stringify(b))
    }
    if(!Object.hasOwn(assets,path))return res.writeHead(404).end()
    const data=readFileSync(new URL('../docs'+(path==='/'?'/index.html':path),import.meta.url))
    res.writeHead(200,{'Content-Type':assets[path]}).end(data)
  }catch{res.writeHead(503).end('Data temporarily unavailable.')}
}).listen(port,host,()=>{
  console.log('Market Lab is available on http://127.0.0.1:8787/')
  process.send?.('ready')
})
