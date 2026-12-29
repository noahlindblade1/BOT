"""Evaluate frozen finalists on disjoint, earlier exchange history. No ranking or refitting."""
import hashlib
import json
import subprocess
from collections import Counter

from audit import ROOT, check, read, instant, inspect_cohort, replay, compare


def evaluate():
    source = ROOT / 'data/extension.json'
    records = read(source)
    last = max(instant(r['settled']) for r in records)
    events, counts = inspect_cohort(records, instant('2026-10-01T00:00:00Z'), instant('2026-11-14T00:00:00Z'))
    old = read('data/history.json') + read('data/prior.json')
    for field in ['ticker','id']:
        check({r[field] for r in records}.isdisjoint(r[field] for r in old), 'Overlap in '+field)
    check(last < min(instant(r['at']) for r in old), 'Overlapping historical periods')
    check(not any('sport' in r['category'].lower() for r in records), 'Unexpected sports category')
    choices = read('docs/sweep.json')['finalists']
    # Settings and labels frozen in public commit 6ccff05 before the additional collection.
    rules = {x['settings']['model']+'Finalist': x['settings'] for x in choices}
    check(rules['favoriteFinalist'] == read('audited-paper.json'), 'Paper rule changed')
    check([x['index'] for x in choices] == [1794643,841364,907139], 'Wrong finalists')
    rules['favorite'] = read('favorite-paper.json')
    rules['original'] = dict(rules['favorite'], model='reversion')
    # Run the same production JS execution logic as the other historical experiments.
    js = """
    import {backtest} from './engine.mjs'
    import {readFileSync} from 'node:fs'
    const raw=JSON.parse(readFileSync('data/extension.json','utf8'))
    const rules=JSON.parse(readFileSync(0,'utf8'))
    const out={}
    for(const [key,rule] of Object.entries(rules)) {
      out[key]={standard:backtest(raw,rule),stress:backtest(raw,{...rule,slip:.02})}
    }
    process.stdout.write(JSON.stringify(out))
    """
    data = json.loads(subprocess.check_output(
        ['node','--input-type=module','-e',js],input=json.dumps(rules).encode(),cwd=ROOT))
    comparisons = []
    ties = Counter()
    total = 0
    for key, rule in rules.items():
        row = dict(name=key, settings=rule)
        for condition, slip in [('standard', .01), ('stress', .02)]:
            ref = data[key][condition]
            params = dict(rule, slip=slip)
            book, summary = replay(events, params, tie_report=ref, diagnostics=ties)
            compare(book, summary, ref)
            total += len(book)
            row[condition] = dict(**summary, fees=ref['summary']['fees'], cost=ref['summary']['cost'])
            if condition == 'standard':
                row['categories'] = ref['categories']
        comparisons.append(row)
    output = dict(sourceSHA256=hashlib.sha256(source.read_bytes()).hexdigest(),
                  firstQuote=min(r['at'] for r in records), lastSettlement=last.isoformat(),
                  lockedAt='6ccff05bcc369645ecf6f85306daaa94158157f8',
                  **counts, checked=total, ties=ties, results=comparisons)
    (ROOT/'dist').mkdir(exist_ok=True)
    (ROOT/'dist/replication.json').write_text(json.dumps(data,allow_nan=False)+'\n',encoding='utf8')
    (ROOT/'docs/replication.json').write_text(json.dumps(output,indent=2,allow_nan=False)+'\n',encoding='utf8')
    print(counts)
    for r in comparisons:
        print(r['name'], r['standard']['count'], r['standard']['pnl'], r['stress']['pnl'])
    print('Reconciled',total,'records')
    return output


if __name__ == '__main__':
    evaluate()
