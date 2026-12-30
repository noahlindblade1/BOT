// Research workspace and local-only interface preferences.
export function workbench(ui){
const {$,main,icon,esc,cnt,amount,dt,cash,money,tone,pct,tag,link,line,modal,toast,table,head,heading,download,tabs,render}=ui
const modules=['weather','spot','maker','orbital','filings','tape','target','season','team']
const names={weather:'Weather observations',spot:'Bitcoin spot',maker:'Ether spread'}
const trials={}, sources={}, report=()=>trials[mode], isDesk=()=>location.hash==='#desk'||!location.hash
let mode,region=0,split=44,feed='filings', chartType='cash',chartWatch,prev='', lastKey=''
const filters={text:'',side:'All',plan:'All',order:'amount',min:0,asOf:''}
const sys=matchMedia('(prefers-color-scheme:dark)'),minimal=matchMedia('(prefers-reduced-motion: reduce)')
const reduce=()=>pref.motion==='reduce'||minimal.matches
const pref={theme:'system',feedback:'strong',motion:'system',glass:'on'}
try{
  const saved=JSON.parse(localStorage.getItem('ml-prefs')||'null')
  if(saved)for(const k in pref){if(typeof saved[k]==='string')pref[k]=saved[k]}
  else if(localStorage.getItem('ml-theme'))pref.theme=localStorage.getItem('ml-theme')
}catch{}
const choice=(id,v,label,active,title='')=>`<button type="button" data-ux="${id}" data-val="${v}" aria-pressed="${active===v}" class="${active===v?'on':''}" ${title?`aria-label="${esc(title)}"`:''}>${label}</button>`
const cta=(id,label,glyph='',val='',cls='')=>`<button class="${cls}" data-ux="${id}" data-val="${val}">${glyph?icon(glyph):''}${label}</button>`
const safeSource=(href,label)=>/^https:\/\/[a-z0-9.-]+(?:\/|$)/i.test(href||'')?`<a class="link" target="_blank" rel="noopener noreferrer" href="${esc(href)}">${esc(label)} ↗</a>`:''
const picker=(field,active,entries)=>`<div class="switch" role="group" aria-label="${esc(field)}">${entries.map(([k,v])=>choice(field,k,v,active)).join('')}</div>`
const ready=async data=>{
  await Promise.all(modules.map(async key=>{
    try{
      const value=data?data[key]:await fetch('./'+key+'.json').then(r=>r.ok?r.json():null)
      if(value)(names[key]?trials:sources)[key]=value
    }catch{}
  }))
  if(trials.weather?.sensitivity)trials.sensitivity=trials.weather.sensitivity
  if(trials.weather?.confirmation)trials.confirmation=trials.weather.confirmation
  if(sources.season){
    trials.autumn=sources.season.replication
    trials.both=sources.season.combined
    trials.filters=sources.season
  }
  mode=Object.keys(names).find(k=>trials[k])||''
}
function apply(save=false){
  const root=document.documentElement, t=pref.theme==='system'?(sys.matches?'dark':'light'):pref.theme
  root.dataset.theme=t==='light'?'light':'dark'
  root.dataset.motion=reduce()?'reduce':'full'
  root.dataset.glass=pref.glass==='off'?'off':'on'
  $('#theme').innerHTML=icon(t==='light'?'moon':'sun')
  $('#theme').title=t==='light'?'Switch to dark':'Switch to light'
  $('meta[name=theme-color]').content=t==='light'?'#eef3fb':'#080f1e'
  if(save)try{localStorage.setItem('ml-prefs',JSON.stringify(pref))}catch{}
}
function buzz(strong=false){
  if(pref.feedback==='off')return
  const heavy=pref.feedback==='strong'
  try{
    if(window.webkit?.messageHandlers?.marketHaptic){
      window.webkit.messageHandlers.marketHaptic.postMessage(heavy?'heavy':'light')
      return true
    }
    return navigator.vibrate?.(heavy?(strong?[38,34,62]:34):10)
  }catch{return false}
}
function preferences(focus){
  modal('Display & feedback', `<div class="prefRows">
    ${[['theme','Appearance',[['system','System'],['light','Light'],['dark','Dark']]],['motion','Motion',[['system','System'],['reduce','Reduce']]],['glass','Transparency',[['on','Glass'],['off','Solid']]],['feedback','Haptics',[['off','Off'],['light','Light'],['strong','Strong']]]].map(([key,label,list])=>`<div class="row"><strong>${label}</strong>${picker(key,pref[key],list)}</div>`).join('')}
    </div><p>${window.webkit?.messageHandlers?.marketHaptic?'Native impact feedback available.':navigator.vibrate?'Strong feedback uses a longer pulse. Device settings determine vibration strength.':'Vibration is unavailable in this browser. Visual feedback stays on.'} Your preferences stay on this device.</p>
    <div class="row prefEnd">${cta('pulse','Test haptics','pulse')}${cta('done','Done','','','main')}</div>`)
  if(focus)$('#dialog [data-ux="'+focus+'"][aria-pressed=true]')?.focus({preventScroll:true})
}
function palette(){
  modal('Go to',`<input id="jump" type="search" placeholder="Search pages and tools" autocomplete="off" aria-label="Search pages and tools"><div id="matches"></div>`)
  const el=$('#jump')
  const items=[...Object.entries(tabs).map(([k,[label,glyph]])=>[k,label,glyph]),['filings','SEC insider filings','log'],['tape','Unusual volume','pulse'],['orbital','Satellite imagery','earth'],['prefs','Display & feedback','sliders']]
  el.oninput=()=>{$('#matches').innerHTML=items.filter(x=>x[1].toLowerCase().includes(el.value.trim().toLowerCase())).map(([k,label,glyph])=>cta('go',label,glyph,k)).join('')||'<p>No matches</p>'}
  el.onkeydown=e=>{if(e.key==='Enter')$('#matches button')?.click();if(e.key==='ArrowDown')$('#matches button')?.focus()}
  el.oninput();el.focus()
}
$('#prefs').innerHTML=icon('sliders')
$('#prefs').onclick=()=>preferences()
$('#theme').onclick=()=>{pref.theme=document.documentElement.dataset.theme==='light'?'dark':'light';apply(true)}
$('#quick').onclick=palette
$('#quick').innerHTML=icon('search')+(/Mac|iPhone|iPad/.test(navigator.platform)?'<kbd>⌘ K</kbd>':'<kbd>Ctrl K</kbd>')
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();if($('#dialog').open)$('#dialog').close();else palette()}})
for(const q of [sys,minimal])q.addEventListener('change',()=>apply())
apply()
document.addEventListener('click',e=>{
  if(e.target.closest('button,nav a')&&!e.target.closest('[data-ux="pulse"],[data-ux="feedback"]'))buzz()
},true)
// The two filtered silhouettes merge during movement. Navigation text stays outside the filter.
function nav(active){
  const n=$('nav')
  if(!n.children.length){
    n.innerHTML=`<div class="viscous" aria-hidden="true"><i></i><i></i></div>`+Object.entries(tabs).map(([k,[name,i]])=>`<a aria-label="${name}" href="#${k}">${icon(i)}<span>${name}</span>${k==='scanner'?'<small aria-hidden="true">Arb</small>':''}</a>`).join('')
    for(const a of n.querySelectorAll('a')){
      a.onpointerenter=e=>{if(e.pointerType==='mouse')move(a)}
      a.onfocus=()=>move(a)
    }
    n.onpointerleave=n.onfocusout=()=>move(n.querySelector('.active'))
    new ResizeObserver(()=>move(n.querySelector('.active'))).observe(n)
    document.fonts.ready.then(()=>move(n.querySelector('.active')))
  }
  for(const a of n.querySelectorAll('a')){
    const selected=a.hash==='#'+active
    a.classList.toggle('active',selected)
    if(selected)a.setAttribute('aria-current','page')
    else a.removeAttribute('aria-current')
  }
  const a=n.querySelector('.active')
  move(a)
  if(prev!==active&&n.scrollWidth>n.clientWidth)n.scrollTo({left:a.offsetLeft-(n.clientWidth-a.offsetWidth)/2,behavior:reduce()?'instant':'smooth'})
  prev=active
  function move(el){
    if(!el)return
    n.style.setProperty('--navx',el.offsetLeft+'px')
    n.style.setProperty('--navw',el.offsetWidth+'px')
  }
}
function switchFeed(next){
  feed=next
  if(location.hash==='#signals')render()
  else location.hash='signals'
}
function exportResearch(){
  download('market-lab-signals.json',JSON.stringify({tests:trials,signals:sources},(k,v)=>k==='image'&&String(v).startsWith('data:')?'Embedded in offline report':v,2),'application/json')
}
const testNames={weather:'Weather',spot:'Bitcoin',maker:'Ether',sensitivity:'Weather · 15 min',confirmation:'Weather · Oct 19 – Nov 12',autumn:'Weather · Sep 18 – Oct 18',both:'Weather · Both archives',filters:'Noon filters'}
const testKeys=()=>Object.keys(testNames).filter(k=>trials[k]?.test&&trials[k].stress)
const rating=r=>r.passed?tag(r===trials.sensitivity?'Exploratory':'Sample pass',r===trials.sensitivity?'warn':'posTag'):tag('On hold','warn')
const gateCount=r=>Object.values(r.checks).filter(Boolean).length+'/'+Object.keys(r.checks).length
const fig=(label,value,sub,cls='')=>`<div><span>${label}</span><strong class="${cls}">${value}</strong><small>${sub}</small></div>`
function modelNotes(k){
  const r=trials[k], t=r.test, cost=r.attribution?.test
  const info={
    weather:'The chosen rule looks for a daily low inside a listed range after temperatures rebound. It gives airport reports seven minutes to arrive. Settlement can use a different weather provider.',
    sensitivity:'This retrospective variation waits 15 minutes for station data. Its results were examined during strategy development. Passing these checks alone cannot qualify this rule.',
    confirmation:'These are the additional observations for the fixed 15-minute rule. They are reported separately from the experiment that suggested the delay.',
    autumn:'This separate earlier sample uses the fixed 15-minute delay. Earlier dates with more daylight can behave differently from December.',
    both:'One $500 bankroll carries from the September–October interval into the October–November interval. This combines both archive rows. No December positions are included.',
    filters:'None of the 243 variations qualified in development. This diagnostic represents the least unfavorable worst score. It starts at noon with a maximum spread of four cents.',
    spot:'A volatility model compares a delayed Bitcoin spot price to the average before opening. The BTCUSDT price is a proxy for the exchange settlement index.',
    maker:'A passive bid rests on each side of Ether contracts. The test reserves capital for both, charges for every simulated fill and includes losses from filling only one side. Candle crossings do not prove execution.'
  }
  modal(names[k]||testNames[k],`<p class="descr">${info[k]}</p><div class="rule"></div>
  ${line('Qualifying checks',gateCount(r))}
  ${Object.entries(r.checks).map(([label,pass])=>line(esc(label),pass?'Pass':'Fail',pass?'pos':'neg')).join('')}
  <div class="rule"></div>${line('Validation',cash(r.validation.pnl))}${line('Test period',cash(t.pnl))}${line('Higher costs',cash(r.stress.pnl))}
  ${cost?'<div class="rule"></div>'+line('Before costs · '+cnt(cost.shares)+' shares',cash(cost.gross))+line('Slippage',cash(-cost.slippage))+line('Fees',cash(-cost.fees))+line('Net P&L',cash(cost.net),tone(cost.net)):''}
  ${k==='maker'?line('Paired fills',cash(t.pairedPnl))+line('One-sided fills',cash(t.oneSidedPnl)):''}
  ${t.brier!=null?line('Forecast / market Brier',amount(t.brier,5)+' / '+amount(t.marketBrier,5)):''}
  <p class="note">${k==='maker'?'Stress doubles the fee allowance and increases the required trade-through.':'Stress increases slippage from 1¢ to 2¢ and reruns all decisions.'} Each window begins with $500. Results are simulated.</p>
  ${safeSource('https://github.com/noahlindblade1/BOT/blob/main/scripts/'+(k==='spot'||k==='maker'?k:k==='confirmation'?'weather-confirm':['autumn','both','filters'].includes(k)?'season':'weather')+'.md','Read the methodology')}`)
}
function researchDesk(){
  const r=report(), a=sources.orbital, f=sources.filings
  const title=heading('Research desk',`<span class="faintPulse"></span>Historical simulations <b class="sep"></b> ${dt(f?.asOf||a?.as_of||'2026-12-29',true)} snapshot`,'<a class="botJump" href="#agents">'+icon('agents')+' Paper bots</a>'+cta('researchCsv','Export','down')+cta('checks','Review checks','shield',mode,'main'))
  if(!r)return title+'<div class="box empty">Research data unavailable. Refresh the page to try again.</div>'
  const t=r.test, stress=r.stress, dates=Object.keys(t.daily).sort()
  const keyTabs=Object.keys(names).filter(k=>trials[k]).map(k=>[k,testNames[k]])
  if(!names[mode])keyTabs.push([mode,({sensitivity:'15 min',autumn:'Sep–Oct',confirmation:'Oct–Nov',both:'Archives',filters:'Noon'})[mode]])
  const control=picker('model',mode,keyTabs)
  const altName=mode==='maker'?'Stricter fills':'2¢ slippage'
  const summary=sources.tape?.stats
  return title+`<div class="deskGrid">
    <section class="box surface bookChart glow">
     <div class="row headChart"><h2>Strategy P&L</h2>${control}</div>
     <div class="row totalRow"><div><div class="headlineNum">${cash(t.pnl)} <span class="returnPill ${tone(t.pnl)}">${t.pnl>0?'+':''}${pct(t.pnl/500,2)}</span></div>
     <div class="descr">${dates.length?`${dt(dates[0])} – ${dt(dates.at(-1))} · `:''}${['autumn','confirmation','both','filters'].includes(mode)?'Earlier sample':'Later test'} · $500 start</div></div>
     ${picker('chart',chartType,[['cash','Net'],['draw','Drawdown']])}</div>
     <div class="legend"><span class="key"><i class="testKey"></i>Base case</span><span class="key"><i class="stressKey"></i>${altName}</span></div>
     <div id="researchPlot" tabindex="0" role="group" aria-label="Cumulative settled returns, use the arrow keys for daily values"></div>
     <div class="numRow">
     ${fig('Positions',cnt(t.count),`${cnt(t.wins)} profitable`)}
     ${fig('Max. drawdown',pct(t.maxDrawdown,2),'Settled equity')}
     ${fig('Stress P&L',cash(stress.pnl),`${cnt(stress.count)} positions`,tone(stress.pnl))}
     ${fig('Checks',gateCount(r),mode==='sensitivity'?'Exploratory':r.passed?'Sample pass':'On hold')}</div>
    </section>
    ${satelliteCard()}
    </div>
    <section class="box gap matrix">${head('Strategy comparison','Each rule starts with the same $500. Select a row to inspect the result.',link('audit','Earlier audit'))}
      ${table(['Strategy','Validation','Test P&L','Stress','Win rate','Checks','Status'],testKeys().map(k=>{
        const m=trials[k],v=m.test
        return `<tr data-rule="${k}" class="${k===mode?'focus':''}"><td><button class="nameBtn" data-ux="model" data-val="${k}">${icon(k==='maker'?'layers':k==='spot'?'pulse':'cloud')} ${esc(names[k]||testNames[k])}</button></td><td class="${tone(m.validation.pnl)}">${cash(m.validation.pnl)}</td><td class="${tone(v.pnl)}">${cash(v.pnl)}</td><td class="${tone(m.stress.pnl)}">${cash(m.stress.pnl)}</td><td>${pct(v.count?v.wins/v.count:null)}</td><td>${gateCount(m)}</td><td><button class="bare" data-ux="checks" data-val="${k}">${rating(m)}</button></td></tr>`}))}
      <div class="explain">The 15-minute delay passed in December after we had seen the results. ${trials.both?.attribution?'Across both earlier samples it won '+cnt(trials.both.test.wins)+' of '+cnt(trials.both.test.count)+' trades. Fees and slippage turned '+cash(trials.both.attribution.test.gross)+' into '+cash(trials.both.test.pnl)+' on one $500 account. Select its status to see the breakdown. ':''}The noon filters failed in development. Chart drawdown uses daily closes. The maximum tracks every settlement.</div>
    </section>
    <div class="grid infoGrid">
     <section class="box pad glow"><div class="row"><h2>Insider filings</h2>${cta('feed','View all','next','filings','link')}</div>
       <p class="descr">SEC Form 4 · ${f?cnt(f.stats.filings)+' filings reviewed':'Data unavailable'}</p>
       ${(f?.rows||[]).filter((v,i,a)=>a.findIndex(t=>t.ticker===v.ticker)===i).slice(0,4).map(v=>`<button class="tickerRow" data-ux="filing" data-val="${f.rows.indexOf(v)}"><b>${esc(v.ticker)}</b><span>${esc(v.issuer)}</span><strong class="${v.side==='Buy'?'pos':'neg'}">${v.side} · ${compact(v.amount)}</strong></button>`).join('')}
     </section>
     <section class="box pad glow"><div class="row"><h2>Unusual volume</h2>${cta('feed','Open screen','next','tape','link')}</div>
       <p class="descr">${summary?`${cnt(summary.markets)} markets sampled · ${cnt(summary.flagged)} alerts`:'No activity snapshot loaded'}</p>
       ${(sources.tape?.rows||[]).slice(0,4).map((v,i)=>`<button class="tickerRow" data-ux="block" data-val="${i}"><b>${amount(v.multiple,1)}×</b><span>${esc(v.title)}</span><strong>${cnt(v.volume)} shares</strong></button>`).join('')||'<div class="empty">No comparable windows</div>'}
     </section>
    </div>`
}
function graph(){
  const el=$('#researchPlot')
  if(!el)return
  const r=report(),w=el.clientWidth,h=el.clientHeight
  if(w<100)return
  const at=time=>new Date(time).toISOString().slice(0,10)
  const days=[...Object.keys(r.test.daily),...Object.keys(r.stress.daily)].sort()
  if(!days.length){el.innerHTML='<p>No settled positions</p>';return}
  const times=[]
  for(let t=Date.parse(days[0])-86400000;t<=Date.parse(days.at(-1));t+=86400000)times.push(at(t))
  const draw=chartType==='draw'
  function series(data){
    let bal=500,high=500
    return times.map(k=>{
      bal+=data[k]||0;high=Math.max(bal,high)
      return draw?(bal/high-1)*100:bal-500
    })
  }
  const a=series(r.test.daily),b=series(r.stress.daily),n=a.length-1
  const low=Math.min(...a,...b),high=Math.max(...a,...b),pad=Math.max(.02,(high-low)*.09)
  const lo=low-pad,hi=high+pad,L=w<430?49:60,R=14,H=h-37
  const x=i=>L+i/n*(w-L-R),y=p=>10+H*(hi-p)/(hi-lo)
  const pairs=data=>data.map((v,i)=>`${x(i)},${y(v)}`).join(' ')
  const fmt=v=>draw?(Math.abs(v)<.001?'0':amount(v,2))+'%':cash(Math.round(v*100)/100)
  let ticks=''
  const count=Math.min(n+1,w<430?4:6)
  for(let i=0;i<5;i++){
    const val=high-(high-low)*i/4
    ticks+=`<path d="M${L} ${y(val)} H${w-R}" stroke="var(--line)" stroke-dasharray="3 5"/><text x="${L-9}" y="${y(val)+4}" text-anchor="end">${draw?amount(val,1)+'%':money(val).replace(/\.00$/,'')}</text>`
    if(high===low)break
  }
  for(let i=0;i<count;i++){
    const j=Math.round(i*n/(count-1))
    ticks+=`<text x="${x(j)}" y="${h-3}" text-anchor="${i===count-1?'end':i?'middle':'start'}">${j?dt(times[j]):'Start'}</text>`
  }
  el.innerHTML=`<svg width="${w}" height="${h}" role="img" aria-label="${draw?'Daily drawdown':'Cumulative P and L'} compared with higher friction">
    <defs><linearGradient id="plArea" x2="0" y2="1"><stop stop-color="var(--curve)" stop-opacity=".31"/><stop offset="1" stop-color="var(--curve)" stop-opacity=".01"/></linearGradient></defs>${ticks}
    <path d="M${L} ${y(0)}H${w-R}" stroke="var(--muted)" stroke-dasharray="2 5"/>
    <polygon points="${L},${H+10} ${pairs(a)} ${x(n)},${H+10}" fill="url(#plArea)"/>
    <polyline points="${pairs(b)}" fill="none" stroke="var(--contrast)" stroke-width="1.85" stroke-linejoin="round" stroke-dasharray="5 4"/>
    <polyline points="${pairs(a)}" class="curvePath" fill="none" stroke="var(--curve)" stroke-width="2.55" stroke-linejoin="round" stroke-linecap="round"/>
    <circle r="8" cx="${x(n)}" cy="${y(a[n])}" opacity=".21" fill="var(--curve)"/>
    <circle r="4" cx="${x(n)}" cy="${y(a[n])}" stroke="white" fill="var(--curve)"/>
    <g class="tracker" visibility="hidden"><path d="M0 7V${H+10}" stroke="var(--muted)" stroke-width="1"/><circle r="4" fill="var(--curve)" stroke="white"/><circle r="3" fill="var(--contrast)" stroke="white"/></g>
    </svg><div class="chartTip" role="status" hidden></div>`
  let idx=n
  const tip=el.querySelector('.chartTip'),mark=el.querySelector('.tracker')
  function show(i){
    idx=Math.max(0,Math.min(i,n))
    tip.hidden=false;tip.style.left=Math.min(w-158,Math.max(0,x(idx)+(x(idx)<w*.53?14:-169)))+'px'
    tip.innerHTML=`<strong>${idx?dt(times[idx],true):'Start'}</strong><br>Base &nbsp; ${fmt(a[idx])}<br>Stress &nbsp; ${fmt(b[idx])}`
    mark.setAttribute('visibility','visible');mark.setAttribute('transform','translate('+x(idx)+',0)')
    mark.children[1].setAttribute('cy',y(a[idx]));mark.children[2].setAttribute('cy',y(b[idx]))
  }
  el.onpointermove=el.onpointerdown=e=>show(Math.round(n*(e.clientX-el.getBoundingClientRect().left-L)/(w-R-L)))
  el.onblur=el.onpointerleave=()=>{tip.hidden=true;mark.setAttribute('visibility','hidden')}
  el.onfocus=()=>show(n)
  el.onkeydown=e=>{if(['ArrowRight','ArrowLeft'].includes(e.key)){e.preventDefault();show(idx+(e.key==='ArrowRight'?1:-1))}}
}
const compact=n=>'$'+Intl.NumberFormat('en-US',{notation:'compact',maximumFractionDigits:2}).format(n)
const orbit=()=>sources.orbital?.regions[region]
function satelliteCard(large=false){
  const d=sources.orbital,r=orbit()
  if(!r)return '<div class="box empty">Satellite scenes unavailable.</div>'
  const [a,b]=r.frames
  const metric=v=>v==null?'—':amount(v,2)+'%'
  const delta=a.metric==null||b.metric==null?null:b.metric-a.metric
  const image=v=>`<img src="${esc(v.image)}" alt="${esc(r.name)} from NOAA-20, ${v.date}" draggable="false">`
  return `<section class="box orbital ${large?'bigEarth':''}">
    <div class="row orHead"><div><h2>Satellite imagery</h2><div class="descr">${esc(d.layer)}</div></div>
    <select id="place" aria-label="Observation region">${d.regions.map((x,i)=>`<option value="${i}" ${i===region?'selected':''}>${esc(x.name)}</option>`).join('')}</select></div>
    <div class="earth" style="--split:${split}%">${image(b)}<div class="sceneA">${image(a)}</div>
      <time>${dt(a.date)}</time><time>${dt(b.date)}</time>
      <div class="thumb" aria-hidden="true"><span>${icon('grip')}</span></div>
      <input aria-label="Compare satellite images" type="range" id="swipe" min="0" max="100" value="${split}">
    </div>
    <div class="earthData"><div class="row">
      <strong>Cloud tops ≥ 8 km</strong>${delta==null?'':tag((delta>0?'+':'')+amount(delta,2)+' pp','soft')}
    </div>
    <div class="numRow">${[a,b].map(s=>fig(dt(s.date),metric(s.metric),`${metric(s.coverage)} coverage`)).join('')}</div>
    <p>Share of valid cloud-top pixels. Coverage measures the fraction of the map with a reading.</p>
    <div class="row mini">${safeSource(b.url,'NASA GIBS')}${large?safeSource(b.metricUrl,'Cloud data'):cta('feed','Expand','expand','orbital','link')}</div></div>
   </section>`
}
function earthView(){
  const r=orbit()
  if(!r)return satelliteCard()
  return `<div class="grid earthGrid">${satelliteCard(true)}
   <div class="box pad copy"><h2>${esc(r.name)}</h2><p class="descr">${esc(r.context)}</p>
   ${sources.orbital.regions.map((item,i)=>`<button data-ux="region" data-val="${i}" class="locRow ${region===i?'picked':''}"><img src="${esc(item.frames[1].image)}" alt=""><span><b>${esc(item.name)}</b><small>${esc(item.sector)}</small></span>${icon('next')}</button>`).join('')}
   <h3>Viewing the scenes</h3><p>Drag the divider or use the arrow keys. ${esc(sources.orbital.attribution)}.</p>
   <p>${esc(sources.orbital.caveat)} We excluded imagery from historical forecasts.</p>
   ${r.frames.map(v=>`<div class="line">${safeSource(v.url,dt(v.date)+' image')}${safeSource(v.metricUrl,'Measurements')}</div>`).join('')}</div></div>`
}
const dataSelect=(id,title,values)=>`<label>${title}<select id="f-${id}" data-filter="${id}">${values.map(([k,v])=>`<option value="${k}" ${filters[id]===k?'selected':''}>${v}</option>`).join('')}</select></label>`
function records(){
  const list=sources.filings?.rows||[]
  const cutoff=filters.asOf?Date.parse(filters.asOf+'Z'):Infinity
  return list.filter(x=>[x.ticker,x.issuer,x.role].join(' ').toLowerCase().includes(filters.text.toLowerCase().trim())
   &&(filters.side==='All'||x.side===filters.side)
   &&(filters.plan==='All'||x.planned===(filters.plan==='marked'))
   &&x.amount>=Number(filters.min||0)&&Date.parse(x.accepted)<=cutoff)
   .sort((a,b)=>filters.order==='amount'?b.amount-a.amount:Date.parse(b.accepted)-Date.parse(a.accepted))
}
function fillTable(){
  if(!$('#insiderTable'))return
  const d=sources.filings,rows=records()
  $('#numMatches').textContent=cnt(rows.length)+' of '+cnt(d.rows.length)+' transactions'
  $('#insiderTable').innerHTML=table(['Issuer','Side','Role','Transaction value','Trade date','Accepted · UTC','Plan flag','Source'],rows.map(r=>`<tr>
  <td><button class="issuer" data-ux="filing" data-val="${d.rows.indexOf(r)}"><b>${esc(r.ticker)}</b><small>${esc(r.issuer)}</small></button></td>
  <td>${tag(r.side,r.side==='Buy'?'posTag':'negTag')}</td><td>${esc(r.role)}</td><td>${money(r.amount)}</td><td>${dt(r.date,true)}</td><td>${dt(r.accepted,true,true)}</td><td>${r.planned?'Marked':'Unmarked'}</td><td>${safeSource(r.url,'EDGAR')}</td></tr>`))
}
function filings(){
  const d=sources.filings
  if(!d)return '<div class="box empty">No filing snapshot available</div>'
  return `<div class="box gap">${head('Public insider transactions',`${dt(d.asOf,true,true)} UTC · ${cnt(d.stats.filings)} filings reviewed · ${d.stats.purchases} buys · ${d.stats.sales} sales`,cta('csv','Export filtered','down'))}
    <div class="filterBand">
      <label>Search<input type="search" data-filter="text" value="${esc(filters.text)}" placeholder="Issuer, ticker or role"></label>
      ${dataSelect('side','Side',[['All','All'],['Buy','Buy'],['Sell','Sell']])}
      ${dataSelect('plan','10b5-1',[['All','All'],['marked','Marked'],['unmarked','Unmarked']])}
      <label>Minimum value<input data-filter="min" type="number" min="0" value="${esc(filters.min)}"></label>
      <label>Accepted by · UTC<input data-filter="asOf" type="datetime-local" value="${esc(filters.asOf)}" step="1"></label>
      ${dataSelect('order','Sort by',[['amount','Largest'],['time','Newest']])}
    </div>
    <div class="row countResults"><span id="numMatches" aria-live="polite"></span>${cta('clear','Clear filters','','','link')}</div>
    <div id="insiderTable"></div>
    <div class="explain">Only priced, non-derivative Form 4 purchases and sales in the sample. A trade can precede public disclosure by days. The plan indicator applies to the entire filing. Unmarked filings can still involve planned transactions. Entries can share a filing. These disclosures do not establish wrongdoing or predict any contract’s outcome.</div>
    </div>`
}
function showFiling(i){
  const r=sources.filings.rows[i]
  modal(r.ticker+' · '+r.side,`<p class="descr">${esc(r.issuer)} · ${esc(r.security)}</p><div class="rule"></div>
  ${line('Transaction date',dt(r.date,true))}${line('SEC acceptance',dt(r.accepted,true,true)+' UTC')}
  ${line('Reported role',esc(r.role))}${line('Ownership',esc(r.ownership))}
  ${line('Shares',amount(r.shares,3))}${line('Reported price','$'+amount(r.price,4))}
  ${line('Gross amount',money(r.amount))}${line('10b5-1 plan',r.planned?'Marked on filing':'Unmarked')}
  <div class="note">Read the filing footnotes for indirect ownership, price ranges, currency and any related transactions.</div>${safeSource(r.url,'Open SEC filing')}`)
}
let flaggedOnly=false
function unusual(){
  const d=sources.tape
  if(!d)return '<section class="box empty">Volume snapshot unavailable</section>'
  const list=flaggedOnly?d.rows.filter(x=>x.flagged):d.rows
  return `<section class="box gap">${head('Unusual volume',`Polymarket · ${dt(d.asOf,true,true)} UTC · Research only`,picker('flags',flaggedOnly?'alerts':'all',[['all','All windows'],['alerts','Alerts']]))}
  <div class="numRow tapeStats">${fig('Markets sampled',cnt(d.stats.markets),'Non-sports')}${fig('Comparable',cnt(d.stats.eligible),'With enough activity')}${fig('Taker fills',cnt(d.stats.trades),'Including baselines')}${fig('Alerts',cnt(d.stats.flagged),'Latest window')}</div>
  ${table(['Contract','Category','Direction','Volume','Prior median','Ratio','Fills','Flag'],list.map(r=>`<tr><td><button class="contractName" data-ux="block" data-val="${d.rows.indexOf(r)}">${esc(r.title)}</button></td><td>${esc(r.category)}</td><td>${esc(r.side)}</td><td>${cnt(r.volume)}</td><td>${cnt(r.baseline)}</td><td class="ratio">${amount(r.multiple,2)}×</td><td>${cnt(r.count)}</td><td>${r.flagged?tag('Alert','warn'):'—'}</td></tr>`))}
  <div class="explain">${esc(d.scope)} Volume is in shares. A surge can reflect public news or an unusually low baseline. No identity or insider knowledge is inferred. This public Polymarket dataset is separate from the Polymarket US scanner.</div></section>`
}
function showBlock(i){
  const r=sources.tape.rows[i]
  modal('Volume comparison',`<p class="descr">${esc(r.title)}</p><div class="rule"></div>
   ${line('Start · UTC',dt(r.start,true,true))}${line('End · UTC',dt(r.end,true,true))}
   ${line('Share volume',amount(r.volume,2))}${line('Taker fills',cnt(r.count))}${line('Dominant side',esc(r.side))}${line('Earlier active windows',r.samples)}${line('Median shares',amount(r.baseline,2))}${line('Multiple',amount(r.multiple,2)+'×')}
   <div class="note">A directional label requires at least 70% of share volume on one side. Splitting a single order into many fills can inflate the count.</div>${safeSource(r.url,'Public market source')}`)
}
let teamData=null, pickedBook='all', teamBusy=false, disconnected=false, teamTimer=0
const onDevice=location.origin==='http://127.0.0.1:8787'
const teamMoney=v=>money(v/100), tinyTime=s=>dt(s*1000,false,true)+' UTC'
const titleFor={stable:'Stable',target:'Target 10%',lab:'Lab strategy'}
const teamJobs={stable:'Prioritize capital preservation',target:'10% expected entry · 10% net exit',lab:'Test our 15-minute weather model'}
const roles=[['CFO','Risk budget'],['Analyst','Station reports'],['Quant','Odds & size'],['Skeptic','Downside'],['CEO','Final decision']]
const readTeam=async manual=>{
  if(teamBusy){if(manual)toast("Checking the latest scan…");return}
  teamBusy=true
  try{
    const remote='https://raw.githubusercontent.com/noahlindblade1/BOT/paper-feed/team.json'
    const online=!window.privateResearch&&!onDevice
    const url=online?remote+'?t='+Math.floor(Date.now()/30000):'./team.json'
    const data=window.privateResearch?sources.team:await fetch(url,{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(16000)}).then(r=>{if(!r.ok)throw Error();return r.json()})
    if(data&&data.accounts?.length===3&&Number.isFinite(data.asOf)){
      if(teamData&&data.asOf<teamData.asOf)throw Error('Out-of-order ledger')
      const changed=!teamData||data.asOf>teamData.asOf||(data.exitAsOf||0)>(teamData.exitAsOf||0)||disconnected||data.source!==teamData.source
      disconnected=false
      if(changed)teamData=data
      if(manual)toast(changed?'Updated paper accounts':'Showing the latest saved scan')
      if(location.hash==='#agents'&&!$('#dialog').open&&(changed||!$('.portfolio')||manual||Date.now()/1000-data.asOf>Math.max(data.interval*1.7,300)||data.radar?.opportunities?.length)){
        const expanded=['scanBreakdown','modelBreakdown'].filter(id=>document.getElementById(id)?.open)
        render()
        for(const id of expanded){const node=document.getElementById(id);if(node)node.open=true}
      }
    }else if(manual)toast('Waiting for a first scan')
  }catch{
    if(manual)toast('Feed unavailable. Showing the last saved scan.')
    if(!disconnected&&location.hash==='#agents'&&!$('#dialog').open){
      disconnected=true
      render()
    }
  }finally{teamBusy=false}
}
function teamNotes(){
  modal('Paper trading desk',`<p>Each simulation starts with $10,000. Equity includes open positions at the last available bid. All three portfolios can use the same book.</p>
    <h3>Run the shared scanner on Windows</h3><p>Extract the <a class="link" href="https://github.com/noahlindblade1/BOT/archive/refs/heads/main.zip">project ZIP</a> to a permanent folder. Run <code>Install-Market-Lab.cmd</code> there, approve any missing tools and sign in to GitHub. Leave Windows signed in, online and awake. Run <code>Check-Market-Lab.cmd</code> after two cycles.</p>
    <p>The PC requests a scan every five minutes. GitHub can fill gaps but may start late. This page checks for updates every 30 seconds. Use the scan monitor to check actual starts.</p>
    <p>Start-Agents.cmd runs separate local accounts. Phone alerts follow the shared ledger only.</p>
    ${safeSource('https://github.com/noahlindblade1/BOT/blob/main/scripts/windows.md','Windows instructions')}`)
}
const sparkTeam=a=>{
  const v=(a.history||[]).slice(-60).map(h=>Number(h.equity))
  if(v.length<2)return '<div class="noTrack">Equity history begins at the next price change</div>'
  const high=Math.max(...v,1000000), low=Math.min(...v,1000000)
  const y=x=>high===low?19:4+30*(high-x)/(high-low)
  return `<svg class="track" viewBox="0 0 260 38" preserveAspectRatio="none" aria-label="Marked equity for the last ${v.length} observations"><path d="M0 ${y(1000000)}H260" stroke="currentColor" opacity=".35" stroke-dasharray="3 4"/><polyline points="${v.map((n,i)=>`${260*i/(v.length-1)},${y(n)}`).join(' ')}" stroke="currentColor" fill="none" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`
}
const azTime=ts=>Number.isFinite(ts)?new Date(ts*1000).toLocaleString('en-US',{timeZone:'America/Phoenix',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit'})+' AZ':'Unavailable'
const runnerName=r=>r==='windows'?'Windows PC':r==='github'?'GitHub backup':r==='local'?'Local session':'Saved copy'
function accountPnl(s,a){
  const ok=!(s.markErrors??s.errors)?.length&&!a.staleMarks&&!a.positions.some(p=>p.stale)
  const net=a.equity-1000000,open=net-a.realized
  return `<div class="fundValue">${teamMoney(a.equity)} <small>${ok?'equity':'last mark'}</small></div>
    ${sparkTeam(a)}
    ${line('Since launch',ok?cash(net/100):'Unavailable',ok?tone(net):'')}
    ${line('Realized',cash(a.realized/100),tone(a.realized))}
    ${line('Open P&L',ok?cash(open/100):'Unavailable',ok?tone(open):'')}`
}
function runnerPanel(s,now,current){
  const recent=(s.recentScans||[]).slice(-12).reverse()
  const last=recent[0],prev=recent[1],gap=last&&prev?last.start-prev.start:null
  const delta=gap==null?'Waiting for next scan':`${Math.floor(gap/60)}m ${gap%60}s between starts`
  const slow=now-s.asOf>600||s.asOf>now+5
  const venue=s.radar?.venues||[],discovery=s.radar?.asOf
  const fresh=current&&!s.exitErrors?.length&&discovery&&!s.radar.verificationError&&venue.length===2&&venue.every(v=>!v.errors?.length)
  const opportunities=fresh?(s.radar.opportunities||[]).filter(o=>o.verifiedAt<=now&&now<Math.min(o.verifiedAt+90,o.expiresAt)&&o.net>0):[]
  const incomplete=venue.some(v=>!v.complete||v.resumed||v.errors?.length)
  const count=venue.reduce((n,v)=>n+v.listed,0)
  const rows=recent.map(r=>`<tr><td>${azTime(r.start)}</td><td>${runnerName(r.runner)}</td><td>${cnt(r.at-r.start)}s</td><td>${r.marks?'OK':'Check marks'}</td><td>${r.signals?'OK':'Paused'}</td><td>${r.coverage?'OK':'Check feed'}</td></tr>`)
  return `<section class="box pad gap scannerPulse" id="scanMonitor">
    <div class="row"><h2>Scan monitor</h2>${safeSource('https://github.com/noahlindblade1/BOT/blob/main/scripts/windows.md','Windows setup')}</div>
    <div class="pulseGrid">
      <div><small>Last publisher</small><b>${runnerName(s.runner)}</b><span>${last?'Started '+azTime(last.start):'New runner data pending'}</span></div>
      <div><small>Schedule</small><b class="${slow?'neg':''}">${slow?'Check feed':s.interval===300?'Every 5 min':s.interval?cnt(s.interval)+'s interval':'Unavailable'}</b><span>${delta}</span></div>
      <div><small>Non-sports listings</small><b>${discovery?cnt(count):'Unavailable'}</b><span>${!discovery?'No new catalog data':incomplete?'Partial scan · resumes next run':'Both catalogs reached the end'}</span></div>
      <div><small>Fresh opportunities</small><b>${fresh?cnt(opportunities.length):'Unavailable'}</b><span>${s.radar?.verificationError?'Book recheck unavailable':!fresh?'Awaiting a clean scan':'After costs and book recheck'}</span></div>
    </div>
    ${opportunities.map(o=>`<div class="note" data-valid-until="${Number(o.expiresAt)}"><strong>${esc(o.title)} · ${cash(o.net)} estimated net</strong><br>${cnt(o.qty)} each · ${o.legs.map(l=>esc(l.id)+' '+esc(l.side)+' '+amount(100*l.price,2)+'¢').join(' · ')} · ${money(o.cost)} total including fees and slippage. Checked ${azTime(o.verifiedAt)}. All legs must fill. Prices may move.</div>`).join('')}
    <details id="scanBreakdown"><summary>Recent starts and market coverage</summary>
      ${rows.length?table(['Started · Arizona','Runner','Scan time','Valuation','Entries','Catalog feeds'],rows):'<p>Waiting for scan history.</p>'}
      ${discovery?venue.map(v=>`<h3>${esc(v.venue)} · ${cnt(v.listed)} listings</h3><p>${cnt(v.quoted)} two-sided quotes · ${cnt(v.tight)} within 5¢${v.baskets!=null?' · '+cnt(v.baskets)+' baskets priced':''} · ${v.complete?'End reached':'Partial'}${v.resumed?' · continued from prior scan':''}</p>
      <div class="categoryCounts">${Object.entries(v.categories).sort((a,b)=>b[1]-a[1]).map(([k,n])=>tag(`${k} · ${cnt(n)}`)).join('')}</div>
      ${v.errors?.length?`<p class="neg">${esc(v.errors.join(' · '))}</p>`:''}`).join(''):''}
      <p>Counts cover this scan only. Kalshi baskets require matching rules and a second price and depth check. Polymarket US quotes are for research. Individual bot entries still use weather data.</p>
    </details></section>`
}
function targetPanel(){
  const r=sources.target
  if(!r)return ''
  const rows=r.models.map(m=>`<tr><td>${esc(m.model)}</td><td>${pct(m.validation.roi,2)}</td><td>${cnt(m.later.trades)}</td><td>${cnt(m.later.exits)}</td><td class="${tone(m.later.net)}">${pct(m.later.roi,2)}</td><td>${m.later.trades?cash(m.later.net/100):'—'}</td><td>${m.passed?'Passed':'Held back'}</td></tr>`)
  return `<section class="box pad gap scannerPulse" id="targetReport">
    <div class="row"><h2>Target 10% · Model review</h2>${safeSource('https://github.com/noahlindblade1/BOT/blob/main/scripts/target.md','Method')}</div>
    <p>The weather rule tops out at 5.67% expected return after entry costs. Target can still exit an existing position at a 10% net gain. None of the five alternatives passed both periods.</p>
    <details id="modelBreakdown"><summary>Compare five models across ${cnt(r.contracts)} Kalshi contracts</summary>
    ${table(['Forecast','Dec 5–14 ROI','Later trades','10% exits','Dec 15–29 ROI','Later net','Decision'],rows)}
    <p>December 2026 · UTC · 10 contracts per entry. Hourly quotes cannot confirm available size or actual fills. Returns include fees and slippage. Losses at settlement can outweigh earlier exits.</p></details></section>`
}

function agents(){
  if(!teamData&&!onDevice&&(window.privateResearch||disconnected))teamData=sources.team
  const s=teamData
  const now=Date.now()/1000, age=now-(s?.asOf||0)
  const current=s&&!window.privateResearch&&!disconnected&&!s.errors?.length&&!s.accounts.some(a=>a.staleMarks)&&s.source!=='snapshot'&&age>=0&&age<=Math.max(s.interval*1.7,300)
  const status=window.privateResearch?'Offline copy':disconnected?'Feed unavailable':!s?'Connecting':s.errors?.length?'Incomplete scan':s.accounts.some(a=>a.staleMarks)?'Stale prices':s.source==='snapshot'?'Saved snapshot':!current?'Last saved scan':onDevice?'Local feed':'Live feed'
  const title=heading('Paper trading bots',`<span class="feedState ${current?'fresh':''}">${status}</span>${s?' Last scan '+azTime(s.asOf):''}`,cta('teamInfo','Setup','sliders')+(!window.privateResearch?cta('teamRefresh','Refresh','pulse','','main'):''))
  if(!s)return title+`<div class="box pad copy" role="status"><h2>${onDevice?'Waiting for a local scan':disconnected?'Unable to reach the shared ledger':'Connecting to the trading desk…'}</h2><p>${onDevice?'Launch Start-Agents.cmd or node scripts/start.mjs --team for local accounts. The first scan can take a minute.':'Three $10,000 paper accounts · Stable, Target 10% and Lab. ' +safeSource('https://github.com/noahlindblade1/BOT/tree/paper-feed','View shared ledger')}</p></div>`
  const picks=s.accounts.filter(a=>pickedBook==='all'||pickedBook===a.id)
  const entries=picks.flatMap(a=>a.positions.map(p=>`<tr><td>${titleFor[a.id]}</td><td>${esc(p.title)}${a.id==='target'&&p.requiredBid?`<div class="descr">Exit needs at least ${cnt(p.requiredBid)}¢ bid for all ${cnt(p.qty)}</div>`:''}</td><td>${cnt(p.qty)}</td><td>${cnt(p.price)}¢</td><td>${teamMoney(p.cost)}</td><td>${p.stale?'Stale':p.mark==null?'—':cnt(p.mark)+'¢'}</td><td>${azTime(p.at)}</td></tr>`))
  const log=s.reviews.map((r,i)=>({...r,i})).filter(r=>pickedBook==='all'||pickedBook===r.account)
  return title+`<div class="agentJump gap">
    <div><b>3 bots</b> <span>·</span> ${s.accounts.reduce((n,a)=>n+a.positions.length,0)} open <span>·</span> ${runnerName(s.runner)}</div>
    <div>${cta('teamScroll','Positions','layers','activeTrades','bare')}${cta('teamScroll','Reviews','next','agentLog','bare')}</div></div>
    <div class="portfolio gap">${s.accounts.map(a=>`<section class="surface box glow fund" data-book="${a.id}">
    <div class="row"><h2>${titleFor[a.id]}</h2>${cta('teamOpen',a.positions.length+' open','next',a.id,'bookOpen')}</div>
    <div class="descr">${teamJobs[a.id]}</div>
    ${accountPnl(s,a)}
    <div class="row infoBar"><span>${cnt(a.closed-(a.sold||0))} settled${a.sold?' · '+cnt(a.sold)+' sold':''}${a.staleMarks?' · '+cnt(a.staleMarks)+' stale marks':''}</span>${cta('teamAccount','Risk limits','shield',a.id,'bare')}</div>
   </section>`).join('')}</div>
   ${runnerPanel(s,now,current)}
   <div class="teamFilter row gap"><h2>Trading activity</h2>${picker('teamPick',pickedBook,[['all','All'],['stable','Stable'],['target','Target'],['lab','Lab']])}</div>
   <section id="activeTrades" class="box gap tradesNow">${head('Open positions · '+entries.length,'Paper YES entries · Costs include fees and slippage')}${entries.length?table(['Account','Contract','Shares','Fill','Cost','Bid mark','Opened'],entries):'<div class="empty">No open positions for this selection.</div>'}</section>
   <section class="box pad gap teamBrief glow"><div class="row"><h2>CEO briefing</h2>${cta('teamPhone','Phone alerts','pulse','','bare')}</div><p>${esc(s.brief)}</p>
   <div class="descr">${runnerName(s.runner)+' · '}${cnt(s.cycles)} scans · ${cnt(s.stations)} stations · ${cnt(s.books)} weather books · ${cnt(s.signals)} confirmed signals in the last scan</div>
   ${s.errors?.length?`<div class="note warn">${esc(s.errors.join(' · '))}</div>`:''}
   <div class="handoff">${roles.map(([r,t],i)=>`<div><b>${r}</b><small>${t}</small></div>`+(i<4?icon('next'):'')).join('')}</div></section>
   ${targetPanel()}
   <section id="agentLog" class="box gap agentLog">${head('Decision log','Trace an order through each review')}${log.length?table(['Arizona','Account','Contract','Decision','Review'],log.slice(0,50).map(r=>`<tr><td>${azTime(r.at)}</td><td>${titleFor[r.account]}</td><td>${esc(r.title||r.ticker)}</td><td>${tag(esc(r.decision),r.decision==='Buy'?'posTag':'soft')}</td><td>${cta('teamDetail','Trace','next',r.i,'bare')}</td></tr>`)):'<div class="empty">No qualifying proposals yet. The accounts keep cash until a signal passes review.</div>'}</section>
   <div class="note">Each simulation starts with $10,000. Equity includes open positions at the last available bid. Review the timestamp before using a saved result. Accounts share observations and can compete for the same liquidity. A 10% take-profit threshold does not assure a profitable exit. No real money is connected.</div>`
}
function teamAction(k,v){
  const s=teamData
  if(k==='teamScroll'||k==='teamOpen'){
    if(k==='teamOpen'){pickedBook=v;render()}
    $('#'+(k==='teamOpen'?'activeTrades':v))?.scrollIntoView({behavior:reduce()?'instant':'smooth',block:'start'})
    return
  }
  if(k==='teamInfo')return teamNotes()
  if(k==='teamRefresh')return readTeam(true)
  if(k==='teamPick'){pickedBook=v;render();return}
  if(k==='teamPhone')return modal('CEO phone alerts',`<p>Inkbox delivery is managed privately through ChatGPT. This page shows the shared paper ledger. It cannot view your phone number or verify private schedules.</p><p>${esc(s.brief)}</p>${safeSource('https://github.com/noahlindblade1/BOT/blob/main/scripts/team.md#phone-alerts','Phone setup')}`)
  if(k==='teamAccount'){
    const a=s.accounts.find(x=>x.id===v)
    modal(titleFor[v],`<p>${teamJobs[v]}</p>${line('Initial balance','$10,000.00')}${line('Available cash',teamMoney(a.cash))+line('Capital committed',teamMoney(a.exposure))+line('Maximum per trade',teamMoney(a.limit))}${line('Maximum exposure',teamMoney(a.ceiling))+line('Drawdown pause',pct(a.stop))}${line('Kelly fraction',pct(a.kelly))}${line('Equity change',cash((a.equity-1000000)/100),tone(a.equity-1000000))}<div class="note">Each simulation can use at most the displayed depth. Losses are possible on every account.</div>`)
  }
  if(k==='teamDetail'){
    const r=s.reviews[+v]
    modal(titleFor[r.account]+' · '+r.decision,`<h3>${esc(r.title||r.ticker)}</h3><p class="descr">${tinyTime(r.at)} · ${esc(r.ticker)}</p>${r.steps.map(st=>`<div class="reviewStep"><div class="row"><strong>${esc(st.role)}</strong>${tag(st.ok?'Clear':'Hold',st.ok?'posTag':'warn')}</div><p>${esc(st.text)}</p></div>`).join('')}`)
  }
}
function mountTeam(){
  clearInterval(teamTimer)
  if((location.hash&&location.hash!=='#agents')||window.privateResearch)return
  const sync=()=>{if(!document.hidden&&!$('#dialog').open)readTeam(false)}
  if(!teamBusy&&(!teamData||disconnected||Math.abs(Date.now()/1000-teamData.asOf)>60))sync()
  teamTimer=setInterval(sync,onDevice?15000:30000)
  for(const node of document.querySelectorAll('[data-valid-until]')){
    setTimeout(()=>{if(node.isConnected){node.remove();if(location.hash==='#agents')render()}},Math.max(0,Number(node.dataset.validUntil)*1000-Date.now()+5))
  }
}
function signals(){
  return heading('Signal monitor','Public research snapshots · Excluded from model selection',cta('researchCsv','Export data','down'))+
  `<div class="signalTabs">${picker('feed',feed,[['filings','Insider filings'],['tape','Volume alerts'],['orbital','Satellite']])}</div>`+
  ({filings,orbital:earthView,tape:unusual})[feed]()
}
function exportRows(){
  const keys=['ticker','issuer','role','security','side','date','accepted','shares','price','amount','ownership','planned','url']
  const cell=x=>'"'+(typeof x==='string'&&/^\s*[=+@\-]/.test(x)?"'":'')+String(x??'').replaceAll('"','""')+'"'
  download('public-filings.csv',[keys.join(','),...records().map(v=>keys.map(k=>cell(v[k])).join(','))].join('\r\n'),'text/csv')
}
main.addEventListener('input',e=>{
  const t=e.target
  if(t.id==='swipe'){
    split=+t.value;t.closest('.earth').style.setProperty('--split',split+'%')
  }
  if(t.dataset.filter){filters[t.dataset.filter]=t.value;fillTable()}
})
main.addEventListener('change',e=>{
  if(e.target.id==='place'){
    region=+e.target.value;buzz();render();$('#place').focus({preventScroll:true})
  }
  if(e.target.id==='swipe')buzz()
})
document.addEventListener('click',e=>{
 const el=e.target.closest('[data-ux]'),row=e.target.closest('[data-rule]')
 if(!el&&!row)return
 const k=el?.dataset.ux||'model',v=el?.dataset.val||row?.dataset.rule
 if(Object.hasOwn(pref,k)){
   pref[k]=v;apply(true);preferences(k)
   if(k==='feedback')buzz(true)
   return
 }
 if(k.startsWith('team'))return teamAction(k,v)
 if(k==='pulse'){
   if(pref.feedback==='off')return toast('Haptics are turned off')
   if(!buzz(true))toast('Vibration unavailable in this browser')
   return
 }
 if(k==='done')return $('#dialog').close()
 if(k==='go'){
    $('#dialog').close()
    if(v==='prefs')return preferences()
    if(['tape','filings','orbital'].includes(v))return switchFeed(v)
    location.hash=v;return
 }
 if(k==='researchCsv')return exportResearch()
 if(k==='checks')return modelNotes(v)
 if(k==='csv')return exportRows()
 if(k==='feed')return switchFeed(v)
 if(k==='filing')return showFiling(+v)
 if(k==='block')return showBlock(+v)
 if(k==='model')mode=v
 if(k==='chart')chartType=v
 if(k==='flags')flaggedOnly=v==='alerts'
 if(k==='region')region=+v
 if(k==='clear')Object.assign(filters,{text:'',side:'All',order:'amount',min:0,asOf:'',plan:'All'})
 render()
 if(k==='model'&&row)$('#researchPlot')?.scrollIntoView({block:'center',behavior:reduce()?'instant':'smooth'})
 if(e.detail===0)document.querySelector('[data-ux="'+k+'"][data-val="'+v+'"]')?.focus({preventScroll:true})
})
// Local, dependency-free adaptation of Magic UI's Magic Card and Border Beam.
function polish(tab){
  mountTeam()
  chartWatch?.disconnect()
  if(tab==='signals')fillTable()
  if(tab==='desk'&&$('#researchPlot')){
    chartWatch=new ResizeObserver(graph);chartWatch.observe($('#researchPlot'));graph()
  }
  if(reduce())return
  for(const card of main.querySelectorAll('.glow')){
    card.onpointermove=e=>{
      if(e.pointerType!=='mouse')return
      const r=card.getBoundingClientRect()
      card.style.setProperty('--gx',e.clientX-r.left+'px')
      card.style.setProperty('--gy',e.clientY-r.top+'px')
    }
  }
  if($('.bookChart')){
    $('.bookChart').insertAdjacentHTML('afterbegin','<div class="beam" aria-hidden="true"><span></span></div>')
    if(mode!==lastKey){
      lastKey=mode
      const n=$('.headlineNum')
      n?.animate([{opacity:.6,transform:'translateY(5px)'},{opacity:1,transform:'none'}],{duration:285,easing:'ease-out'})
    }
  }
}
return {nav,reduce,polish,researchDesk,signals,agents,ready}
}
