// Produce a self-contained local research report. The real private journal is excluded.
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'
import {privateBundle,read,root} from './report.mjs'
const dir=resolve(root,'dist')
mkdirSync(dir,{recursive:true})
const {history,prior,scan}=privateBundle()
if(!history)throw Error('Run python scripts/history.py before building a private report')
const report=JSON.parse(read('docs/report.json'))
const data={history,prior,scan,comparisons:report.robustness}
for(const name of ['audit','sweep','replication','spot','weather','maker','orbital','filings','tape','target','season','team']){
  try{data[name]=JSON.parse(read('docs/'+name+'.json'))}catch(e){if(e.code!=='ENOENT')throw e}
}
for(const area of data.orbital?.regions||[])for(const frame of area.frames){
  if(!/^earth\/[a-z0-9-]+\.jpg$/.test(frame.image))throw Error('Invalid satellite asset path')
  frame.image='data:image/jpeg;base64,'+readFileSync(resolve(root,'docs',frame.image)).toString('base64')
}
const font=readFileSync(resolve(root,'docs/inter.woff2')).toString('base64')
const css=read('docs/style.css').replaceAll('./glass.svg','data:image/svg+xml;base64,'+Buffer.from(read('docs/glass.svg')).toString('base64')).replace('./inter.woff2','data:font/woff2;base64,'+font)
const source=read('docs/engine.mjs').replace(/^export /gm,'')
const app=read('docs/desk.mjs').replace(/^export /gm,'')+'\n'+read('docs/app.mjs').replace(/^import [^\n]+/gm,'')
const start='window.privateResearch='+JSON.stringify(data).replaceAll('<','\\u003c')+';\n'
const code=start+'const {backtest,dailyRange,research,models,defaults,validate}=(()=>{\n'+source+'\nreturn {backtest,dailyRange,research,models,defaults,validate}})();\n'+app
const html=read('docs/index.html').replace(/<link rel="modulepreload"[^>]+>/g,'')
 .replace('<link rel="stylesheet" href="./style.css">',()=>'<style>'+css+'</style>')
 .replace('<link rel="stylesheet" href="./desk.css?v=windows6">',()=>'<style>'+read('docs/desk.css')+'</style>')
 .replace('<script type="module" src="./app.mjs?v=windows6"></script>',()=>'<script type="module">'+code+'</script>')
 .replace('</body>',()=>'<template id="font-license">'+(read('docs/Inter-LICENSE.txt')+read('docs/RareUI-LICENSE.txt')+read('docs/MagicUI-LICENSE.txt')).replaceAll('<','&lt;')+'</template></body>')
writeFileSync(resolve(dir,'Market-Lab.html'),html)
console.log('Private report saved to dist/Market-Lab.html')
