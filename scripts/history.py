"""Rebuild the fixed multi-category prediction market sample from public Kalshi REST endpoints.

Run from any working directory with Python 3.10+. No credentials, dependencies,
or trading permissions are needed. The cutoff is fixed for reproducibility.
"""
import argparse
import os
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import gzip
import json
from pathlib import Path
import random
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API = 'https://api.elections.kalshi.com/trade-api/v2/'
SINCE = '2026-11-24T00:00:00Z'
CUTOFF = '2026-12-29T12:00:00Z'
OUTPUT = Path(__file__).resolve().parents[1] / 'data' / 'history.json'
HOUR = 3600
lock = threading.Lock()
next_allowed = 0.0


def parse(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00'))


def iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace('+00:00', 'Z')


def request(path, **params):
    """Throttle public requests globally. Respect rate limits and fail on exhaustion."""
    global next_allowed
    url = API + path + '?' + urlencode(params, safe=',')
    for n in range(7):
        with lock:
            time.sleep(max(0.0, next_allowed - time.monotonic()))
            next_allowed = time.monotonic() + 0.5
        try:
            req = Request(url, headers={'Accept-Encoding': 'gzip'})
            with urlopen(req, timeout=45) as response:
                raw = response.read()
                if response.headers.get('Content-Encoding') == 'gzip':
                    raw = gzip.decompress(raw)
                return json.loads(raw)
        except (HTTPError, URLError, TimeoutError) as e:
            if n == 6 or isinstance(e, HTTPError) and e.code not in {408, 429, 500, 502, 503, 504}:
                raise
            delay = 2 ** n + random.random()
            if isinstance(e, HTTPError) and e.code == 429:
                delay = max(delay, float(e.headers.get('Retry-After', '5')))
                with lock:
                    next_allowed = max(next_allowed, time.monotonic() + delay)
            time.sleep(delay)


def universe(prior=False):
    """Frozen event identifiers and classifications, with no quotes or results."""
    manifest = Path(__file__).with_name('history_prior.tsv' if prior else 'history_universe.tsv')
    ids = {}
    for line in manifest.read_text(encoding='utf-8').splitlines():
        event, series, category, exclusive, suffixes = line.split('\t')
        for suffix in suffixes.split(','):
            ticker = event + '-' + suffix
            if ticker in ids or exclusive not in ('0', '1'):
                raise ValueError('Invalid history manifest for ' + ticker)
            ids[ticker] = dict(id=event, ticker=ticker, series=series, category=category,
                               exclusive=exclusive == '1')
    return ids


def batches(ids, size=80):
    items = sorted(ids)
    return [items[idx:idx + size] for idx in range(0, len(items), size)]


def collect(loader, jobs):
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, result in enumerate(pool.map(loader, jobs), 1):
            if i % 25 == 0 or i == len(jobs):
                print(f'{i}/{len(jobs)} requests complete', flush=True)
            yield result


def contracts(ids):
    def page(tickers, prefix=''):
        response = request(prefix + 'markets', tickers=','.join(tickers))
        return {m['ticker']: m for m in response['markets'] if m['ticker'] in tickers}

    print('Reading settlement records', flush=True)
    markets = {}
    for data in collect(page, batches(ids)):
        markets.update(data)
    active = set(markets)
    archived = set(ids) - active
    for data in collect(lambda x: page(x, 'historical/'), batches(archived)):
        markets.update(data)
    if len(markets) != len(ids):
        raise RuntimeError(f'Missing {len(ids)-len(markets)} settlement records')
    return markets, active


def window(m):
    start = int(parse(m['open_time']).timestamp()) // HOUR * HOUR
    return start, start + 49 * HOUR


def current_jobs(markets, active):
    # Bound each query to 64 symbols spanning at most 69 hourly intervals.
    pending = sorted((window(markets[t])[0], t) for t in active)
    while pending:
        start = pending[0][0]
        batch = [p for p in pending[:64] if p[0] - start <= 20 * HOUR]
        pending = pending[len(batch):]
        yield start, batch[-1][0] + 49 * HOUR, [t for _, t in batch]


def compact(candles):
    def price(side):
        return side.get('close_dollars', side.get('close'))

    return [(r['end_period_ts'], price(r['yes_bid']), price(r['yes_ask'])) for r in candles]


def quotes(markets, active):
    def recent(job):
        start, end, tickers = job
        page = request('markets/candlesticks', start_ts=start, end_ts=end,
                       period_interval=60, market_tickers=','.join(tickers))
        return {m['market_ticker']: compact(m['candlesticks']) for m in page['markets']
                if m['market_ticker'] in tickers and m['candlesticks']}

    def archived(ticker):
        start, end = window(markets[ticker])
        try:
            page = request('historical/markets/' + ticker + '/candlesticks',
                           start_ts=start, end_ts=end, period_interval=60)
        except HTTPError as e:
            if e.code != 404 or ticker not in active:
                raise
            series = markets[ticker]['event_ticker'].split('-')[0]
            page = request('series/' + series + '/markets/' + ticker + '/candlesticks',
                           start_ts=start, end_ts=end, period_interval=60)
        return ticker, compact(page['candlesticks'])

    books = {}
    print('Reading public bid and ask history', flush=True)
    for group in collect(recent, list(current_jobs(markets, active))):
        books.update(group)
    missing = sorted(set(markets) - set(books))
    if missing:
        print(f'{len(missing)} archived or missing markets require individual requests. '
              'Large archived samples can take over an hour.', flush=True)
    for ticker, rows in collect(archived, missing):
        books[ticker] = rows
    return books


def observation(m, candles):
    """First eligible two-sided hourly close after listing, no forward fill."""
    opened = parse(m['open_time']).timestamp()
    closed = parse(m['close_time']).timestamp()
    settled = parse(m['settlement_ts']).timestamp()
    for end, bid, ask in sorted(candles, key=lambda x: x[0]):
        if not (opened < end <= opened + 48 * HOUR and end < min(closed, settled)):
            continue
        if end % HOUR or bid is None or ask is None:
            continue
        if 0 < Decimal(bid) < Decimal(ask) < 1:
            return dict(at=iso(end), yes=float(ask), no=float(1 - Decimal(bid)))
    return None


def build(ids, markets, books, since=SINCE, cutoff=CUTOFF):
    rows = []
    for ticker, identity in ids.items():
        m = markets[ticker]
        if not (m['ticker'] == ticker and m['event_ticker'] == identity['id']
                and m['market_type'] == 'binary' and Decimal(m['notional_value_dollars']) == 1
                and m['status'] == 'finalized' and m['result'] in ('yes', 'no')
                and parse(since) <= parse(m['open_time']) < parse(m['settlement_ts']) <= parse(cutoff)
                and parse(m['expected_expiration_time']) <= parse(cutoff)):
            raise ValueError('Source no longer matches the original universe for ' + ticker)
        q = observation(m, books[ticker])
        if q:
            rows.append(dict(**identity, **q, title=m['title'].replace('**', ''),
                             label=m.get('yes_sub_title') or 'Yes', period=60,
                             open_time=m['open_time'], close=m['close_time'],
                             settled=m['settlement_ts'], outcome=int(m['result'] == 'yes'),
                             fee_rate=0.07))
    rows.sort(key=lambda r: (r['at'], r['ticker']))
    print(f'{len(ids)} contracts, {len(rows)} quoted, {len(ids)-len(rows)} without eligible quotes.')
    print(dict(Counter(r['category'] for r in rows)))
    return rows


def save(rows, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, mode='w', encoding='utf-8', delete=False) as f:
        tmp = Path(f.name)
        json.dump(rows, f, separators=(',', ':'))
        f.write('\n')
    try:
        os.replace(tmp, output)
    finally:
        tmp.unlink(missing_ok=True)
    print('Saved', output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, help='destination JSON file')
    parser.add_argument('--prior', action='store_true', help='rebuild the separate earlier period')
    args = parser.parse_args()
    output = args.out or (OUTPUT.with_name('prior.json') if args.prior else OUTPUT)
    if args.prior and output.resolve() == OUTPUT.resolve():
        parser.error('Use a separate file for the earlier dataset.')
    since, cutoff = ('2026-11-14T00:00:00Z', SINCE) if args.prior else (SINCE, CUTOFF)
    ids = universe(args.prior)
    markets, active = contracts(ids)
    rows = build(ids, markets, quotes(markets, active), since, cutoff)
    if not rows:
        raise SystemExit('No usable data. Destination unchanged.')
    save(rows, output)


if __name__ == '__main__':
    main()
