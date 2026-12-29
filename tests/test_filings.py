"""Offline tests for disclosure timestamps, exclusions and source validation."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts import filings as f

ACC = '0000000002-25-000003'
LINK = f'https://www.sec.gov/Archives/edgar/data/1/{ACC.replace("-","")}/{ACC}-index.htm'
STAMP = '2025-07-07T18:00:00-04:00'
ACCEPTED = f.timestamp(STAMP)
REF = dict(accession=ACC,url=LINK,accepted=ACCEPTED)


def feed(url=LINK):
    def entry(k):
        loc = url if k=='Issuer' else url.replace('data/1/', 'data/2/')
        return f"""<entry><category term="4"/><title>Example ({k})</title>
        <link href="{loc}"/><updated>{STAMP}</updated></entry>"""
    return f"""<feed xmlns="http://www.w3.org/2005/Atom">
    <updated>2025-07-07T18:05:00-04:00</updated>
    {entry('Reporting')}{entry('Issuer')}</feed>""".encode()


def stock(code='P',direction='A',share='10',price='11.1235',day='2025-07-03',swap='0'):
    return f"""<nonDerivativeTransaction>
      <transactionCoding><transactionCode>{code}</transactionCode>
      <equitySwapInvolved>{swap}</equitySwapInvolved></transactionCoding>
      <securityTitle><value>Common stock</value></securityTitle>
      <transactionDate><value>{day}</value></transactionDate>
      <transactionAmounts>
      <transactionShares><value>{share}</value></transactionShares>
      <transactionPricePerShare><value>{price}</value></transactionPricePerShare>
      <transactionAcquiredDisposedCode><value>{direction}</value></transactionAcquiredDisposedCode>
      </transactionAmounts>
    </nonDerivativeTransaction>"""


def raw(lines,kind='4',planned='true'):
    return f"""<ACCEPTANCE-DATETIME>20250707180000
ACCESSION NUMBER: {ACC}
<ownershipDocument>
<documentType>{kind}</documentType><periodOfReport>2025-07-03</periodOfReport>
<issuer><issuerCik>1</issuerCik><issuerName>Sample Corp</issuerName>
<issuerTradingSymbol>ABC</issuerTradingSymbol></issuer>
<reportingOwner><reportingOwnerId><rptOwnerCik>0002</rptOwnerCik>
<rptOwnerName>Reporter Name</rptOwnerName></reportingOwnerId>
<reportingOwnerRelationship><isOfficer>1</isOfficer>
<isDirector>true</isDirector></reportingOwnerRelationship></reportingOwner>
<aff10b5One>{planned}</aff10b5One>
<nonDerivativeTable>{lines}</nonDerivativeTable>
<derivativeTable><derivativeTransaction/></derivativeTable>
</ownershipDocument>""".encode()


class TestFilings(unittest.TestCase):
    def test_one_accession_multiple_reporting_entities(self):
        as_of, refs=f.entries(feed())
        self.assertEqual(f.utc(as_of),'2025-07-07T22:05:00Z')
        self.assertEqual(list(refs.values()),[REF])
        self.assertRaises(ValueError,f.entries,feed('https://evil.invalid/redirect'))

    def test_cutoff_uses_sec_acceptance_not_trade_date(self):
        self.assertRaises(ValueError,f.entries,feed(),f.timestamp('2025-07-07T21:59:59Z'))
        self.assertEqual(f.entries(feed(),ACCEPTED)[0],ACCEPTED)
        self.assertRaises(ValueError,f.timestamp,'2025-07-07T18:00:00')
        self.assertRaises(ValueError,f.parse_submission,REF,raw(stock()).replace(b'180000',b'180001'))
        self.assertRaises(ValueError,f.parse_submission,REF,raw(stock()).replace(ACC.encode(),b'other'))

    def test_filter_non_cash_transactions_and_price_rounding(self):
        lines = [stock(),stock('S','D'),stock('G'),stock('M'),stock('F','D'),stock('A'),
                 stock('S','A'),stock(swap='1'),stock(day='2025-07-08'),
                 stock(price=''),stock(price='NaN'),stock(price='-2'),stock(share='0')]
        record=f.parse_submission(REF,raw(''.join(lines)))
        screen=f.screen(ACCEPTED,[record])
        self.assertEqual(screen['stats']['excluded'],len(lines)-2+1)
        self.assertEqual([r['side'] for r in screen['rows']],['Buy','Sell'])
        self.assertEqual(screen['rows'][0]['amount'],111.24)
        self.assertTrue(screen['rows'][0]['planned'])
        self.assertEqual(screen['rows'][0]['role'],'Director · Officer')
        self.assertEqual(screen['rows'][0]['accepted'],'2025-07-07T22:00:00Z')
        self.assertNotIn('Reporter Name',json.dumps(screen))

    def test_amendment_never_double_counts_or_creates_a_signal(self):
        a=f.parse_submission(REF,raw(stock(),planned='0'))
        b=f.parse_submission(REF,raw(stock(),kind='4/A'))
        self.assertFalse(a['rows'][0]['planned'])
        self.assertFalse(f.screen(ACCEPTED,[b])['rows'])
        self.assertFalse(f.screen(ACCEPTED,[a,b])['rows'])

    def test_failed_refresh_preserves_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            prior=folder/'snapshot.json'
            prior.write_text('existing')
            (folder/'feed.atom').write_bytes(feed())
            with patch.object(sys,'argv',['filings.py','--source-dir',d,'--out',str(prior)]):
                self.assertRaises(FileNotFoundError, f.main)
                self.assertEqual(prior.read_text(),'existing')
                (folder/(ACC+'.txt')).write_bytes(raw(stock()))
                self.assertEqual(f.collect(folder)['stats']['purchases'],1)

    def test_saved_feed_is_sorted_unique_and_time_bounded(self):
        doc=json.loads((f.ROOT/'docs/filings.json').read_text(encoding='utf-8'))
        rows=doc['rows']
        self.assertEqual(len(rows),len({x['id'] for x in rows}))
        self.assertEqual(len(rows),doc['stats']['purchases']+doc['stats']['sales'])
        self.assertEqual([x['amount'] for x in rows],sorted([x['amount'] for x in rows],reverse=True))
        for x in rows:
            self.assertTrue(f.LINK.fullmatch(x['url']))
            self.assertLessEqual(f.timestamp(x['accepted']),f.timestamp(doc['asOf']))
            self.assertGreater(x['price'],0)
            self.assertGreater(x['shares'],0)
            self.assertFalse(x['amended'])


if __name__=='__main__':
    unittest.main()
