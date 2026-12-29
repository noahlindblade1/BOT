"""Frozen KXETH15M instrument window. Load official metadata and one-minute trades and BBO."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, date, timezone, timedelta
from decimal import Decimal
from pathlib import Path
import json

if __package__:
    from . import history
else:
    import history

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'data/cache-maker'
START = date(2026,12,1)
DAYS = [START + timedelta(days=n) for n in range(27)]


def ts(day):
    return int(datetime.combine(day, datetime.min.time(), timezone.utc).timestamp())


def markets(day):
    p = CACHE / f'{day}.json'
    if not p.exists():
        page = history.request('markets', status='settled', series_ticker='KXETH15M',
                               min_close_ts=ts(day)+1, max_close_ts=ts(day)+86400, limit=150)
        if not page['markets'] or page.get('cursor'):
            raise ValueError(f'Incomplete instrument list {day}')
        history.save(page['markets'],p)
    data = json.loads(p.read_bytes())
    return sorted([m for m in data if m['status']=='finalized' and m['result'] in ('yes','no')
        and ts(day)<=history.parse(m['open_time']).timestamp()<ts(day)+86400
        and (history.parse(m['close_time'])-history.parse(m['open_time'])).total_seconds()==900
        and m['strike_type']=='greater_or_equal' and m['ticker'].startswith('KXETH15M-')
        and m.get('market_type')=='binary' and Decimal(m['notional_value_dollars'])==1],
        key=lambda m:m['open_time'])


def candles(job):
    day, i, ms = job
    p = CACHE / f'{day}-{i}.json'
    if not p.exists():
        page = history.request('markets/candlesticks',
                start_ts=int(history.parse(ms[0]['open_time']).timestamp()),
                end_ts=int(history.parse(ms[-1]['close_time']).timestamp()),
                market_tickers=','.join(m['ticker'] for m in ms), period_interval=1)
        rows = {m['market_ticker'] : m['candlesticks'] for m in page['markets']}
        if set(rows) != {m['ticker'] for m in ms}:
            raise ValueError(f'Incomplete candle page for {day}, batch {i}')
        history.save(rows,p)
    return json.loads(p.read_bytes())


def collect():
    CACHE.mkdir(exist_ok=True,parents=True)
    with ThreadPoolExecutor(5) as pool:
        listings = list(pool.map(markets,DAYS))
        batches = [(d,i,ms[i:i+16]) for d,ms in zip(DAYS,listings) for i in range(0,len(ms),16)]
        for i,_ in enumerate(pool.map(candles,batches)):
            if i % 20 == 0:
                print('Candle pages', i+1, 'of',len(batches),flush=True)


if __name__ == '__main__':
    collect()
