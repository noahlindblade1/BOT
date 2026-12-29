"""Offline checks for the read-only team feed."""
import unittest
from scripts import agent_feed as a

if __package__:
    from .test_forward import SLOT, TICKER, EVENT, fixture
else:
    from test_forward import SLOT, TICKER, EVENT, fixture


def clock():
    moments = iter([SLOT, SLOT + 10])
    return lambda: next(moments)


class AgentFeed(unittest.TestCase):
    def test_live_candidate(self):
        feed = a.read({}, fixture, clock())
        self.assertEqual((feed["stations"], feed["books"], feed["errors"]), (1, 1, []))
        self.assertEqual(feed["marks"], {TICKER: 69})
        [q] = feed["quotes"]
        self.assertEqual((q["ticker"], q["event"], q["size"], q["bid"], q["ask"]),
                         (TICKER, EVENT, 12, 69, 72))
        self.assertEqual((q["observed"], q["at"]), (SLOT - 900, SLOT + 9))
        self.assertAlmostEqual(q["p"], .769)

    def test_require_confirmed_prices_and_limit_visible_depth(self):
        def changed(path, **params):
            obj, at = fixture(path, **params)
            if path == "markets/orderbooks":
                obj["orderbooks"][0]["orderbook_fp"]["no_dollars"] = [[price, "1.85"]]
            return obj, at

        for price in [".27", ".29"]:
            self.assertEqual(a.read({}, changed, clock())["quotes"], [])
        price = ".28"
        self.assertEqual(a.read({}, changed, clock())["quotes"][0]["size"], 1)
        times = iter([SLOT, SLOT + 37])
        self.assertEqual(a.read({}, fixture, lambda: next(times))["quotes"], [])

    def test_no_data_or_invalid_request(self):
        def offline(*args, **kwargs):
            raise OSError("Unavailable")

        result = a.read({}, offline, clock())
        self.assertEqual(result["quotes"], [])
        self.assertTrue(result["errors"])
        for value in (None, ["/../"], [TICKER + "?foo"], ["KXSPORTS-26DEC30-B30.5"]):
            with self.assertRaises(ValueError):
                a.read({"open": value}, offline, clock())

    def test_position_marks_and_finality(self):
        market = fixture("events")[0]["events"][0]["markets"][0]
        now = SLOT + 10

        def fetch(path, **params):
            self.assertEqual(params["tickers"], TICKER)
            return {"markets": [market]}, now

        def held():
            return a.portfolio([TICKER, TICKER], fetch, lambda: now)

        self.assertEqual(held(), ({TICKER: 69}, {}, []))
        market.update(status="determined", result="yes")
        self.assertEqual(held(), ({}, {}, []))
        market.update(status="finalized", settlement_ts=a.f.iso(now + 1))
        self.assertTrue(held()[2])
        now += 2
        self.assertEqual(held(), ({}, {TICKER: 1}, []))
        market.update(result="no", settlement_value_dollars="0.0000")
        self.assertEqual(held(), ({}, {TICKER: 0}, []))
        market.update(result="scalar", settlement_value_dollars="0.5000")
        self.assertTrue(held()[2])

    def test_archived_and_missing_position(self):
        now = SLOT + a.f.DAY + 120
        market = fixture("markets")[0]["markets"][0]
        market.update(market_type="binary", notional_value_dollars="1.0000")

        def fetch(path, **params):
            return {"markets": [market] if path == "historical/markets" else []}, now

        def held():
            return a.portfolio([TICKER], fetch, lambda: now)

        self.assertEqual(held(), ({}, {TICKER: 1}, []))
        market["ticker"] = "OTHER"
        self.assertTrue(held()[2])


if __name__ == "__main__":
    unittest.main()
