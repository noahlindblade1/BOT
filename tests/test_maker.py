"""ETH passive quoting rules. No network requests."""
from datetime import date
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from scripts import maker as m


RULE=m.Rule(5,4,2,1,35)
BEGIN,END=date(2026,12,1),date(2026,12,2)


def event(high=5600, low=4400, yes=True, name='A'):
    bars={5:(4900,5100,None,None),6:(4900,5100,1000,9000),
          7:(4900,5100,low,high),8:(4900,5100,None,None),
          9:(4900,5100,1000,9000)}
    return dict(ticker=name,time=m.ts(BEGIN),settled=m.ts(BEGIN)+901,
                day=str(BEGIN),yes=yes,bars=bars)


class PassiveBidTest(unittest.TestCase):
    def test_activation_and_expiry_exclude_surrounding_trades(self):
        r=event(high=5500, low=4500)
        self.assertEqual(m.bids(r['bars'],RULE),(45,45))
        self.assertEqual(m.replay([r],RULE,BEGIN,END)['count'],0)
        r['bars'][6]=(4400,4500,4200,9000)
        self.assertIsNone(m.bids(r['bars'],RULE))

    def test_one_sided_holds_the_entire_loss(self):
        r=event(high=5500,yes=False)
        out=m.replay([r],RULE,BEGIN,END)
        self.assertEqual(out['oneSided'],1)
        self.assertEqual(out['fees'],.01)
        self.assertEqual(out['pnl'],-.46)
        self.assertEqual(out['peakReserved'],.92)
        self.assertEqual(out['maxDrawdownDollars'],.46)
        self.assertEqual(out['daily'],{str(BEGIN):-.46})

    def test_pair_can_fill_only_once_per_leg(self):
        r=event()
        r['bars'][8]=r['bars'][7]
        for side in (True,False):
            r['yes']=side
            out=m.replay([r],RULE,BEGIN,END)
            self.assertEqual(out['paired'],1)
            self.assertEqual(out['count'],1)
            self.assertEqual(out['fees'],.02)
            self.assertEqual(out['pnl'],.08)
            self.assertEqual(m.replay([r],RULE,BEGIN,END,2,2)['count'],0)
            self.assertEqual(m.replay([r],RULE,BEGIN,END,1,2)['pnl'],.06)

    def test_late_settlement_is_reserved_and_outcome_censored(self):
        r=event(high=5500)
        r['settled']=m.ts(END)
        before=m.replay([r],RULE,BEGIN,END)
        r['yes']=False
        self.assertEqual(before,m.replay([r],RULE,BEGIN,END))
        self.assertEqual(before['count'],0)
        self.assertEqual(before['pending'],1)
        self.assertEqual(before['adjusted'],-.92)

    def test_low_cash_reserves_both_sides_up_front(self):
        with patch.object(m,'CAPITAL',100):
            r=m.replay([event(),event(name='B')],RULE,BEGIN,END)
            self.assertEqual(r['posted'],1)
            self.assertEqual(r['peakReserved'],.92)

    def test_missing_candle_cannot_be_mistaken_for_nonexecution(self):
        r=event()
        del r['bars'][8]
        with self.assertRaises(ValueError):
            m.replay([r],RULE,BEGIN,END)

    def test_aggregate_is_consistent_and_has_no_instrument_history(self):
        doc=json.loads((m.ROOT/'docs/maker.json').read_bytes())
        self.assertEqual(doc['protocol'],sha256((m.ROOT/'scripts/maker.md').read_bytes().replace(b'\r\n',b'\n')).hexdigest())
        self.assertEqual(doc['trials'],len(list(m.rules())))
        self.assertEqual(doc['passed'],all(doc['checks'].values()))
        self.assertNotIn('ticker',json.dumps(doc))
        for key in ['fit','validation','test','stress','feeOnly','depthOnly']:
            run=doc[key]
            self.assertEqual(run['paired']+run['oneSided'],run['count'])
            self.assertAlmostEqual(run['pairedPnl']+run['oneSidedPnl'],run['pnl'])
            self.assertAlmostEqual(sum(run['daily'].values()),run['pnl'])
            self.assertGreaterEqual(run['posted'],run['count'])
