"""Independent replay and paired block bootstrap. See audit.md for interpretation."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
import argparse
import json
import math
from pathlib import Path
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SEED = 20261229
DAY_BLOCK = 3


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def instant(value):
    t = datetime.fromisoformat(value.replace('Z', '+00:00'))
    check(t.utcoffset() == timedelta(0), 'UTC timestamp required')
    return t


def inspect_cohort(records, lower, upper):
    """Check the observed cohort. This cannot detect unobserved, rejected markets."""
    tickers = set()
    grouped = defaultdict(list)
    for r in records:
        check(r['ticker'] not in tickers, 'Duplicate ticker')
        check(r['ticker'].startswith(r['id'] + '-'), 'Mismatched event ID')
        tickers.add(r['ticker'])
        check(r['outcome'] in (0, 1), 'Nonbinary outcome')
        check(isinstance(r['exclusive'], bool), 'Missing exclusivity flag')
        check(0 < r['yes'] < 1 and 0 < r['no'] < 1 and r['yes'] + r['no'] > 1,
              'Invalid bid/ask')
        check(r['fee_rate'] == .07, 'Unexpected fee rate')
        for key in ['yes', 'no']:
            check(abs(100 * r[key] - round(100 * r[key])) < 1e-8, 'Subcent quote outside audit scope')
        opened, at, closed, settled = (instant(r[k]) for k in ['open_time', 'at', 'close', 'settled'])
        check(lower <= opened < at < closed <= settled <= upper, 'Timestamp order or cohort breach')
        check(r['period'] == 60 and at.minute == at.second == at.microsecond == 0,
              'Expected an hourly close')
        check(at - opened <= timedelta(hours=48), 'Decision more than 48 hours after listing')
        grouped[r['id']].append(r)
    events = []
    flags = no_winner = first_no_winner = multiple_winners = 0
    for group in grouped.values():
        check(len({(r['series'], r['category'], r['exclusive']) for r in group}) == 1,
              'Conflicting event metadata')
        at = min(r['at'] for r in group)
        rows = sorted((r for r in group if r['at'] == at), key=lambda r: r['ticker'])
        if group[0]['exclusive']:
            flags += 1
            winners = sum(r['outcome'] for r in group)
            multiple_winners += winners > 1
            no_winner += winners == 0
            first_no_winner += not any(r['outcome'] for r in rows)
        events.append(rows)
    check(not multiple_winners, 'Multiple winners in an exclusive event')
    events.sort(key=lambda group: (group[0]['at'], group[0]['ticker']))
    return events, dict(contracts=len(records), events=len(events), simultaneous=sum(map(len, events)),
                        exclusiveEvents=flags, exclusiveMultipleWinners=multiple_winners,
                        exclusiveWithoutWinner=no_winner, exclusiveWithoutWinnerAtEntry=first_no_winner,
                        categories=len({r['category'] for r in records}),
                        series=len({r['series'] for r in records}))


def inspect_all(prior, main):
    pivot = instant('2026-11-24T00:00:00Z')
    early, a = inspect_cohort(prior, instant('2026-11-14T00:00:00Z'), pivot)
    recent, b = inspect_cohort(main, pivot, instant('2026-12-29T12:00:00Z'))
    check(not ({r['id'] for r in prior} & {r['id'] for r in main}), 'Event overlap')
    check(max(instant(r['settled']) for r in prior) < min(instant(r['at']) for r in main),
          'Settlement overlap')
    return early, recent, dict(prior=a, main=b, overlappingEvents=0, timestampViolations=0,
                                 duplicateTickers=0, crossedBooks=0)


def forecast(r, model):
    # Closed-form power transform of the quoted midpoint. Neither side uses outcomes.
    p = (1 + r['yes'] - r['no']) / 2
    if model == 'shrink':
        return .5 + .8 * (p - .5)
    power = {'favorite': 1.35, 'reversion': .65, 'market': 1}.get(model)
    check(power is not None, 'Only the original fixed tilt models are implemented')
    return p**power / (p**power + (1 - p)**power)


def independent_fill(r, rule, equity, open_cost):
    """Exhaustively search integral quantities under standalone cent-based limits."""
    midpoint = forecast(r, 'market')
    if (r['yes'] + r['no'] > 1 + rule.get('maxSpread', .08) + 1e-8
            or min(midpoint, 1-midpoint) + 1e-9 < rule.get('minTail', 0)):
        return None
    yes_prob = forecast(r, rule['model'])
    budget = min(round(rule['cap'] * 100), equity - open_cost,
                 equity * rule['maxExposure'] - open_cost)
    for side, prob in [('YES', yes_prob), ('NO', 1 - yes_prob)]:
        fill = round((r[side.lower()] + rule['slip']) * 100)
        if not 0 < fill < 100 or prob <= fill / 100:
            continue
        for qty in range(int((budget + 1e-7) // fill), 0, -1):
            # 7% x quantity x p(1-p) in dollars, ceiling in integer cents.
            fee = (7 * qty * fill * (100 - fill) + 9999) // 10000
            cost = qty * fill + fee
            unit = cost / (100 * qty)
            if unit >= prob or prob - unit < rule['minEdge'] - 1e-9:
                continue
            fraction = (prob - unit) / (1 - unit)
            if cost > min(budget, equity * rule['kelly'] * fraction) + 1e-7:
                continue
            return dict(id=r['id'], ticker=r['ticker'], side=side, qty=qty, category=r['category'],
                        at=r['at'], fees=fee / 100, cost=cost / 100, probability=prob,
                        ev=qty * prob - cost / 100, fill=fill / 100)
    return None


def replay(events, rule, until=None, *, tie_report=None, diagnostics=None):
    tied = alternatives = 0
    reference = {t["id"]: t["ticker"] for t in tie_report["trades"]} if tie_report else {}
    check(rule['slip'] * 100 == round(rule['slip'] * 100), 'Use whole-cent stress settings')
    equity = peak = round(rule['bankroll'] * 100)
    exposure = maximum = 0
    pending, done = [], []
    brier = market_brier = drawdown = n = 0

    def settle(before):
        nonlocal equity, exposure, peak, drawdown
        while pending and (before is None or pending[0][0] < before):
            _, t, r = pending.pop(0)
            payout = t['qty'] if int(t['side'] == 'YES') == r['outcome'] else 0
            cost = round(t['cost'] * 100)
            exposure -= cost
            equity += 100 * payout - cost
            peak = max(peak, equity)
            drawdown = max(drawdown, 1 - equity / peak)
            done.append(dict(**t, pnl=(100 * payout - cost) / 100,
                             payout=payout, settled=r['settled'], equity=equity / 100))

    for event in events:
        settle(instant(event[0]['at']))
        choices = []
        for r in event:
            if until is None or instant(r['settled']) < until:
                brier += (forecast(r, rule['model']) - r['outcome'])**2
                market_brier += (forecast(r, 'market') - r['outcome'])**2
                n += 1
            proposal = independent_fill(r, rule, equity, exposure)
            if proposal:
                choices.append((proposal, r))
        if choices:
            t, r = max(choices, key=lambda item: item[0]['ev'])
            close = [(trade, source) for trade, source in choices if t['ev'] - trade['ev'] < 1e-10]
            if len(close) > 1:
                tied += 1
                # The JS and Python implementations may select different symbols
                # when mathematically identical values differ by one floating ULP.
                # Require independent maximality and identical economic results.
                match = next(((x, y) for x, y in close if x['ticker'] == reference.get(t['id'])), None)
                if match is not None and match[0]['ticker'] != t['ticker']:
                    alt, alt_row = match
                    check(all(alt[k] == t[k] for k in ('fees', 'cost', 'qty', 'fill')),
                          'Tie changed execution cost')
                    check((alt_row['outcome'] == int(alt['side'] == 'YES')) ==
                          (r['outcome'] == int(t['side'] == 'YES')), 'Tie changed payout')
                    t, r = match
                    alternatives += 1
            exposure += round(t['cost'] * 100)
            maximum = max(maximum, exposure)
            settlement = instant(r['settled'])
            # Match the millisecond resolution of JavaScript Date.
            settlement = settlement.replace(microsecond=(settlement.microsecond // 1000) * 1000)
            pending.append((settlement, t, r))
            pending.sort(key=lambda item: item[0])
    settle(until)
    if diagnostics is not None:
        diagnostics['nearTies'] += tied
        diagnostics['equivalentSelections'] += alternatives
    return done, dict(pnl=round(equity / 100 - rule['bankroll'], 2), count=len(done),
                      maxOpen=maximum / 100, maxDrawdown=drawdown, unsettled=len(pending),
                      brier=brier/n if n else 0, marketBrier=market_brier/n if n else 0,
                      wins=sum(t['payout'] > 0 for t in done), markets=n)


def compare(done, summary, report):
    for key, value in summary.items():
        check(math.isclose(report['summary'][key], value, abs_tol=1e-8),
              f'Independent {key} mismatch {value} vs {report["summary"][key]}')
    if 'trades' in report:
        check(len(done) == len(report['trades']), 'Unequal ledger lengths')
        for a, b in zip(done, report['trades']):
            for key, expected in a.items():
                same = (math.isclose(expected, b[key], abs_tol=1e-8)
                        if isinstance(expected, (int, float)) else expected == b[key])
                check(same, f'Independent trade mismatch for {key}')


def ledgers():
    early, main, integrity = inspect_all(read('data/prior.json'), read('data/history.json'))
    favorite, original = read('dist/favorite.json'), read('dist/backtest.json')
    validation = instant(main[int(.4 * len(main))][0]['at'])
    cutoff = instant(main[int(.7 * len(main))][0]['at'])
    check(validation == instant(original['overall']['validation']) and
          cutoff == instant(original['overall']['cut']), 'Split mismatch')
    dev = [e for e in main if validation <= instant(e[0]['at']) < cutoff]
    test = [e for e in main if instant(e[0]['at']) >= cutoff]
    original_rule, fav_rule = original['test']['s'], favorite['s']
    check(original_rule['model'] == 'reversion' and fav_rule['model'] == 'favorite', 'Unexpected strategies')
    check(all(v == fav_rule[k] for k, v in original_rule.items() if k != 'model'),
          'Rules differ beyond model choice')
    check(not any(instant(t['settled']) >= cutoff for t in original['validation']['trades']),
          'Validation used a later settlement')
    ties = Counter()
    valid, summary = replay(dev, original_rule, cutoff, tie_report=original['validation'], diagnostics=ties)
    compare(valid, summary, original['validation'])
    integrity.update(validationSettlements=len(valid), validationPending=summary['unsettled'],
                     cutoff=cutoff.isoformat(), validationLateSettlementsUsed=0)
    full, stats = replay(early + main, fav_rule, tie_report=favorite, diagnostics=ties)
    compare(full, stats, favorite)
    old, old_stats = replay(test, original_rule, tie_report=original["test"], diagnostics=ties)
    compare(old, old_stats, original['test'])
    matched, match_stats = replay(test, fav_rule)
    compare(matched, match_stats, dict(summary=read('docs/report.json')['extra']['originalWindow']))
    integrity.update(reconciledTrades=len(full)+len(old)+len(valid),
                     reconciledLedgers=3, matchedSummaryChecked=True)
    bank = fav_rule['bankroll']
    first = date.fromisoformat(early[0][0]['at'][:10])
    last = max(instant(r['settled']).date() for group in main for r in group)
    books = {
        'favorite': (full, stats, first, last),
        'original': (old, old_stats, cutoff.date(), last),
        'favoriteMatched': (matched, match_stats, cutoff.date(), last),
    }
    # The native sweep archived summary statistics. Compare the complete JS
    # order histories as well as the archived selection and stress outcomes.
    finalists = read('dist/finalists.json')
    sweep = read('docs/sweep.json')
    check(len(sweep['finalists']) == 3 and set(finalists) == {'favorite','reversion','shrink'},
          'Expected exactly three finalist rules')
    for item in sweep['finalists']:
        rule = item['settings']
        model = rule['model']
        check(bank == rule['bankroll'], 'Mismatched starting balances')
        if model == 'favorite':
            check(rule == read('audited-paper.json'), 'Paper settings differ from archived finalist')
        for part, group in [('validation',dev),('test',test),('prior',early),('stress',test)]:
            ref = finalists[model][part]
            params = dict(rule, slip=rule['slip'] + (.01 if part == 'stress' else 0))
            check(params == ref['s'], 'Unexpected replay parameters')
            finished, result = replay(group, params, cutoff if part == 'validation' else None,
                                      tie_report=ref, diagnostics=ties)
            compare(finished, result, ref)
            for key in ('count','wins','pnl','unsettled','maxOpen','maxDrawdown'):
                check(math.isclose(result[key], item[part][key], abs_tol=1e-8),
                      f'{model} {part} differs from search for {key}')
            integrity['reconciledTrades'] += len(finished)
            integrity['reconciledLedgers'] += 1
            if part == 'test':
                books[model+'Finalist'] = (finished, result, cutoff.date(), last)
    integrity.update(ties)
    return integrity, bank, books


def daily(book, bank):
    trades, summary, start, end = book
    n = (end - start).days + 1
    money = np.zeros(n, dtype=np.int64)
    qty = np.zeros(n, dtype=np.int64)
    groups = defaultdict(lambda: [0, 0, 0])
    for t in trades:
        day = (instant(t['settled']).date() - start).days
        check(0 <= day < n, 'Settlement outside interval')
        money[day] += round(100 * t['pnl'])
        qty[day] += t['qty']
        g = groups[t['category']]
        g[0] += 1
        g[1] += round(t['cost'] * 100)
        g[2] += round(t['pnl'] * 100)
    start_money = round(bank * 100) + np.cumsum(money) - money
    # Baseline uses the observed return on opening settled equity. The stress
    # additionally deducts one cent per filled contract. Rebuild stressed equity
    # on the actual path before resampling these daily percentage returns.
    stressed = money - qty
    start_stress = round(bank * 100) + np.cumsum(stressed) - stressed
    check(np.min(start_money + money) > 0 and np.min(start_stress + stressed) > 0,
          'Observed daily loss exceeded capital')
    rets = np.column_stack([money / start_money, stressed / start_stress])
    check(abs((np.prod(1 + rets[:, 0]) - 1) * bank - summary['pnl']) < 1e-6,
          'Daily compounding failed to match ledger')
    top, (n_top, spent, contribution) = max(groups.items(), key=lambda x: x[1][1])
    costs = sum(v[1] for v in groups.values())
    details = dict(**summary, start=start.isoformat(), end=end.isoformat(), days=n,
                   settlementDays=int(np.count_nonzero(qty)), contracts=int(qty.sum()),
                   pnlExtraCent=round(float(stressed.sum()) / 100, 2),
                   bestDay=float(money.max()) / 100, worstDay=float(money.min()) / 100,
                   withoutBestDay=round((int(money.sum()) - int(money.max())) / 100, 2),
                   topCategory=top, topCount=n_top, topShare=round(spent/costs, 6),
                   topPnl=contribution/100,
                   withoutTopCategory=round((int(money.sum()) - contribution) / 100, 2),
                   byCategory=[dict(category=cat,count=row[0],cost=row[1]/100,pnl=row[2]/100,
                                    without=(int(money.sum())-row[2])/100)
                               for cat,row in sorted(groups.items(),key=lambda item:-item[1][2])],
                   categoryHHI=round(sum((v[1]/costs)**2 for v in groups.values()), 6),
                   brierGap=round(summary['brier'] - summary['marketBrier'], 7))
    return details, rets


def blocks(generator, count, days, span):
    # Circular blocks preserve equal sampling probabilities at both endpoints.
    starts = generator.integers(0, days, (count, math.ceil(days/span)), dtype=np.int32)
    idx = (starts[:, :, None] + np.arange(span, dtype=np.int32)) % days
    return idx.reshape(count, -1)[:, :days]


def sample_paths(matrices, size, bank, seed, span=DAY_BLOCK):
    """Give all strategies for one period identical resampled calendar dates."""
    rng = np.random.default_rng(seed)
    n_days = len(matrices[0])
    check(all(arr.shape == (n_days, 2) for arr in matrices), 'Mismatched time horizons')
    out = [np.empty((3, size), dtype=np.float64) for _ in matrices]
    for lo in range(0, size, 8192):
        hi = min(size, lo + 8192)
        idx = blocks(rng, hi - lo, n_days, span)
        for returns, metrics in zip(matrices, out):
            paths = np.cumprod(1 + returns[:, 0][idx], axis=1)
            high = np.maximum(1, np.maximum.accumulate(paths, axis=1))
            metrics[0, lo:hi] = (paths[:, -1] - 1) * bank
            metrics[1, lo:hi] = np.max(1 - paths / high, axis=1)
            metrics[2, lo:hi] = (np.prod(1 + returns[:, 1][idx], axis=1) - 1) * bank
    return out


def rounded(value):
    return round(float(value), 2)


def distribution(samples):
    low, med, high = np.quantile(samples, [.05, .5, .95])
    # Average exactly the worst 5%, including ties at the threshold.
    n = max(1, len(samples) // 20)
    tail = np.partition(samples, n - 1)[:n]
    return dict(lossRate=round(float(np.mean(samples < -1e-8)), 6),
                p05=rounded(low), p50=rounded(med), p95=rounded(high),
                tailMean05=rounded(np.mean(tail)))


def summarize(samples, actual):
    pnl, dd, stress = samples
    return dict(pnl=actual['pnl'], days=actual['days'], **distribution(pnl),
                drawdown95=round(float(np.quantile(dd, .95)), 6),
                drawdown20Rate=round(float(np.mean(dd >= .2)), 6),
                extraCent=distribution(stress))


def audit(size=1_000_000):
    integrity, bank, port = ledgers()
    summary = {}
    matrices = {}
    for name, book in port.items():
        summary[name], matrices[name] = daily(book, bank)
    full, = sample_paths([matrices['favorite']], size, bank, SEED)
    keys = [k for k in matrices if k != 'favorite']
    shared = dict(zip(keys, sample_paths([matrices[k] for k in keys], size, bank, SEED+1)))
    delta = shared['favoriteMatched'][0] - shared['original'][0]
    mc = dict(paths=2 * size, drawsPerWindow=size, seed=SEED, blockDays=DAY_BLOCK,
              favorite=summarize(full, summary['favorite']),
              **{k:summarize(v, summary[k]) for k,v in shared.items()},
              paired=dict(**distribution(delta),
                          favoriteAheadRate=round(float(np.mean(delta > 1e-8)), 6)))
    return dict(integrity=integrity, bankroll=bank, historical=summary, monteCarlo=mc, caveats=[
        'The original rule was chosen on validation. Favorite was examined after the holdout. Its results are exploratory.',
        'The historical sample required finalized markets and two-sided quotes. Earlier comparison dates were selected retrospectively.',
        'Same-window comparisons start each strategy with fresh capital. The 46-day favorite result includes earlier dates.',
        'Paths replay observed UTC daily settlement returns with replacement in three-day circular blocks. All short-window rules share identical dates.',
        'The simulation compounds daily returns and does not rerun trade sizing, order execution or model selection. An extra cent is a charge on each filled contract.',
        'Resampling quantifies sensitivity to the observed days. It cannot establish future odds or create independent historical observations.',
        'Drawdowns use daily settled balances. Intraday losses and open position marks can be worse.',
        'No multiple winners were seen in flagged exclusive subsets. Missing winners prevent assuming all listed outcomes exhaust the event.'
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--draws', type=int, default=1_000_000, help='number of draws per window')
    parser.add_argument('--out', type=Path, default=ROOT / 'docs/audit.json')
    args = parser.parse_args()
    if args.draws < 100:
        parser.error('Use at least 100 draws')
    data = audit(args.draws)
    payload = json.dumps(data, indent=2, allow_nan=False) + '\n'
    with tempfile.NamedTemporaryFile(mode='w', dir=args.out.parent, delete=False, encoding='utf-8') as temp:
        temp.write(payload)
    Path(temp.name).replace(args.out)
    print(payload)


if __name__ == '__main__':
    main()
