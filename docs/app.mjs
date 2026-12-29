import {backtest,dailyRange,research,models,defaults,validate} from './engine.mjs'

const $=x=>document.querySelector(x), main=$('#main'), dialog=$('#dialog')
const icons={
 grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 scan:'M3 12a9 9 0 1 0 9-9 M7 12a5 5 0 1 0 5-5 M12 12l8-8 M12 12h.1',
 flask:'M9 3h6 M10 3v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3 M8 14h8',
 log:'M6 3h13v18H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2 M8 8h7 M8 12h7 M8 16h4',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 4.5 2.6Q12 12.5 12 14 M12 17h.1',
 dates:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2 M7 3v4 M17 3v4 M3 10h18',
 down:'M12 3v12m-5-5 5 5 5-5 M4 15v4q0 2 2 2h12q2 0 2-2v-4',
 sliders:'M3 7h4m4 0h10M3 17h10m4 0h4M7 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0 M13 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
 wallet:'M19 7V5q0-2-2-2L5 5q-2 .5-2 3v10q0 2 2 2h14q2 0 2-2V9q0-2-2-2H4 M21 11h-5q-2 0-2 2t2 2h5',
 trend:'M3 18l7-7 4 4 7-9 M15 6h6v6',
 target:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 12h.1',
 lower:'M3 6l7 7 4-4 7 9 M15 18h6v-6',
 layers:'M2 8l10-5 10 5-10 5z M2 12l10 5 10-5 M2 16l10 5 10-5',
 next:'M5 12h14m-5-5 5 5-5 5',close:'M6 6l12 12M18 6 6 18',
 upload:'M12 15V3m-5 5 5-5 5 5 M4 15v4q0 2 2 2h12q2 0 2-2v-4',
}
function icon(n){return `<svg aria-hidden="true" class="ico" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[n]}"/></svg>`}
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const amount=(x,d=2)=>Number(x).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d})
const cnt=x=>amount(x,0), money=x=>(x<0?'−':'')+'$'+amount(Math.abs(x)),cash=x=>(x>0?'+':'')+money(x)
const pct=(x,d=1)=>x==null?'—':amount(x*100,d)+'%',cent=x=>amount(x*100,1).replace(/\.0$/,'')+'¢'
const tone=x=>x>0?'pos':x<0?'neg':'',tag=(s,c='soft')=>`<span class="tag ${c}">${esc(s)}</span>`
const dt=(t,year=false,time=false)=>new Date(t).toLocaleString('en-US',{timeZone:'UTC',month:'short',day:'numeric',year:year?'numeric':undefined,hour:time?'2-digit':undefined,minute:time?'2-digit':undefined,hourCycle:'h23'})
const line=(k,v,c='')=>`<div class="line"><span>${k}</span><strong class="${c}">${v}</strong></div>`
const btn=(action,label,i='',cls='')=>`<button class="${cls}" data-action="${action}">${i?icon(i):''}${label}</button>`
const sym=(i,c='soft')=>`<span class="symbol ${c}">${icon(i)}</span>`
const link=(href,label)=>`<a class="link grp" href="#${href}">${label}${icon('next')}</a>`
const table=(cols,rows)=>`<div class="scroll"><table><thead><tr>${cols.map(x=>`<th>${x}</th>`).join('')}</tr></thead><tbody>${rows.join('')||`<tr><td class="empty" colspan="${cols.length}">No matching rows</td></tr>`}</tbody></table></div>`
const head=(h,p,action='')=>`<div class="row tabletop"><div><h2>${h}</h2><div class="descr">${p}</div></div>${action}</div>`
const heading=(h,sub,actions='')=>`<div class="row title"><div><h1>${h}</h1><div class="subtle">${sub}</div></div><div class="actions">${actions}</div></div>`
const tabs={overview:['Overview','grid'],models:['Models','flask'],scanner:['Arbitrage','scan'],ledger:['Paper log','log']}
const colors=['#315ef5','#0caa87','#8a65ea','#f39443','#4c94d9','#cf6796','#56a4ab','#8793b6']
let report,base,scan,scanRows=[],historyRows,ledger,segment='test',kind='equity',settings={...defaults},page=0,mode='all',search='',rowsPage=0,toastTimer,tab,curveObserver
const isLocal=location.origin==='http://127.0.0.1:8787'
let extra,comparisons
const dataView=()=>segment==='extra'?extra:report[segment]
const tested=()=>segment==='test'
const buttonExport=()=>btn('export','Export CSV','down')
const fileBtn=()=>btn('load','Load data','upload')
function toast(message){$('#toast').textContent=message;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('#toast').textContent='',4000)}
function modal(h,body){
  dialog.innerHTML=`<div class="row"><h2>${esc(h)}</h2>${btn('close','', 'close','square')}</div><div class="copy">${body}</div>`
  dialog.querySelector('.square').setAttribute('aria-label','Close')
  if(!dialog.open)dialog.showModal()
}
function spark(arr,c,i){
  if(arr.length<2)return ''
  const min=Math.min(...arr),max=Math.max(...arr)
  const points=arr.map((v,n)=>`${(n*80/(arr.length-1)).toFixed(1)},${(max===min?20:34-30*(v-min)/(max-min)).toFixed(1)}`).join(' ')
  return `<svg class="spark" viewBox="0 0 80 40" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="s${i}" x2="0" y2="1"><stop stop-color="${c}" stop-opacity=".18"/><stop offset="1" stop-color="${c}" stop-opacity="0"/></linearGradient></defs><polygon points="0,40 ${points} 80,40" fill="url(#s${i})"/><polyline points="${points}" fill="none" stroke="${c}" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/></svg>`
}
function metric(name,value,note,i,idx,data=[],color=''){
  return `<div class="box metric"><div class="label">${sym(i,['soft','mint','violet','gold'][idx])}${name}</div><div class="money ${color}">${value}</div><div class="caption">${note}</div>${spark(data,colors[idx],idx)}</div>`
}
function plot(){
  const box=$('.chart')
  if(!box)return
  const a=dataView(),s=a.summary,dd=kind==='drawdown',rows=[...a.curve]
  if(!rows.length)return
  if(Date.parse(rows.at(-1).time)<Date.parse(s.until))rows.push({...rows.at(-1),time:s.until})
  const W=box.clientWidth,H=box.clientHeight,L=W<400?50:61,R=14,T=13,B=32
  const from=Date.parse(s.from),end=Math.max(Date.parse(s.until),Date.parse(rows.at(-1).time)),count=W>600?6:4
  const val=r=>dd?-r.drawdown:r.equity
  const vals=rows.map(val)
  let lo=Math.min(...vals),hi=Math.max(...vals)
  if(lo===hi){hi+=dd?0:1;lo-=dd?.01:1}
  const pad=(hi-lo)*.1
  lo-=pad;if(!dd)hi+=pad
  const x=t=>L+(W-L-R)*(t-from)/Math.max(end-from,1), y=v=>T+(hi-v)*(H-T-B)/(hi-lo)
  const X=r=>x(Date.parse(r.time)),Y=r=>y(val(r)),color=dd?'#e07a32':'#315ef5'
  const points=rows.map(r=>`${X(r)},${Y(r)}`).join(' ')
  let axes=''
  for(let j=0;j<=4;j++) {
    const v=lo+(hi-lo)*j/4
    axes+=`<line x1="${L}" x2="${W-R}" y1="${y(v)}" y2="${y(v)}" stroke="#e7ebf4" stroke-dasharray="4 4"/><text x="${L-10}" y="${y(v)+4}" text-anchor="end">${dd?pct(v):Math.abs(v)>9999?'$'+amount(v/1000,1)+'k':'$'+amount(v,hi-lo<6?2:0)}</text>`
  }
  for(let j=0;j<count;j++){
    const t=from+(end-from)*j/(count-1)
    axes+=`<text x="${x(t)+(j===count-1?8:0)}" y="${H-4}" text-anchor="${j===0?'start':j===count-1?'end':'middle'}">${dt(t)}</text>`
  }
  const last=rows.at(-1)
  box.innerHTML=`<svg width="${W}" height="${H}" role="img" aria-label="${dd?'Drawdown':'Simulated equity'} over time"><defs><linearGradient id="wash" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".19"/><stop offset="1" stop-color="${color}" stop-opacity=".015"/></linearGradient></defs>
  ${axes}<polygon points="${L},${H-B} ${points} ${X(last)},${H-B}" fill="url(#wash)"/>
  <line x1="${L}" x2="${W-R}" y1="${Y(rows[0])}" y2="${Y(rows[0])}" stroke="#9babc3" stroke-width="1.3" stroke-dasharray="5 5"/>
  <polyline points="${points}" stroke="${color}" fill="none" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
  <circle cx="${X(last)}" cy="${Y(last)}" r="8" fill="${color}" opacity=".15"/><circle cx="${X(last)}" cy="${Y(last)}" r="4.6" fill="${color}" stroke="white" stroke-width="1.8"/>
  <g id="cursor" visibility="hidden"><path d="M0 ${T} V${H-B}" stroke="#a2b0c8" stroke-dasharray="3 3"/><circle r="5" fill="${color}" stroke="white" stroke-width="2"/></g></svg><div id="tip"></div>`
  box.onpointermove=e=>{
    const mx=e.clientX-box.getBoundingClientRect().left
    const r=rows.reduce((a,b)=>Math.abs(X(a)-mx)<Math.abs(X(b)-mx)?a:b)
    const el=$('#cursor')
    el.setAttribute('visibility','visible');el.setAttribute('transform',`translate(${X(r)},0)`)
    el.lastElementChild.setAttribute('cy',Y(r))
    $('#tip').innerHTML=`${dt(r.time,false,true)} UTC<b>${dd?pct(val(r),2):money(val(r))}</b>`
    Object.assign($('#tip').style,{display:'block',left:`${Math.max(0,Math.min(W-157,X(r)+(X(r)>W*.6?-160:12)))}px`,top:`${Math.max(3,Y(r)-70)}px`})
  }
  box.onpointerleave=()=>{$('#tip').style.display='none';$('#cursor').setAttribute('visibility','hidden')}
}
function overview(){
  const a=dataView(),s=a.summary,rule=a.s,o=report.overall,curve=a.curve,full=segment==='extra'
  const cats=[...new Set([...Object.keys(o.categories),...a.categories.map(c=>c.category)])].map(category=>a.categories.find(c=>c.category===category)||{category,count:0,wins:0,pnl:0,cost:0,markets:0}).sort((a,b)=>b.markets-a.markets)
  const most=Math.max(...cats.map(c=>c.markets),1)
  const ret=(s.returnPct>0?'+':'')+pct(s.returnPct,2)
  const headingText=`${icon('dates')}<span>${dt(s.from)} – ${dt(s.until,true)}</span><b class="sep"></b><span>${cnt(s.events)} events</span><b class="sep"></b><span>Kalshi · ${full?'Exploratory replay':tested()?'Held-out test':'Validation'}</span>`
  return heading('Backtest overview',headingText,buttonExport()+(full?btn('test','Original test','grid','main'):btn('settings','Strategy settings','sliders','main')))+
  (extra?`<div class="row compareBar">${segmentSwitch()}<div class="mini">${full?'Favorite tilt was identified after reviewing returns. The original test remains separate.':'The full replay is a separate, retrospective test of the favorite strategy.'}</div></div>`:'')+
  `<div class="grid metrics">
  ${metric('Ending bankroll',money(s.equity),`${money(rule.bankroll)} starting balance`,'wallet',0,curve.map(c=>c.equity))}
  ${metric('Net profit',cash(s.pnl),`<span class="${tone(s.pnl)}">${ret}</span> return`,'trend',1,curve.map((c,i)=>c.equity-(curve[i-1]?.equity??rule.bankroll)),tone(s.pnl))}
  ${metric('Win rate',pct(s.winRate),`${s.wins} wins / ${s.count} trades`,'target',2,curve.map(c=>c.count?c.wins/c.count:0))}
  ${metric('Max drawdown',pct(s.maxDrawdown,2),'Peak to trough','lower',3,curve.map(c=>-c.drawdown))}
  </div>
  <div class="grid split"><section class="box pad chartPanel">
  <div class="row"><h2>Performance</h2><div class="switch">${['equity','drawdown'].map(k=>btn(k,k==='equity'?'Equity':'Drawdown','',kind===k?'on':'')).join('')}</div></div>
  <div class="legend"><span class="key"><i style="background:${kind==='equity'?colors[0]:colors[3]}"></i>${kind==='equity'?'Paper bankroll':'Drawdown'}</span><span class="key"><b></b>${kind==='equity'?'Starting balance':'Peak'}</span></div><div class="chart"></div></section>
  <section class="box pad strategyBox"><div class="row"><h2>Strategy</h2>${full||settings.model!=='auto'?tag('Exploratory','soft'):report.passed?tag('Paper eligible','posTag'):tag('On hold','warn')}</div>
  <div class="strategy">${sym('layers')}<div><h3>${models[rule.model]}</h3><p>${full?'Retrospective comparison':settings.model==='auto'?`Selected from ${report.grid.length} trials`:'Manual model selection'}</p></div></div>
  ${line('Kelly fraction',amount(rule.kelly,2)+'×')}${line('Min. edge after costs',cent(rule.minEdge))}${line('Per-trade cap',money(rule.cap))}${line('Slippage per contract',cent(rule.slip))}${line('Total fees',money(s.fees))}
  <div class="rule"></div><div class="row">${link('models','Compare models')}${btn('help','Method','help','link')}</div>
  </section></div>
  ${full&&extra.range?`<section class="box pad gap copy"><div class="row"><h2>How reliable was the gain?</h2>${tag('Exploratory','warn')}</div><p class="descr">Resampling ${extra.range.days} settlement days 5,000 times gave a middle 95% P&amp;L range of <strong>${cash(extra.range.low)} to ${cash(extra.range.high)}</strong>. This range includes a loss. It assumes independent days and does not account for model selection. In the original final period, adding 1¢ of slippage changed the result from ${cash(extra.originalWindow.pnl)} to ${cash(extra.originalStress.pnl)}.</p></section>`:''}
  <section class="box gap">${head('Performance by category',`${cnt(s.markets)} scored contracts · ${cats.filter(c=>c.markets).length} categories in this period`,extra?link('models','View analysis'):segmentSwitch())}
  ${table(['Category','Contracts','Trades','Win rate','Staked','Net profit','ROI'],cats.map((c,i)=>`<tr><td><div class="grp"><span class="dot" style="color:${colors[i%colors.length]}"></span>${esc(c.category)}</div></td><td><div class="barGroup"><div class="bar"><i style="width:${100*c.markets/most}%;background:${colors[i%colors.length]}"></i></div>${cnt(c.markets)}</div></td><td>${c.count}</td><td>${pct(c.count?c.wins/c.count:null)}</td><td>${money(c.cost)}</td><td class="${tone(c.pnl)}">${cash(c.pnl)}</td><td class="${tone(c.pnl)}">${pct(c.cost?c.pnl/c.cost:null)}</td></tr>`))}
  <div class="explain">ROI uses total dollars staked. Return uses starting bankroll. ${full?'This is a retrospective check. The rule was chosen after inspecting the data.':tested()?'The test period was excluded from model selection.':`${s.unsettled} open trades excluded from validation P&L.`} All dates are UTC.</div></section>
  ${a.trades?tradeTable(a.trades,'Backtest trades'):loadCard('Explore individual trades')}`
}
function segmentSwitch(){return `<div class="switch">${btn('validation','Validation','',segment==='validation'?'on':'')}${btn('test','Held-out test','',tested()?'on':'')}${extra?btn('extra','Full replay','',segment==='extra'?'on':''):''}</div>`}


function modelsPage(){
  const r=report,s=r.test.summary,v=r.validation.summary,g=r.grid
  const b=x=>x==null?'—':x.toFixed(4)
  const status=(name,value,ok)=>line(name,`${ok?'✓':'×'} &nbsp;${value}`,ok?'pos':'neg')
  const adjusted=v.pnl-r.test.s.bankroll*.25*v.maxDrawdown-v.unsettled*r.test.s.cap
  return heading('Model comparison',`${cnt(r.overall.raw)} contracts · ${cnt(r.overall.events)} distinct events · ${Object.keys(r.overall.categories).length} categories`,buttonExport()+btn('settings','Strategy settings','sliders','main'))+
  `<div class="grid infoGrid"><section class="box pad copy">
  <div class="row"><h2>Out-of-sample checks</h2>${settings.model!=='auto'?tag('Exploratory'):r.passed?tag('Passed','posTag'):tag('On hold','warn')}</div>
  <div class="note">${models[r.test.s.model]} · ${cent(r.test.s.minEdge)} minimum edge. ${r.passed?'Passed the historical checks for further paper testing.':'Automatic entries stay off unless all five checks pass.'}</div>
  ${status('Validation trades (min. 20)',v.count,v.count>=20)}
  ${status('Positive validation score',money(adjusted),adjusted>0)}
  ${status('Test trades (min. 30)',s.count,s.count>=30)}
  ${status('Test P&L / extra 1¢ slippage',`${cash(s.pnl)} / ${cash(r.stress.pnl)}`,s.pnl>0&&r.stress.pnl>0)}
  ${status('Brier error below midpoint',`${b(s.brier)} vs ${b(s.marketBrier)}`,s.brier<s.marketBrier)}
  </section><section class="box pad copy">
  <h2>How the model is selected</h2>
  <h3>1 &nbsp; Learn from earlier settlements</h3><p>The first 40% of events seed the calibration models. Each event has equal weight across its eligible contracts.</p>
  <h3>2 &nbsp; Compare rules on the next 30%</h3><p>Rank eligible trials by net profit less a quarter of peak drawdown scaled to initial capital and one trade cap per unresolved position. Trials with at least 20 trades come first.</p>
  <h3>3 &nbsp; Test on the last 30%</h3><p>The chosen rule is evaluated on later events from ${dt(r.overall.cut,true)}. Lower Brier error means better probability forecasts. Changing settings after seeing results is exploratory.</p>
  </section></div>
  ${extra?`<section class="box gap">${head('Retrospective comparison','Both periods start at $500 in this table. The full replay carries one bankroll across the two periods.',btn('replay','Full replay','trend','main'))}
  ${comparisons?table(['Rule','Earlier trades','Earlier P&L','Main trades','Main P&L','Main at 2¢ slip'],comparisons.map(c=>`<tr><td>${models[c.model]}</td><td>${c.early.count}</td><td class="${tone(c.early.pnl)}">${cash(c.early.pnl)}</td><td>${c.main.count}</td><td class="${tone(c.main.pnl)}">${cash(c.main.pnl)}</td><td class="${tone(c.stress.pnl)}">${cash(c.stress.pnl)}</td></tr>`)):''}
  <div class="explain">Favorite tilt raised a single ${money(extra.s.bankroll)} bankroll to ${money(extra.summary.equity)} across ${cnt(extra.summary.events)} events. The earlier sample was collected after viewing the first test. ${extra.originalWindow?'In the original final period alone, profit of '+cash(extra.originalWindow.pnl)+' became '+cash(extra.originalStress.pnl)+' at 2¢ slippage.':''} A positive retrospective result does not qualify the model for automatic entry.</div></section>`:''}
  <section class="box gap">${head('Validation leaderboard','Only earlier settlements count toward selection. The last period is reserved for testing.')}
  ${table(['Model','Min. edge','Settled','Win rate','Drawdown','Net profit','Score'],g.map((t,i)=>`<tr class="${i===0?'focus':''}"><td><div class="grp">${models[t.model]}${i===0?tag('Top rank'):''}</div></td><td>${cent(t.minEdge)}</td><td>${t.count}</td><td>${pct(t.winRate)}</td><td>${pct(t.maxDrawdown)}</td><td class="${tone(t.pnl)}">${cash(t.pnl)}</td><td>${money(t.pnl-t.maxDrawdown*r.test.s.bankroll*.25-t.unsettled*r.test.s.cap)}</td></tr>`))}</section>
  <section class="box">${head('Historical coverage',`First linked quote per event · ${cnt(r.overall.used)} contracts retained after time alignment`)}
  ${table(['Category','Quoted contracts','Scored in final test','Trades in final test'],Object.entries(r.overall.categories).sort((a,b)=>b[1]-a[1]).map(([cat,n])=>{const c=r.test.categories.find(c=>c.category===cat);return `<tr><td>${esc(cat)}</td><td>${cnt(n)}</td><td>${cnt(c?.markets||0)}</td><td>${cnt(c?.count||0)}</td></tr>`}))}</section>`
}
function loadCard(h){
  return `<section class="box pad copy"><div class="row"><h2>${h}</h2>${fileBtn()}</div><p class="descr">Open the local dashboard or load <code>history.json</code>, <code>scan.json</code> or <code>ledger.json</code> from your run. Files stay in this tab. The public site contains aggregate results only.</p></section>`
}
function scannerPage(){
  const a=report.arbitrage
  const cs=scan?.categories||[],count=k=>cs.reduce((n,c)=>n+c[k],0)
  return heading('Arbitrage scanner',scan?`${icon('dates')} Snapshot from ${dt(scan.as_of,true,true)} UTC · ${isLocal?'Local feed':'Saved scan'}`:'Load a quote snapshot to inspect current opportunities',fileBtn()+btn('calc','Check a pair','sliders','main'))+
    `<div class="grid metrics">${metric('Kalshi',cnt(count('kalshi')),'Two-sided books','layers',0)}${metric('Polymarket US',cnt(count('poly')),'Two-sided books','layers',1)}${metric('Outcome baskets',cnt(count('baskets')),'Mutually exclusive sets','grid',2)}${metric('Positive after costs',cnt(count('positive')),'Conditional on fills','scan',3)}</div>
    <div class="grid infoGrid"><section class="box pad copy"><h2>Historical arbitrage check</h2>
    ${line('Binary books',cnt(a.binary))}${line('Exclusive events with multiple NOs',cnt(a.baskets))}${line('Positive modeled baskets',cnt(a.positive))}
    <p>Hourly closes cannot verify simultaneous depth. No arbitrage gains enter the equity curve.</p></section>
    <section class="box pad copy"><h2>Snapshot limits</h2>${(scan?.venues||[]).map(v=>line(esc(v.venue),`${esc(v.status)} · ${v.truncated?'sampled':'within limits'} · ${cnt(v.quoted)} books`)).join('')}
    <p>${scan?`${money(scan.stake_cap)} budget per set and ${cent(scan.slip_per_leg)} slippage per leg.`:''} Each set assumes normal settlement and all legs filling. Venue rules may differ. Baskets stay within one venue.</p></section></div>
    ${scanRows.length?`<section class="box gap">${head('Candidate sets','Ranked by net dollars per set, including negative near misses.',`<select id="filter" aria-label="Filter opportunities"><option value="all">All sets</option><option value="positive">Positive only</option><option value="basket">Baskets</option><option value="binary">Binary</option></select>`)}<div id="scanList"></div></section>`:''}
    <section class="box gap">${head('Scan coverage','Categories use the names supplied by each venue. A sample can miss opportunities.')}
    ${table(['Category','Kalshi','Polymarket US','Baskets','Positive'],cs.map(c=>`<tr><td>${esc(c.category)}</td><td>${c.kalshi}</td><td>${c.poly}</td><td>${c.baskets}</td><td>${c.positive}</td></tr>`))}</section>
    ${!scanRows.length?loadCard('Inspect quotes and individual legs'):''}`
}
function pager(n,i,type){
  return `<div class="row pager"><span class="mini">${cnt(n)} rows · Page ${i+1} of ${Math.max(1,Math.ceil(n/12))}</span><div class="grp"><button data-action="${type}Prev" ${i===0?'disabled':''}>Previous</button><button data-action="${type}Next" ${(i+1)*12>=n?'disabled':''}>Next</button></div></div>`
}
function fillScans(){
  const list=scanRows.map((r,i)=>({...r,index:i})).filter(r=>mode==='all'||mode===r.kind||(mode==='positive'&&r.net>0))
  $('#filter').value=mode
  $('#scanList').innerHTML=table(['Market','Venue','Sets','Cost','Payout floor','Net','Details'],list.slice(rowsPage*12,(rowsPage+1)*12).map(r=>`<tr><td>${esc(r.title).slice(0,90)}<small>${esc(r.category)} · ${r.legs.length} legs</small></td><td>${esc(r.venue)}</td><td>${r.qty}</td><td>${money(r.cost)}</td><td>${money(r.payout)}</td><td class="${tone(r.net)}">${cash(r.net)}</td><td>${btn('legs-'+r.index,'View legs','','link')}</td></tr>`))+pager(list.length,rowsPage,'set')
}
function tradeTable(trades,title){
  return `<section class="box"><div class="row tabletop"><h2>${title}</h2><input type="search" aria-label="Find trade" placeholder="Find market or ticker" id="find" class="filter" value="${esc(search)}"></div><div id="trades"></div></section>`
}
function viewTrades(){return tab==='ledger'?(ledger?.positions||[]):dataView().trades||[]}
function fillTrades(){
  const list=viewTrades().filter(t=>(t.title+' '+t.ticker+' '+t.category).toLowerCase().includes(search.toLowerCase())).reverse()
  $('#trades').innerHTML=table(['Market','Side','Entry','Forecast','Qty','Stake','P&L'],list.slice(page*12,(page+1)*12).map(t=>`<tr><td title="${esc(t.title)}">${esc(String(t.title||t.ticker).slice(0,70))}<small>${esc(t.ticker)} · ${dt(t.at,false,true)} UTC</small></td><td>${esc(t.side)}</td><td>${cent(t.price)}</td><td>${pct(t.probability)}</td><td>${t.qty}</td><td>${money(t.cost)}</td><td class="${tone(t.pnl)}">${t.pnl==null?'Open':cash(t.pnl)}</td></tr>`))+pager(list.length,page,'trade')
}
function logPage(){
  const p=ledger
  return heading('Paper trading log',p?`Last update ${dt(p.as_of,true,true)} UTC · ${p.positions.length} positions`:'Local journal · No exchange account connected',fileBtn()+(p?buttonExport():''))+
  (p?`<div class="grid metrics">${metric('Bankroll',money(p.bankroll),'Including open cost','wallet',0)}${metric('Realized P&L',cash(p.realized),'Settled trades','trend',1)}${metric('Open exposure',money(p.exposure),'Capital committed','layers',2)}${metric('Cash',money(p.cash),'Available to allocate','wallet',3)}</div>${tradeTable(p.positions,'Paper positions')}`:`<section class="box pad gap copy"><h2>Run the paper bot on your computer</h2><h3>1 &nbsp; Get the project</h3><p>Download the <a href="https://github.com/noahlindblade1/BOT/archive/refs/heads/main.zip">source ZIP</a>, extract it and install Node.js 22+ and Python 3.10+.</p><h3>2 &nbsp; Start the local dashboard</h3><p>Run <code>Start-Paper-Bot.cmd</code> on Windows or <code>sh start-paper-bot.sh</code> on macOS or Linux. The first run fetches market history. The scanner waits three minutes between passes. To simulate the exploratory favorite rule explicitly, run <code>Start-Favorite-Paper.cmd</code> or <code>node scripts/start.mjs --favorite</code>.</p><h3>3 &nbsp; Check the journal</h3><p>Open the local dashboard, or load <code>private/ledger.json</code> here. No exchange keys or funds are required. GitHub Pages itself does not run the bot.</p></section>`)+
  `<div class="note ${report.passed?'':'warn'}">Default model gate for this report is ${report.passed?'passed for paper testing.':'on hold. Automatic trading stays in cash when the historical checks fail.'} ${link('models','View checks')}</div>`
}
function render(){
  tab=Object.hasOwn(tabs,location.hash.slice(1))?location.hash.slice(1):'overview'
  $('nav').innerHTML=Object.entries(tabs).map(([k,[name,i]])=>`<a href="#${k}" ${tab===k?'class="active" aria-current="page"':''}>${icon(i)}${name}</a>`).join('')
  curveObserver?.disconnect()
  main.innerHTML=({overview,models:modelsPage,scanner:scannerPage,ledger:logPage})[tab]()
  if($('.chart')){
    curveObserver=new ResizeObserver(plot);curveObserver.observe($('.chart'));plot()
  }
  if($('#scanList'))fillScans()
  if($('#trades'))fillTrades()
}


function help(){
  modal('How this backtest works',`<h3>Data and timing</h3><p>Kalshi binary markets are grouped by event. The first two-sided hourly close within 48 hours of listing sets the decision time. Other outcomes must have a quote at that time. A spread above 8¢ rules out a directional entry. Results affect forecasts and cash only after settlement.</p>
  <h3>Signals</h3><p>The market midpoint is the benchmark. Global and category models learn a correction from previous outcomes. Shrinkage pulls probabilities 20% toward 50%. Favorite and contrarian rules multiply market log odds by 1.35 and 0.65 respectively.</p>
  <h3>Fractional Kelly</h3><p>For a $1 payout, full Kelly is (forecast probability − all-in unit cost) / (1 − all-in unit cost). Negative fractions are skipped. The engine buys whole contracts, reserves open exposure and chooses at most one position per event.</p>
  <h3>Costs and limitations</h3><p>Historical fills assume available quantity at the ask plus slippage. Fees use a 7% quadratic coefficient with conservative rounding. Real depth, latency and fills are unknown. Only settled markets with eligible quotes enter this retrospective sample. Coverage varies across categories. No money is traded.</p>
  <h3>Data sources</h3><p><a target="_blank" rel="noreferrer" href="https://github.com/noahlindblade1/BOT/tree/main/data">Sampling and API references ↗</a></p>`)
}
function options(){
  const s=settings,opts=(k,v,label,low,high,step)=>`<label>${label}<input name="${k}" type="number" required min="${low}" max="${high}" step="${step}" value="${+v.toFixed(4)}"></label>`
  const risk=[.1,.25,.5,1]
  modal('Strategy settings',`<form id="params">
  <p class="descr">${historyRows?'Replay the loaded history. Changes apply only to the dashboard.':'Compare precomputed sizing scenarios using the selected rule. Load historical data for custom parameters.'}</p>
  <div class="fields">${historyRows?`<label style="grid-column:1/-1">Model<select name="model">${Object.entries(models).map(([k,v])=>`<option value="${k}" ${k===s.model?'selected':''}>${v}</option>`).join('')}</select></label>
  ${opts('bankroll',s.bankroll,'Starting bankroll ($)',1,100000,.01)}${opts('cap',s.cap,'Trade cap ($)',.01,10000,.01)}
  ${opts('kelly',s.kelly*100,'Kelly fraction (%)',0,100,1)}${opts('maxExposure',s.maxExposure*100,'Open risk (%)',0,100,1)}${opts('minEdge',s.minEdge*100,'Minimum edge (¢)',0,50,.1)}${opts('slip',s.slip*100,'Slippage (¢)',0,25,.1)}`:
  `<label style="grid-column:1/-1">Kelly fraction<select name="kelly">${risk.map(v=>`<option value="${v}" ${s.kelly===v?'selected':''}>${amount(v)}× ${v===.25?' (original)':''}</option>`).join('')}</select></label>`}</div>
  <div class="note">Settings explored after viewing results are outside the original test. The local bot uses its own settings.</div>
  <div class="row">${btn('reset','Reset','','link')}<button class="main" type="submit">Apply settings</button></div></form>
  <div class="rule"></div><div class="row">${fileBtn()}${btn('save','Save settings','down','link')}</div>`)
  dialog.querySelectorAll('button[data-action]').forEach(b=>b.type='button')
  $('#params').onsubmit=e=>{
    e.preventDefault()
    const form=new FormData(e.target)
    try{
      if(historyRows){
        const s=validate(Object.fromEntries([...form].map(([k,v])=>[k,k==='model'?v:+v/(['kelly','maxExposure','minEdge','slip'].includes(k)?100:1)])))
        const next=research(historyRows,s)
        settings=s;report=next
      }else{
        const k=+form.get('kelly')
        report=k===defaults.kelly?base.base:base.scenarios[k]
        settings=k===defaults.kelly?{...defaults}:{...report.test.s}
      }
      segment='test';page=0;dialog.close();render()
    }catch(err){alert(err.message)}
  }
}
function calculator(){
  modal('Check a two-leg position',`<p class="descr">Use this only when the two outcomes pay a combined $1 per set under identical rules. Enter the buy asks in cents.</p>
    <form class="fields" id="pair">${[['a','Ask A (¢)',46],['b','Ask B (¢)',47],['n','Sets',10],['slip','Slippage per leg (¢)',1],['feeA','Fee coefficient A (%)',7],['feeB','Fee coefficient B (%)',7]].map(([k,h,v])=>`<label>${h}<input type="number" name="${k}" value="${v}" required step="${k==='n'?1:.01}" min="${k==='n'?1:['a','b'].includes(k)?.01:0}" max="${k==='n'?100000:100}"></label>`).join('')}</form><div id="quote"></div><div class="note">Illustrative inputs. This calculation excludes taxes and does not confirm depth, compatibility or fills.</div>`)
  const f=$('#pair')
  f.onsubmit=e=>e.preventDefault()
  f.oninput=()=>{
    const [a,b,n,slip,fa,fb]=[...new FormData(f).values()].map(Number)
    if(!f.checkValidity()||Math.max(a,b)+slip>=100){$('#quote').textContent='Check prices, slippage and quantity.';return}
    const charge=(p,rate)=>Math.ceil(rate*n*p*(1-p)-1e-8)/100
    const fees=charge((a+slip)/100,fa)+charge((b+slip)/100,fb)
    const cost=Math.ceil(100*fees+(a+b+2*slip)*n-1e-8)/100
    $('#quote').innerHTML=line('Total cost',money(cost))+line('Including fees',money(fees))+line('Conditional net',cash(n-cost),tone(n-cost))
  };f.oninput()
}
function download(name,data,type){
  const url=URL.createObjectURL(new Blob([data],{type}))
  const a=document.createElement('a');a.download=name;a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),3000)
}
function exportData(){
  const data=tab==='models'?report.grid:tab==='ledger'?viewTrades():dataView().trades||dataView().categories
  if(!data.length)return toast('No rows to export')
  const keys=Object.keys(data[0])
  const cell=v=>`"${(typeof v==='string'&&/^\s*[=+@\-\t\r]/.test(v)?"'":'')+String(v??'').replaceAll('"','""')}"`
  const csv=[keys.join(','),...data.map(r=>keys.map(k=>cell(r[k])).join(','))].join('\r\n')
  download(`market-lab-${tab}-${segment}.csv`,csv,'text/csv;charset=utf-8')
}
function readScan(raw){
  if(!raw||!Array.isArray(raw.venues)||!Array.isArray(raw.rows)||!Number.isFinite(Date.parse(raw.as_of)))throw Error('Missing snapshot fields')
  const m=new Map()
  for(const r of raw.rows) {
    if(!Array.isArray(r.legs)||r.legs.some(l=>!l||!Number.isFinite(l.price)||!Number.isFinite(l.size))||![r.qty,r.cost,r.payout,r.net,r.fees,r.slippage].every(Number.isFinite))throw Error('Invalid set')
    const k=String(r.category||'Other')
    const c=m.get(k)||{category:k,kalshi:0,poly:0,baskets:0,positive:0}
    c[r.kind==='basket'?'baskets':r.venue==='Kalshi'?'kalshi':'poly']++
    if(r.net>0)c.positive++
    m.set(k,c)
  }
  scan={...raw,categories:[...m.values()]};scanRows=raw.rows
}
function setLedger(raw){
  if(raw?.version!==1||!Array.isArray(raw.positions)||!raw.positions.every(r=>Number.isSafeInteger(r.qty)))throw Error('Invalid journal')
  ledger=raw
}
function loadBundle(data){
  if(data.history){
    const next=research(data.history,defaults);report=next;settings={...defaults};historyRows=data.history
    segment='test';extra=null;comparisons=null
    if(data.prior?.length){
      const both=[...data.prior,...data.history]
      const f=research(data.history,{model:'favorite'})
      extra={...backtest(both,{model:'favorite'}),originalWindow:f.test.summary,originalStress:f.stress}
      extra.range=dailyRange(extra.trades)
      comparisons=data.comparisons
    }
  }
  if(data.scan)readScan(data.scan)
  if(data.ledger)setLedger(data.ledger)
}
$('#load').onchange=async e=>{
  try{
    const file=e.target.files[0];if(!file)return
    if(file.size>50000000)throw Error('Please choose a file smaller than 50 MB')
    const data=JSON.parse(await file.text())
    let next='overview'
    if(Array.isArray(data))loadBundle({history:data})
    else if(data.positions){setLedger(data);next='ledger'}
    else if(data.rows){readScan(data);next='scanner'}
    else if(data.history)loadBundle(data)
    else throw Error('Choose history.json, scan.json or ledger.json')
    page=rowsPage=0;mode='all';search='';dialog.close();location.hash=next;render();toast('Data loaded in this tab')
  }catch(e){alert('Could not load file. '+e.message)}
  finally{e.target.value=''}
}
$('#help').innerHTML=icon('help');$('#help').onclick=help
document.addEventListener('click',e=>{
  const k=e.target.closest('[data-action]')?.dataset.action
  if(!k)return
  if(k==='close')return dialog.close()
  if(k==='load')return $('#load').click()
  if(k==='export')return exportData()
  if(k==='settings')return options()
  if(k==='calc')return calculator()
  if(k==='help')return help()
  if(k==='save')return download('settings.json',JSON.stringify(settings,null,2),'application/json')
  if(k==='reset'){segment='test';settings={...defaults};report=historyRows?research(historyRows):base.base;dialog.close();page=0}
  if(k==='equity'||k==='drawdown')kind=k
  if(k==='replay'){segment='extra';location.hash='overview';scrollTo(0,0)}
  if(['test','validation','extra'].includes(k)){segment=k;page=0;search=''}
  if(k==='tradePrev'||k==='tradeNext'){page+=k==='tradePrev'?-1:1;return fillTrades()}
  if(k==='setPrev'||k==='setNext'){rowsPage+=k==='setPrev'?-1:1;return fillScans()}
  if(k.startsWith('legs-')){
    const r=scanRows[Number(k.slice(5))]
    return modal('Position details',`<p class="descr">${esc(r.title)}</p>${r.legs.map(l=>`<h3>${esc(l.side)} · ${esc(l.label)}</h3><p>${esc(l.id)}</p>${line('Ask / size',`${cent(l.price)} / ${cnt(l.size)}`)}`).join('')}<div class="rule"></div>${line('Sets',cnt(r.qty))}${line('Premium',money(r.premium))}${line('Fee allowance',money(r.fees))}${line('Slippage',money(r.slippage))}${line('Payout floor',money(r.payout))}${line('Modeled net',cash(r.net),tone(r.net))}<p>Snapshot from ${dt(r.as_of,true,true)} UTC. All legs must fill and settle normally.</p>`)
  }
  render()
})
main.oninput=e=>{if(e.target.id==='find'){page=0;search=e.target.value;fillTrades()}}
main.onchange=e=>{if(e.target.id==='filter'){rowsPage=0;mode=e.target.value;fillScans()}}
window.onhashchange=()=>{page=rowsPage=0;search='';mode='all';render();scrollTo(0,0)}
async function init(){
  if(isLocal){
    loadBundle(await (await fetch('./local.json')).json())
    setInterval(async()=>{
      try{
        const data=await (await fetch('./local.json')).json()
        if(data.scan)readScan(data.scan)
        if(data.ledger)setLedger(data.ledger)
        if(['scanner','ledger'].includes(tab)&&!dialog.open&&document.activeElement.tagName!=='INPUT')render()
      }catch{toast('Local feed unavailable. Showing the last saved data.')}
    },30000)
  }else if(window.privateResearch){loadBundle(window.privateResearch)}
  else{
    base=await (await fetch('./report.json')).json();report=base.base;scan=base.scan;extra=base.extra;comparisons=base.robustness
  }
  render()
}
init().catch(e=>{main.innerHTML=`<section class="box empty"><p>Report unavailable. ${esc(e.message)}</p>${fileBtn()}</section>`})

