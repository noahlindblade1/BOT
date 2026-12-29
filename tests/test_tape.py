"""Tests for market activity aggregation. No exchange connection needed."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts import tape as t

CID='0x'+'a'*64
END=100*t.WINDOW
START=END-t.WINDOW
MARKET={'ticker':'PM-1','title':'Example','category':'Economics','url':'https://polymarket.com/event/example'}


def data(n=8,vol=100):
    past=[(START-i*t.WINDOW,vol,'NO') for i in range(1,n+1)]
    return dict(rows=[(END,1e8,'NO'),(END-1,60,'NO'),(START+1,160,'YES'),(START,80,'YES')]+past,
                truncated=False)


class TestTape(unittest.TestCase):
    def test_boundaries_exclude_future_and_current_from_reference(self):
        row,n=t.compare(MARKET,data(),END)
        self.assertEqual((row['count'],row['volume'],row['baseline'],row['multiple']),(3,300,100,3))
        self.assertEqual((row['samples'],n),(8,11))
        self.assertEqual(row['side'],'YES')
        self.assertTrue(row['flagged'])
        self.assertFalse(t.compare(MARKET,data(vol=110),END)[0]['flagged'])
        self.assertIsNone(t.compare(MARKET,data(7),END))
        self.assertRaises(ValueError,t.compare,MARKET,data(),END+1)

    def test_partial_oldest_period_is_discarded(self):
        self.assertIsNone(t.compare(MARKET,dict(data(),truncated=True),END))
        row,_=t.compare(MARKET,dict(data(10),truncated=True),END)
        self.assertEqual(row['samples'],9)
        row,_=t.compare(MARKET,data(30),END)
        self.assertEqual(row['samples'],24)

    def test_no_single_trade_alert_or_unsupported_direction(self):
        d=data()
        d['rows'][1]=(END-1,60,'Unknown')
        self.assertEqual(t.compare(MARKET,d,END)[0]['side'],'Unknown')
        d['rows'][1]=(END-1,200,'NO')
        self.assertEqual(t.compare(MARKET,d,END)[0]['side'],'Mixed')
        d['rows']=d['rows'][3:]
        self.assertIsNone(t.compare(MARKET,d,END))

    def test_feed_drops_account_information_and_maps_binary_sides(self):
        response=dict(data=[dict(timestamp=END-i,size=20,side=s,outcome=o,condition_id=CID,
                                 proxy_wallet='redacted',transaction_hash='redacted')
                            for i,(s,o) in enumerate([('BUY','Yes'),('SELL','No'),('SELL','Yes'),('BUY','No')])],
                      pagination={'has_more':True})
        client=Mock()
        client.get.return_value=response
        saved=t.sample(client,CID)
        self.assertEqual([x[2] for x in saved['rows']],['YES','YES','NO','NO'])
        self.assertNotIn('redacted',str(saved))
        self.assertTrue(saved['truncated'])
        self.assertTrue(client.get.call_args.kwargs['taker_only']=='true')
        response['data'][0]['size']=float('nan')
        self.assertRaises(ValueError,t.sample,client,CID)
        self.assertRaises(ValueError,t.screen,{CID:MARKET},{CID:None},END)

    def test_sports_and_nonbinary_conditions_excluded(self):
        m=dict(id='123',active=True,acceptingOrders=True,closed=False,conditionId=CID,
               outcomes=['Yes','No'],question='Example')
        e=dict(tags=['economy'],slug='test-market',markets=[m])
        self.assertIn(CID,t.universe([e]))
        self.assertEqual(t.universe([dict(e,tags=['sports','economy'])]),{})
        self.assertEqual(t.universe([dict(e,markets=[dict(m,outcomes=['Up','Down'])])]),{})

    def test_screen_is_aggregate_only(self):
        snapshot=json.loads((t.ROOT/'docs/tape.json').read_text(encoding='utf8'))
        self.assertEqual(snapshot['stats']['eligible'],len(snapshot['rows']))
        self.assertEqual(snapshot['stats']['flagged'],sum(x['flagged'] for x in snapshot['rows']))
        for row in snapshot['rows']:
            self.assertEqual(set(row),{'ticker','title','category','url','start','end','volume','baseline',
                                        'multiple','samples','count','side','flagged'})
            self.assertTrue(row['url'].startswith('https://polymarket.com/event/'))
            self.assertEqual(row['end'],snapshot['asOf'])
            self.assertGreaterEqual(row['samples'],8)
            self.assertGreaterEqual(row['count'],3)


if __name__=='__main__':
    unittest.main()
