"""Rebuild the frozen Oct 1–Nov 13 UTC sample from public Kalshi archives."""
import argparse
from pathlib import Path

if __package__:
    from . import history
else:
    import history


SINCE = '2026-10-01T00:00:00Z'
CUTOFF = '2026-11-14T00:00:00Z'
MANIFEST = Path(__file__).with_suffix('.tsv')
OUTPUT = history.OUTPUT.with_name('extension.json')


def universe():
    """One contract per event, identified before collecting bid/ask history."""
    ids = {}
    events = set()
    for row in MANIFEST.read_text(encoding='utf-8').splitlines():
        event, series, category, exclusive, suffix = row.split('\t')
        if (not event.startswith(series + '-') or event in events or
                not suffix or ',' in suffix or exclusive not in ('0', '1')):
            raise ValueError('Invalid extension manifest row for ' + event)
        ticker = event + '-' + suffix
        events.add(event)
        ids[ticker] = dict(ticker=ticker, id=event, series=series,
                           category=category, exclusive=exclusive == '1')
    if len(ids) != 320:
        raise ValueError('Expected 320 original candidates')
    return ids


def cents_only(rows):
    return [r for r in rows if all(abs(100 * r[k] - round(100 * r[k])) < 1e-8
                                   for k in ('yes', 'no'))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=OUTPUT)
    args = parser.parse_args()
    ids = universe()
    if args.out.resolve() in {history.OUTPUT.resolve(), history.OUTPUT.with_name('prior.json').resolve()}:
        parser.error('Use a separate output for this sample.')
    markets, active = history.contracts(ids)
    rows = history.build(ids, markets, history.quotes(markets, active), SINCE, CUTOFF)
    kept = cents_only(rows)
    if not kept:
        raise SystemExit('No eligible whole-cent quotes. Destination unchanged.')
    print(f'Excluded {len(rows)-len(kept)} subcent observations. Retained {len(kept)} events.')
    history.save(kept, args.out)


if __name__ == '__main__':
    main()
