"""Run with python -m unittest discover -s tests -p 'audit*.py'."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import audit


FIRST = audit.instant('2026-11-24T00:00:00Z')
END = audit.instant('2026-12-29T12:00:00Z')
RULE = {'model': 'favorite', 'bankroll': 500, 'maxExposure': .2, 'cap': 10,
        'minEdge': .02, 'slip': .01, 'kelly': .25}


def sample(**overrides):
    base = dict(id='Event', ticker='Event-A', series='Test', category='Demo',
                yes=.80, no=.21, outcome=1, exclusive=True, period=60, fee_rate=.07,
                open_time='2026-12-01T01:45:00Z', at='2026-12-01T02:00:00Z',
                close='2026-12-02T02:00:00Z', settled='2026-12-02T03:00:00Z')
    base.update(overrides)
    return base


class Integrity(unittest.TestCase):
    def test_noncausal_and_invalid_rows_rejected(self):
        for change in [{'open_time': '2026-12-01T02:00:00Z'},
                       {'open_time': '2026-11-25T00:00:00Z'},
                       {'at': '2026-12-02T02:00:00Z'},
                       {'settled': '2026-12-01T02:00:00Z'},
                       {'at': '2026-12-01T02:20:00Z'}, {'exclusive': None},
                       {'yes': .5, 'no': .45}, {'outcome': .5}, {'yes': .0035}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit.inspect_cohort([sample(**change)], FIRST, END)

    def test_exclusive_subset_need_not_contain_winner(self):
        _, record = audit.inspect_cohort([sample(outcome=0)], FIRST, END)
        self.assertEqual(record['exclusiveWithoutWinner'], 1)
        with self.assertRaisesRegex(ValueError, 'Multiple winners'):
            audit.inspect_cohort([sample(), sample(ticker='Event-B')], FIRST, END)

    def test_no_duplicate_ticker_or_event_classification(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            audit.inspect_cohort([sample(), sample()], FIRST, END)
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            audit.inspect_cohort([sample(), sample(ticker='Event-B', exclusive=False)], FIRST, END)

    def test_later_sibling_does_not_enter_the_decision(self):
        group, checks = audit.inspect_cohort([
            sample(ticker='Event-B', at='2026-12-01T03:00:00Z'),
            sample(outcome=0)], FIRST, END)
        self.assertEqual(checks['simultaneous'], 1)
        self.assertEqual(group[0][0]['ticker'], 'Event-A')
        self.assertEqual(checks['exclusiveWithoutWinnerAtEntry'], 1)

    def test_replay_does_not_know_the_pending_outcome(self):
        paid, won = audit.replay([[sample()]], RULE)
        denied, lost = audit.replay([[sample(outcome=0)]], RULE)
        for key in ['cost','qty','fees','at','fill','probability','side']:
            self.assertEqual(paid[0][key], denied[0][key])
        self.assertAlmostEqual(won['pnl'] - lost['pnl'], paid[0]['qty'])
        boundary = audit.instant(sample()['settled'])
        pending, result = audit.replay([[sample()]], RULE, boundary)
        self.assertEqual(len(pending), 0)
        self.assertEqual(result['unsettled'], 1)
        self.assertEqual(result['markets'], 0)

    def test_cash_and_exposure_limits(self):
        self.assertIsNone(audit.independent_fill(sample(), RULE, 50000, 10000))
        self.assertIsNone(audit.independent_fill(sample(), {**RULE, 'kelly': 0}, 50000, 0))
        fill = audit.independent_fill(sample(), RULE, 50000, 0)
        self.assertEqual(fill['qty'], 12)
        self.assertEqual(fill['fees'], .13)
        self.assertEqual(fill['cost'], 9.85)
        self.assertLessEqual(fill['cost'], RULE['cap'])

    def test_finalist_eligibility_is_checked_before_sizing(self):
        rule = dict(RULE, maxSpread=.01, minTail=.2)
        self.assertIsNotNone(audit.independent_fill(sample(),rule,50000,0))
        self.assertIsNone(audit.independent_fill(sample(no=.22),rule,50000,0))
        self.assertIsNone(audit.independent_fill(sample(yes=.82,no=.19),rule,50000,0))
        self.assertAlmostEqual(audit.forecast(sample(), 'shrink'),.736)


class Resampling(unittest.TestCase):
    def test_blocks_preserve_calendar_order_including_wraps(self):
        ids = audit.blocks(np.random.default_rng(4), 100, 14, 3)
        self.assertEqual(ids.shape, (100, 14))
        self.assertTrue(np.all(np.diff(ids, axis=1)[:, [0,1,3,4,6,7,9,10,12]] % 14 == 1))

    def test_resampling_reproduces_flat_losses_and_first_day_drawdown(self):
        arr = np.array([[-.1,-.2]] * 4)
        a, b = audit.sample_paths([arr, arr], 100, 500, 7)
        np.testing.assert_array_equal(a,b)
        np.testing.assert_allclose(a[0], 500 * (.9**4-1))
        np.testing.assert_allclose(a[1], 1-.9**4)
        np.testing.assert_allclose(a[2], 500 * (.8**4-1))

    def test_tail_average_and_loss_rate(self):
        stats = audit.distribution(np.arange(-5,95))
        self.assertEqual(stats['lossRate'], .05)
        self.assertEqual(stats['tailMean05'], -3)
        self.assertEqual(stats['p50'], 44.5)

    def test_zero_days_are_kept_in_the_return_series(self):
        finished, summary = audit.replay([[sample()]], RULE)
        start, stop = FIRST.date(), END.date()
        metrics, rates = audit.daily((finished,summary,start,stop),500)
        self.assertEqual(metrics['settlementDays'],1)
        self.assertEqual(len(rates),(stop-start).days+1)
        self.assertEqual(metrics['pnlExtraCent'],2.03)

    def test_published_audit_contains_no_private_market_rows(self):
        report = json.loads((audit.ROOT/'docs/audit.json').read_text())
        def inspect(node):
            if isinstance(node, dict):
                self.assertFalse(set(node) & {'id','ticker','price','yes','no','label','trades','title'})
                for x in node.values():
                    inspect(x)
            elif isinstance(node,list):
                for x in node:
                    inspect(x)
        inspect(report)
        self.assertEqual(report['monteCarlo']['paths'],2_000_000)
        self.assertEqual(report['integrity']['overlappingEvents'],0)


@unittest.skipUnless(all((audit.ROOT / f).exists() for f in
                         ['data/history.json','data/prior.json','dist/backtest.json','dist/favorite.json',
                          'dist/finalists.json']),
                     'Rebuild the private historical ledgers to run the independent integration test')
class PrivateReplay(unittest.TestCase):
    def test_reconciliation_including_all_finalists(self):
        checks, _, books = audit.ledgers()
        self.assertEqual(checks['reconciledTrades'],934)
        self.assertEqual(checks['reconciledLedgers'],15)
        self.assertEqual(books['favoriteFinalist'][1]['pnl'],5.99)
        self.assertEqual(books['shrinkFinalist'][1]['pnl'],-5.44)
        self.assertEqual(books['reversionFinalist'][1]['pnl'],-48.34)
        self.assertEqual(checks['validationPending'],21)
        self.assertEqual(books['favorite'][1]['pnl'],80.07)
        self.assertEqual(books['original'][1]['pnl'],-96.92)
        self.assertEqual(books['favoriteMatched'][1]['pnl'],6.64)


if __name__ == '__main__':
    unittest.main()
