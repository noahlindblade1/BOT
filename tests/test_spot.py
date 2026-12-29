"""Regression checks for the time and execution assumptions of the BTC study."""
import json
import math
import unittest

import numpy as np
from scripts import spot as s, spot_history as quotes


class Spot(unittest.TestCase):
    def test_ten_second_gap_and_strictly_prior_base(self):
        series=np.linspace(50000,50500,12000)
        original=quotes.features(series,4500,5280)
        series[5270:]=1
        self.assertEqual(original,quotes.features(series,4500,5280))
        self.assertAlmostEqual(original['move'],math.log(series[5269]/series[4440:4500].mean())*10000)

    def test_invalid_or_duplicate_rows_fail_closed(self):
        row=dict(ticker='KXBTC15M-X',at=s.midnight('2026-12-01')+120,minute=2,day='2026-12-01',
                 settled=s.midnight('2026-12-01')+910,outcome=1,sigma=1,move=1,short=1,bid=.5,ask=.51)
        self.assertEqual(s.observations([row]),[row])
        for rows in [[row,row],[dict(row,ask=.3)],[dict(row,sigma=0)],[dict(row,settled=row['at'])]]:
            with self.assertRaises(ValueError):
                s.observations(rows)

    def test_reject_holdout_input(self):
        with self.assertRaisesRegex(ValueError,'Test inputs'):
            s.select([dict(at=s.midnight(s.P['testStart']))])

    def test_outcome_is_not_a_feature_and_pending_capital_is_reserved(self):
        r=dict(ticker='test',bid=.5,ask=.51,at=10,minute=13,settled=400,outcome=1,sigma=1,move=9,short=1)
        rule=dict(coefficients=None,edge=0)
        self.assertEqual(s.predict(r,None),s.predict(dict(r,outcome=0),None))
        a,orders=s.replay([r],rule,400,.01)
        self.assertEqual(orders,[])
        self.assertEqual(a['pnl'],0)
        self.assertGreater(a['openCost'],0)
        self.assertIsNone(s.debit(r,.9,500,20,0,.01))

    def test_side_specific_fill_and_cost(self):
        o=s.debit(dict(bid=.54,ask=.55),.05,500,0,0,.01)
        self.assertEqual(o['side'],0)
        self.assertEqual(o['fill'],.47)
        self.assertLessEqual(o['cost'],5)
        self.assertEqual(o['cost'],4.88)
        self.assertEqual(o['fees'],.18)

    def test_public_summary(self):
        for name in ['spot','weather','maker']:
            report=json.loads((s.ROOT/f'docs/{name}.json').read_bytes())
            self.assertEqual(report['passed'],all(report['checks'].values()))
            for key in ['validation','test','stress']:
                section=report[key]
                self.assertAlmostEqual(sum(section['daily'].values()),section['pnl'])

    @unittest.skipUnless((s.ROOT/'data/spot.json').exists(),'Private BTC snapshot unavailable')
    def test_original_frozen_replay(self):
        sample=s.observations(json.loads((s.ROOT/'data/spot.json').read_bytes()))
        report=json.loads((s.ROOT/'docs/spot.json').read_bytes())
        cut=s.midnight(s.P['testStart'])
        winner=s.select([r for r in sample if r['at']<cut])[0]
        self.assertEqual(winner['rule'],report['selected'])
        self.assertEqual(winner['validation'],report['validation'])
        test=[r for r in sample if r['at']>=cut and r['minute']==winner['rule']['minute']]
        for key,cost in [('test',.01),('stress',.02)]:
            replay,orders=s.replay(test,winner['rule'],s.midnight(s.P['endExclusive']),cost)
            self.assertEqual(replay,report[key])
            self.assertEqual(len(set(o['ticker'] for o in orders)),len(orders))


if __name__=='__main__':
    unittest.main()
