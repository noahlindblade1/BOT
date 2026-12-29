/**
 * Local paper trader for binary markets. All exchange requests are public GETs.
 * The private journal is the source of truth. Recompute balances from fills
 * inside a single-writer lock, then atomically replace the JSON at commit.
 */
import { spawn } from 'node:child_process';
import { closeSync, mkdirSync, openSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { order, signals as engineSignals, validate } from './engine.mjs';

const root = dirname(fileURLToPath(import.meta.url));
const base = 'https://external-api-read.kalshi.com/trade-api/v2';
const read = path => JSON.parse(readFileSync(path, 'utf8'));
const cents = n => Math.round(n * 100) / 100;
const hour = 3_600_000;
const fresh = (ts, now) => {
  const age = now - Date.parse(ts);
  return age >= 0 && age <= 120_000;
};
const isTicker = x => typeof x === 'string' && /^[A-Z0-9_.-]{1,256}$/.test(x) && /[A-Z0-9]/.test(x);

export async function marketResult(ticker, get = fetch, signal) {
  if (!isTicker(ticker)) throw new Error('Invalid market ticker');
  for (const path of ['markets', 'historical/markets']) {
    const limit = AbortSignal.timeout(10000);
    const r = await get(`${base}/${path}/${ticker}`, {signal:signal ? AbortSignal.any([signal,limit]) : limit});
    if (r.status === 404 && path === 'markets') continue;
    if (!r.ok) throw new Error(`Kalshi HTTP ${r.status}`);
    const {market: m} = await r.json();
    if (m?.ticker !== ticker) throw new Error('Settlement ticker mismatch');
    if (m.status !== 'finalized') return null; // determined results are disputable
    if (!['yes', 'no', 'scalar'].includes(m.result) || !Number.isFinite(Date.parse(m.settlement_ts)))
      throw new Error('Incomplete settlement');
    const raw = m.settlement_value_dollars;
    let value;
    if (typeof raw === 'number' || (typeof raw === 'string' && raw.trim())) value = Number(raw);
    else if (raw == null && m.result !== 'scalar') value = Number(m.result === 'yes');
    if (!(value >= 0 && value <= 1) || (m.result !== 'scalar' && value !== Number(m.result === 'yes')))
      throw new Error('Invalid settlement value');
    return {value, settled:m.settlement_ts, scalar:m.result === 'scalar'};
  }
}

function totals(positions, initial) {
  let realized = 0, exposure = 0;
  const seen = new Set();
  for (const p of positions) {
    if (!isTicker(p.ticker) || !isTicker(p.id) ||
        seen.has(p.id) || !['YES','NO'].includes(p.side) || !Number.isSafeInteger(p.qty) ||
        !(p.qty > 0 && Number.isFinite(p.cost) && p.cost > 0 && p.cost < p.qty) ||
        !Number.isFinite(Date.parse(p.opened))) throw new Error('Invalid paper position');
    seen.add(p.id);
    if (p.status === 'open') exposure += p.cost;
    else {
      if (!['won','lost','scalar'].includes(p.status) || !Number.isFinite(p.payout) ||
          p.payout < 0 || p.payout > p.qty || p.pnl !== cents(p.payout - p.cost))
        throw new Error('Invalid paper settlement');
      realized += p.pnl;
    }
  }
  if (cents(initial + realized - exposure) < 0) throw new Error('Negative paper cash');
  return {bankroll:cents(initial + realized), realized:cents(realized),
    exposure:cents(exposure), cash:cents(initial + realized - exposure)};
}

async function settle(positions, history, lookup, clock, warn) {
  const final = new Map();
  for (const h of history) {
    if (![0,1].includes(h.outcome) || !(Date.parse(h.settled) <= clock())) continue;
    final.set(h.ticker, {settled:h.settled, value:h.outcome});
  }
  for (const p of positions) {
    if (p.status !== 'open') continue;
    try {
      const result = final.get(p.ticker) ?? await lookup(p.ticker);
      if (!result) continue;
      const ts = Date.parse(result.settled);
      if (!(Date.parse(p.opened) <= ts && ts <= clock())) throw new Error('Invalid settlement time');
      const unit = p.side === 'YES' ? result.value : 1 - result.value;
      // Retain a conservative cent floor for exceptional fractional payouts.
      p.payout = Math.floor(p.qty * unit * 100 + 1e-8) / 100;
      p.pnl = cents(p.payout - p.cost);
      p.status = result.scalar ? 'scalar' : unit === 1 ? 'won' : 'lost';
      p.settled = result.settled;
    } catch (err) {
      warn(`${p.ticker} remains open. ${err.message}`);
    }
  }
}

function validQuote(r, now) {
  const open = Date.parse(r.open_time), quote = Date.parse(r.as_of);
  // The first possible hourly close must have passed before consuming this
  // event's one observation. Do not cherry-pick a later favorable quote.
  const firstClose = (Math.floor(open / hour) + 1) * hour;
  return r.venue === 'Kalshi' && r.kind === 'binary' && r.category &&
    isTicker(r.id) && isTicker(r.event) && Number.isFinite(r.fee_rate) && r.fee_rate > 0 && r.fee_rate <= 1 &&
    [r.yes,r.no].every(p=>Number.isFinite(p) && p>0 && p<1) && r.yes+r.no >= 1 - 1e-8 &&
    [r.yes_size,r.no_size].every(q=>Number.isFinite(q) && q>=1) &&
    fresh(r.as_of,now) && quote >= firstClose && quote - open <= 48 * hour && Date.parse(r.close) > now;
}

function eligible(snapshot, seen, now) {
  const venue = snapshot?.venues?.find(v => v.venue === 'Kalshi');
  if (!fresh(snapshot?.as_of, now) || !['ok','partial'].includes(venue?.status) ||
      (venue.as_of != null && !fresh(venue.as_of, now))) return [];
  return snapshot.rows.filter(r => !seen.has(r.event) && validQuote(r,now));
}

/** A single iteration with injectable dependencies for reproducible tests. */
export async function step({ledger = null, settings, history, snapshot, signals = engineSignals,
    lookup = marketResult, clock = Date.now, warn = console.warn}) {
  if (ledger !== null && (ledger.version !== 1 || !Array.isArray(ledger.positions) ||
      !Array.isArray(ledger.observed ?? []) || !(ledger.observed ?? []).every(isTicker) ||
      ledger.settings.bankroll !== settings.bankroll))
    throw new Error('Invalid journal or changed initial bankroll. Archive the journal to start over.');
  const positions = structuredClone(ledger?.positions ?? []);
  totals(positions, settings.bankroll);
  await settle(positions, history, lookup, clock, warn);
  // Settlement lookups can be slow. Obtain this cycle's quotes only after them.
  if (typeof snapshot === 'function') snapshot = await snapshot();
  const {bankroll, exposure} = totals(positions, settings.bankroll);
  const seen = new Set([...positions, ...history].map(p => p.id));
  const observed = new Set(ledger?.observed ?? []);
  for (const event of observed) seen.add(event);
  const rows = eligible(snapshot, seen, clock());
  if (!rows.length) warn('No eligible Kalshi binary markets with quotes from the last 120 seconds.');
  const proposals = rows.length ? signals(history, {...snapshot, rows}, settings, bankroll, exposure) : [];
  for (const r of rows) observed.add(r.event);
  let committed = exposure;
  for (const s of proposals) {
    const now = clock();
    const r = eligible({...snapshot, rows}, seen, now).find(r => r.id === s.ticker && r.event === s.id);
    if (!r || !['YES','NO'].includes(s.side)) continue;
    const side = s.side.toLowerCase();
    if (!Number.isSafeInteger(s.qty) || s.qty < 1 || !(s.qty <= r[side + '_size']) ||
        s.price !== r[side] || !(s.price > 0 && s.price + settings.slip < 1)) continue;
    const debit = order(s.qty, s.price, settings.slip, r.fee_rate);
    if (s.fees !== debit.fees || s.cost !== debit.cost ||
        s.probability - s.cost / s.qty + 1e-9 < settings.minEdge ||
        !(s.probability > 0 && s.probability <= 1 && s.qty * s.probability > s.cost) ||
        !(s.ev > 0) || s.cost > settings.cap ||
        committed + s.cost > bankroll * settings.maxExposure + 1e-8) continue;
    positions.push({...s, opened:new Date(now).toISOString(), quoted:r.as_of,
      category:r.category, series:r.series, venue:r.venue, closes:r.close, fee_rate:r.fee_rate,
      model:s.model ?? settings.model, slip:settings.slip, kelly:settings.kelly,
      status:'open', payout:null, pnl:null, settled:null});
    seen.add(s.id);
    committed = cents(committed + s.cost);
  }
  return {version:1, as_of:new Date(clock()).toISOString(), settings, positions, observed:[...observed],
    ...totals(positions, settings.bankroll)};
}

/** A failed cycle leaves the previous journal intact. */
export async function transact(dir, update) {
  mkdirSync(dir, {recursive:true, mode:0o700});
  const file = join(dir,'ledger.json'), tmp = file + '.tmp', lock = join(dir,'ledger.lock');
  const fd = openSync(lock, 'wx', 0o600);
  try {
    writeFileSync(fd, String(process.pid));
    let ledger = null;
    try { ledger = read(file); if (!ledger) throw new Error('Invalid journal'); }
    catch (e) { if (e.code !== 'ENOENT') throw e; }
    const next = await update(ledger);
    writeFileSync(tmp, JSON.stringify(next, null, 2) + '\n', {mode:0o600, flag:'wx', flush:true});
    renameSync(tmp, file);
    return next;
  } finally {
    closeSync(fd);
    rmSync(tmp, {force:true});
    rmSync(lock);
  }
}

async function getSnapshot(useSaved, signal) {
  if (!useSaved) {
    const executable = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
    await new Promise((ok,fail)=>{
      const child = spawn(executable, ['scanner.py','--out','data/scan.json'],
        {cwd:root, stdio:'inherit', timeout:180_000, signal});
      child.once('error',fail);
      child.once('close',code=>code===0 ? ok() : fail(new Error('Scanner failed.')));
    });
  }
  return read(join(root,'data/scan.json'));
}

export async function runBot(args, stop) {
  const {values} = parseArgs({args, options:{loop:{type:'boolean'}, snapshot:{type:'boolean'},
    settings:{type:'string'}, help:{type:'boolean'}}});
  if (values.help) {
    console.log('node bot.mjs [--loop | --snapshot] [--settings <file.json>]\n' +
      'Paper orders only. The default is one fresh scan. --loop waits 180 s between cycles.\n' +
      '--snapshot reads data/scan.json. Both modes check open positions for settlement.');
    return;
  }
  if (values.loop && values.snapshot) throw new Error('Choose either --loop or --snapshot.');
  const overrides = values.settings ? read(values.settings) : {};
  validate(overrides);
  if (!stop) {
    stop = new AbortController();
    for (const sig of ['SIGINT','SIGTERM']) process.once(sig, () => stop.abort());
  }
  do {
    try {
      let failed = false;
      const state = await transact(join(root,'private'), async ledger => {
        const settings = validate({...ledger?.settings, ...overrides});
        const history = read(join(root, 'data/history.json'));
        const snapshot = async () => {
          if (stop.signal.aborted) return null;
          try {
            const data = await getSnapshot(values.snapshot, stop.signal);
            failed = !data.venues.some(v => v.venue === 'Kalshi' && ['ok','partial'].includes(v.status));
            return data;
          } catch (e) {
            failed = true;
            if (!stop.signal.aborted) console.warn('Scan unavailable.', e.message);
            return null;
          }
        };
        const lookup = ticker => stop.signal.aborted ? null : marketResult(ticker,fetch,stop.signal);
        return step({ledger, settings, history, snapshot, lookup});
      });
      const {as_of, bankroll, cash, exposure, realized, positions} = state;
      console.log({as_of, paper:true, bankroll, cash, exposure, realized,
        open:positions.filter(p => p.status === 'open').length, total:positions.length,
        observed:state.observed.length});
      if (failed && !values.loop) process.exitCode = 1;
    } catch (e) {
      if (!values.loop || e.code === 'EEXIST' || e.code === 'ENOENT' || e instanceof SyntaxError) throw e;
      console.error('Paper cycle failed.', e.message);
    }
    if (values.loop && !stop.signal.aborted)
      await sleep(180_000, null, {signal:stop.signal}).catch(e => { if (!stop.signal.aborted) throw e; });
  } while (values.loop && !stop.signal.aborted);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runBot().catch(e => { console.error(e.message); process.exitCode = 1; });
}
