import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { launchSettings, marketResult, refreshQuotes, step, transact } from '../bot.mjs';
import { backtest, signals } from '../engine.mjs';

const now = Date.parse('2026-12-29T19:00:00Z');
const time = (delta=0) => new Date(now + delta).toISOString();
const settings = {bankroll:500, kelly:0.25, cap:10, minEdge:0.02, maxExposure:0.2, slip:0.01, model:'shrink'};
const contract = (name='CPI') => ({
  id:'MARKET_26-' + name + '-T3.5', event:'RELEASE-' + name, title:name + ' above 3.5%',
  venue:'Kalshi', kind:'binary', series:name, category:'Economics',
  open_time:time(-5_400_000), close:time(12_600_000), as_of:time(-30_000),
  yes:0.49, no:0.52, yes_size:10, no_size:10, fee_rate:0.07
});
const proposed = (r,side='YES') => ({
  id:r.event, title:r.title, ticker:r.id, category:r.category, series:r.series,
  at:r.as_of, side, price:r[side.toLowerCase()], probability:0.60, qty:10, fees:0.18,
  cost:side === 'YES' ? 5.18 : 5.48, ev:side === 'YES' ? 0.82 : 0.52
});
const snap = (rows=[contract()]) => ({as_of:time(), venues:[{venue:'Kalshi', status:'ok'}], rows});
function cycle(options={}) {
  return step({ledger:null, settings, history:[], snapshot:snap(), clock:()=>now, warn:()=>{},
    signals:(_,s)=>s.rows.map(r=>proposed(r)), lookup:async()=>null, ...options});
}

test('paper fills reserve all-in cash and deduplicate opposing sides across runs', async () => {
  const ledger = await cycle({signals:()=>[proposed(contract()),proposed(contract(),'NO')]});
  assert.equal(ledger.positions.length,1);
  assert.equal(ledger.exposure,5.18);
  assert.equal(ledger.bankroll,500);
  assert.equal(ledger.cash,494.82);
  const replay = await cycle({ledger, signals:()=>assert.fail('Duplicate forwarded')});
  assert.deepEqual(replay,ledger);
  await assert.rejects(cycle({ledger,settings:{...settings,bankroll:501}}), /bankroll/);
});

test('a normal restart forgets experimental overrides and preserves initial capital', () => {
  const ledger = {settings:{...settings, bankroll:400, model:'favorite', slip:0}};
  const current = launchSettings(ledger);
  assert.equal(current.bankroll,400);
  assert.equal(current.model,'auto');
  assert.equal(current.slip,.01);
  assert.equal(launchSettings(ledger,{model:'favorite'}).model,'favorite');
});

test('paper booking independently checks Kelly and expected value', async () => {
  for (const kelly of [0,.001]) {
    assert.equal((await cycle({settings:{...settings,kelly}})).positions.length,0);
  }
  for (const bad of [{ev:1}, {probability:'0.60'}, {probability:Infinity}, {ev:NaN}]) {
    assert.equal((await cycle({signals:()=>[{...proposed(contract()),...bad}]})).positions.length,0);
  }
});

test('booking rejects wide spreads and tail prices even if a model proposes them',async()=>{
  // The stub proposes the same position for each setting. Only the risk guard varies.
  for (const override of [{maxSpread:.009}, {minTail:.486}]) {
    assert.equal((await cycle({settings:{...settings,...override}})).positions.length,0);
  }
  const allowed=await cycle({settings:{...settings,maxSpread:.01,minTail:.485}});
  assert.equal(allowed.positions.length,1);
});

test('paper booking requires a recent unchanged book when rechecking',async()=>{
  const row=contract();
  const verified={...row, as_of:time(-1000)};
  const check = extra => async tickers=>{
    assert.deepEqual(tickers,[row.id]);
    return new Map([[row.id,{...verified,...extra}]]);
  };
  const trade=(await cycle({recheck:check({})})).positions[0];
  assert.equal(trade.confirmed,verified.as_of);
  for(const changed of [{event:'other'}, {yes:.48}, {no:.51}, {as_of:time(-30001)},
    {yes_size:9}, {close:time(-1000)}, {as_of:time(1)}, {open_time:time(-50000)}])
    assert.equal((await cycle({recheck:check(changed)})).positions.length,0);
  for(const fail of [async()=>new Map(),async()=>{throw Error('unavailable');}]) {
    const missed=await cycle({recheck:fail});
    assert.equal(missed.positions.length,0);
    assert.deepEqual(missed.observed,[row.event]);
  }
});

test('REST quote checks require the exact active instrument, date and complementary depth',async()=>{
  const r=contract();
  const ticker=r.id;
  const get=overrides=>async url=>{
    assert.ok(url.includes('tickers='+ticker+'&limit=1'));
    return Response.json({markets:[{ticker, event_ticker:r.event, open_time:r.open_time,
      close_time:r.close, status:'active', notional_value_dollars:'1.0000', market_type:'binary',
      yes_ask_dollars:'0.4900', yes_bid_dollars:'0.4800', no_ask_dollars:'0.5200',
      yes_ask_size_fp:'12.01',yes_bid_size_fp:'8.99', ...overrides}]},
      {headers:{Date:new Date(now).toUTCString()}});
  };
  const q=(await refreshQuotes([ticker,ticker],get({}))).get(ticker);
  assert.deepEqual([q.yes,q.no,q.yes_size,q.no_size,q.event],[.49,.52,12,8,r.event]);
  for(const change of [{ticker:'X'}, {status:'inactive'}, {notional_value_dollars:'5'},
    {mve_selected_legs:[{}]}, {yes_bid_dollars:'0.47'}, {result:'yes'}])
    assert.equal((await refreshQuotes([ticker],get(change))).size,0);
  await assert.rejects(refreshQuotes([ticker],async()=>Response.json({markets:[]})),/timestamp/);
  await assert.rejects(refreshQuotes([ticker],async()=>new Response(null,{status:429})),/429/);
});

test('invalid journal costs and inconsistent payouts fail before further activity', async()=>{
  const ledger=await cycle();
  for(const changed of [{fees:0}, {cost:1}, {payout:10}, {status:'won',settled:time(),payout:0,pnl:-5.18},
    {status:'lost',settled:time(),payout:10,pnl:4.82}, {status:'lost',settled:time(-1),payout:0,pnl:-5.18}])
    await assert.rejects(cycle({ledger:{...ledger,positions:[{...ledger.positions[0],...changed}]}}));
  for(const result of [{value:1,event:'other'},{value:-.01},{value:.25},{value:'1'},{value:2}]) {
    const state=await cycle({ledger,lookup:async()=>({...result,settled:time()})});
    assert.equal(state.positions[0].status,'open');
    assert.equal(state.cash,494.82);
  }
});

test('both HTTP receipt times and trading hours must qualify, including at execution', async () => {
  const bad = [null, {...snap(),as_of:time(-120_001)}, {...snap(),as_of:time(1)},
    {...snap(),venues:[{venue:'Kalshi',status:'partial',as_of:time(-121_000)}]},
    {...snap(),venues:[{venue:'Kalshi',status:'error'}]}];
  for (const change of [{as_of:time(-120_001)}, {as_of:'bad'}, {as_of:time(1)}, {open_time:null},
    {open_time:time(-1)}, {open_time:time(-49*3_600_000)}, {close:time()}, {kind:'basket'},
    {venue:'Polymarket US'}, {id:'../'}, {event:''}, {fee_rate:null}]) bad.push(snap([{...contract(),...change}]));
  for (const snapshot of bad) {
    const state = await cycle({snapshot,signals:()=>assert.fail('Invalid row forwarded')});
    assert.equal(state.positions.length,0);
  }
  let clock = now;
  const stale = await cycle({clock:()=>clock,signals:()=>{clock += 121_000; return [proposed(contract())];}});
  assert.equal(stale.positions.length,0);
});

test('paper trader enforces orderbook size, exact price, integer shares and cumulative budget', async () => {
  for (const change of [{qty:1.2}, {qty:11}, {price:0.47}, {ticker:contract('GDP').id},
    {ev:-1}, {probability:0.45}, {cost:4.99}, {id:'other'}, {fees:0}]) {
    const state = await cycle({signals:()=>[{...proposed(contract()),...change}]});
    assert.equal(state.positions.length,0);
  }
  const capped = await cycle({settings:{...settings,cap:5}});
  assert.equal(capped.positions.length,0);
  const limited = await cycle({settings:{...settings,maxExposure:0.02},snapshot:snap([contract(),contract('GDP')])});
  assert.equal(limited.positions.length,1);
  assert.equal(limited.cash,494.82);
});

test('only the first eligible event observation counts, even without a fill', async () => {
  const opening = {...contract(), open_time:time(-60_000)};
  const before = await cycle({snapshot:snap([opening])});
  assert.deepEqual(before.observed,[]);
  assert.equal(before.positions.length,0);
  const ready = {...opening,as_of:time()};
  const invalid = await cycle({ledger:before,snapshot:snap([{...ready,no_size:0}])});
  assert.deepEqual(invalid.observed,[]);
  const passed = await cycle({ledger:invalid,snapshot:snap([ready]),signals:()=>[]});
  assert.deepEqual(passed.observed,[opening.event]);
  const sibling = {...ready,id:'ANOTHER-TICKER',yes:.1,no:.91};
  const second = await cycle({ledger:passed,snapshot:snap([ready,sibling]),
    signals:()=>assert.fail('Previously observed event sent to the model')});
  assert.deepEqual(second.observed,passed.observed);
  assert.equal(second.positions.length,0);
});

test('historical wins settle only after final time and release capital once', async () => {
  const ledger = await cycle();
  const history = [{ticker:contract().id, id:contract().event, outcome:1, settled:time(10_000)}];
  const waiting = await cycle({ledger,history});
  assert.equal(waiting.positions[0].status,'open');
  const paid = await cycle({ledger, history, clock:()=>now+30_000, snapshot:null,
    lookup:()=>assert.fail('Already known')});
  assert.equal(paid.positions[0].status,'won');
  assert.equal(paid.bankroll,504.82);
  assert.equal(paid.realized,4.82);
  assert.equal(paid.exposure,0);
  assert.equal(paid.cash,504.82);
  assert.equal((await cycle({ledger:paid,history,clock:()=>now+90_000})).cash,504.82);
  assert.equal(ledger.positions[0].status,'open');
});

test('NO settlement respects the exact ticker, handles scalar payouts and keeps unknowns open',async()=>{
  const ledger = await cycle({signals:()=>[proposed(contract(),'NO')]});
  let warning = "";
  const failed = await cycle({ledger,lookup:()=>{throw new Error('Unavailable');},warn:m=>{warning+=m;}});
  assert.match(warning,/Unavailable/);
  assert.equal(failed.cash,494.52);
  for (const [value,status,net] of [[1,'lost',-5.48],[0,'won',4.52],[0.45,'scalar',0.02]]) {
    const state = await cycle({ledger,lookup:async ticker=>{
      assert.equal(ticker,contract().id);
      return {value, settled:time(), scalar:value===0.45};
    }});
    assert.equal(state.positions[0].status,status);
    assert.equal(state.realized,net);
    assert.equal(state.cash,500+net);
  }
});

test('REST settlement falls back to historical endpoint and requires matching finalized results', async () => {
  const ticker = contract().id;
  const json = (extra={}) => Response.json({market:{ticker,status:'finalized',result:'no',
    settlement_ts:time(),settlement_value_dollars:'0.0000', ...extra}});
  const urls = [];
  const result = await marketResult(ticker, async url=>{
    urls.push(url);
    return urls.length===1 ? new Response(null,{status:404}) : json();
  });
  assert.match(urls[1],/\/historical\/markets\/MARKET_26-/);
  assert.equal(result.value,0);
  for(const status of ['active','determined','disputed'])
    assert.equal(await marketResult(ticker,async()=>json({status})),null);
  for(const extra of [{ticker:'other'}, {result:'yes'}, {settlement_ts:''},
    {result:'scalar',settlement_value_dollars:null}, {settlement_value_dollars:'-1'}])
    await assert.rejects(marketResult(ticker,async()=>json(extra)));
  const fair = await marketResult(ticker,async()=>json({result:'scalar',settlement_value_dollars:'0.435'}));
  assert.equal(fair.value,0.435);
  assert.equal(fair.scalar,true);
});

test('atomic journal prevents concurrent writes and preserves the prior commit on failure',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'paper-journal-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const written = await transact(dir,async previous=>{
    assert.equal(previous,null);
    await assert.rejects(transact(dir,cycle),{code:'EEXIST'});
    return cycle();
  });
  await assert.rejects(transact(dir,()=>{throw new Error('cancel');}),/cancel/);
  const file=join(dir,'ledger.json');
  assert.deepEqual(JSON.parse(readFileSync(file,'utf8')),written);
  writeFileSync(file,'{bad');
  await assert.rejects(transact(dir,cycle),SyntaxError);
  assert.equal(readFileSync(file,'utf8'),'{bad');
});

test('a live-shaped quote and historical replay give the same fees, shares and final cash',async()=>{
  const seed = {id:'SEED', title:'Seed', ticker:'SEED-A', category:'Economics',series:'CPI',
    yes:0.5,no:0.51, open_time:time(-24_000_000), at:time(-20_000_000), settled:time(-10_000_000), outcome:0};
  const quote = {...contract(), as_of:time(), yes:0.1, no:0.91, yes_size:500, no_size:500};
  const market = {id:quote.event, title:quote.title, ticker:quote.id, category:quote.category,
    series:quote.series, yes:quote.yes, no:quote.no, at:quote.as_of, open_time:quote.open_time,
    settled:quote.close, outcome:1};
  const history = [seed, market];
  const expected = backtest(history,settings);
  const ledger = await cycle({history:[seed], snapshot:snap([quote]), signals});
  assert.equal(ledger.positions.length,1);
  for(const key of ['side','cost','fees','qty','price','probability'])
    assert.equal(ledger.positions[0][key],expected.trades[0][key]);
  const closing = await cycle({ledger,history,signals,clock:()=>Date.parse(quote.close)+1,
    snapshot:()=>null});
  assert.equal(closing.cash,expected.summary.equity);
  assert.equal(closing.exposure,0);
});
