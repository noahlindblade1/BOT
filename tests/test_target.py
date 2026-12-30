import unittest
from scripts import target_replay as t
from scripts import radar as r


class Replay(unittest.TestCase):
    def test_exact_gate_includes_rounded_fee_and_slippage(self):
        self.assertEqual(t.fee(10,50),18)
        self.assertEqual(t.order(.5698,49,1),518)
        self.assertIsNone(t.order(.56979,49,1))
        self.assertIsNone(t.order(.5698,49,2))

    def test_future_only_and_after_sale_costs(self):
        row=dict(y=0,settled=20000,path=[[100,80,81],[3700,59,60]])
        self.assertEqual(t.realize(row,'YES',0,518,1,False),(-518,False))
        row['path'].append([7300,60,61])
        self.assertEqual(t.realize(row,'YES',0,518,1,False),(55,True))
        self.assertEqual(t.realize(row,'YES',0,518,1,True),(-518,False))
        self.assertEqual(t.realize(row,'NO',0,518,1,False),(482,False))

    def test_calibration_excludes_unresolved(self):
        x=dict(id='abc',category='A',y=1,settled=t.VALID,path=[[t.VALID-3600,35,36]])
        self.assertFalse(t.train(t.groups([x])))
        x['settled']-=1
        self.assertEqual(t.train(t.groups([x,x]))['*',3][0],1)

    def test_at_most_one_per_event(self):
        x=dict(id='abc',category='A',ticker='ON',y=1,settled=t.TEST-5,path=[[t.VALID,69,70]])
        a=t.replay(t.groups([x,dict(x,ticker='OFF')]),{},'Favorite tilt',t.VALID,t.TEST)
        self.assertEqual(len(a),1)


class Coverage(unittest.TestCase):
    def test_filter(self):
        for cat in ('Sports','Esports','',None,'NCAA Football','soccer'):
            self.assertFalse(r.eligible(cat))
        self.assertFalse(r.eligible('Culture','NFL champion'))
        self.assertTrue(r.eligible('Unknown new industry','Can this launch?'))

    def test_pages(self):
        def fetch(url,**params):
            if url.endswith('series'):return {'series':[]},100
            if url.endswith('markets'):
                m=dict(slug='coin',question='price',active=True,status='MARKET_STATUS_OPEN',category='technology',
                       bestBidQuote={'value':.69},bestAskQuote={'value':.70})
                return dict(markets=[m,m,dict(m,slug='ball',category='sports')]),100
            e=dict(event_ticker='A',series_ticker='x',category='World',title='Launch',markets=[
                dict(ticker='A-1',status='active',yes_bid_dollars=.5,yes_ask_dollars=.51)])
            return dict(events=[e],cursor='' if 'cursor' in params else 'continue'),100
        result=r.sweep({},2,fetch)
        k,p=result['venues']
        self.assertEqual((k['pages'],k['listed'],p['quoted'],p['watchCount']),(2,1,1,1))
        self.assertTrue(k['complete'] and p['complete'])
        self.assertEqual(r.verify_hits(result,fetch)['opportunities'],[])

    def test_second_book_requires_depth_price_and_freshness(self):
        now=1800000000
        row=dict(qty=10,basket_type='exclusive',fee_rate=.07,close='2030-01-01T00:00:00Z',
                 legs=[dict(id=i,side='NO',price=.4,size=10) for i in ('A','B')])
        def check(bid,depth,age):
            def fetch(url,**params):
                fp=dict(yes_dollars=[[bid,depth]],no_dollars=[['0.39',10]])
                return dict(orderbooks=[dict(ticker=t,orderbook_fp=fp) for t in ['A','B']]),now-age
            return r.confirm(row,fetch,lambda:now)
        self.assertGreater(check('0.60',10,4)['net'],0)
        for args in [('0.60',9,0),('0.59',10,0),('0.60',10,16)]:
            self.assertIsNone(check(*args))

