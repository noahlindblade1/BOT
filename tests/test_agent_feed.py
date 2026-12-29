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

    def test_two_local_dates_before_trading_hours_and_no_quote_data(self):
        early = SLOT - 9 * 3600  # 02:00 in Boston, 23:00 the previous day in Los Angeles
        calls = []

        def fetch(path, **params):
            self.assertEqual(path, "events")
            calls.append(params["tickers"].split(","))
            data, _ = fixture(path)
            event = data["events"][0]
            market = event["markets"][0]
            event["markets"].extend([
                dict(market, ticker=EVENT + "-T30", strike_type="less", cap_strike=30),
                dict(market, ticker=EVENT + "-T31", strike_type="greater", floor_strike=31),
                dict(market, ticker=EVENT + "-T32", strike_type="greater", floor_strike=32,
                     status="closed"),
                dict(market, ticker=EVENT + "-T33", strike_type="greater", floor_strike=33,
                     rules_primary="Non-weather contract"),
            ])
            return data, early

        report = a.read({}, fetch, lambda: early)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(calls[0]), 48)
        self.assertIn("KXLOWTBOS-26DEC31", calls[0])
        self.assertIn("KXLOWTLAX-26DEC29", calls[0])
        self.assertEqual(report["quotes"], [])
        [event] = report["markets"]["KXLOWTBOS"]
        self.assertEqual(set(event), {"date", "event", "title", "close", "contracts"})
        self.assertEqual(event["date"], "2026-12-30")
        self.assertEqual([m["label"] for m in event["contracts"]], ["30–31°F", "≤ 29°F", "≥ 32°F"])
        self.assertTrue(all(set(m) == {"label", "ticker"} for m in event["contracts"]))

    def test_optional_map_failure_preserves_trades(self):
        def outage(path, **params):
            if path == "events" and len(params["tickers"].split(",")) == 48:
                raise TimeoutError("Optional map unavailable")
            return fixture(path, **params)

        data = a.read({}, outage, clock())
        self.assertEqual(data["markets"], {})
        self.assertFalse(data["errors"])
        self.assertEqual(data["quotes"][0]["ticker"], TICKER)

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

    def test_exit_only_bid_check(self):
        calls = []
        market = fixture("events")[0]["events"][0]["markets"][0]
        depth = fixture("markets/orderbooks")[0]
        book = depth["orderbooks"][0]["orderbook_fp"]
        book["yes_dollars"] = [["0.69", "4.97"], ["0.64", "200"]]
        now = SLOT + 13

        def fetch(path, **params):
            calls.append(path)
            if path == "markets":
                self.assertEqual(params["tickers"], TICKER)
                return {"markets": [market]}, SLOT + 5
            self.assertEqual(path, "markets/orderbooks")
            self.assertEqual(params["tickers"], [TICKER])
            return depth, SLOT + 9

        def check():
            return a.read({"open": [TICKER], "target": [TICKER, TICKER], "exitsOnly": True},
                          fetch, lambda: now)

        self.assertEqual(check(), {"asOf": now, "exitBooks": {
            TICKER: {"bid": 69, "size": 4, "at": SLOT + 5}}, "errors": []})
        self.assertCountEqual(calls, ["markets", "markets/orderbooks"])
        book["yes_dollars"][0][1] = "12.99"
        self.assertEqual(check()["exitBooks"][TICKER]["size"], 5)
        for key, changed in [("status", "determined"), ("result", "no"),
                             ("yes_bid_dollars", "0.70"), ("is_provisional", True),
                             ("close_time", a.f.iso(now)), ("settlement_ts", a.f.iso(now))]:
            original = market.get(key)
            market[key] = changed
            self.assertFalse(check()["exitBooks"])
            market[key] = original
        for levels in [[], [["0.69", "0.99"]], [["0.73", "3"]], [["0.69", "7"], ["0.69", "1"]]]:
            book["yes_dollars"] = levels
            self.assertFalse(check()["exitBooks"])
        book["yes_dollars"] = [["0.69", "3"]]
        now = SLOT + 20
        self.assertTrue(check()["exitBooks"])
        for now in (SLOT + 21, SLOT + 8):
            report = check()
            self.assertFalse(report["exitBooks"])
            self.assertTrue(report["errors"])

    def test_exit_failure_does_not_stop_full_scan(self):
        def fetch(path, **params):
            if path == "markets" and "status" in params:
                raise TimeoutError("Unavailable")
            if path == "markets":
                market = fixture("events")[0]["events"][0]["markets"][0]
                return {"markets": [market]}, SLOT
            return fixture(path, **params)

        request = {"open": [TICKER], "target": [TICKER]}
        moments = iter([SLOT, SLOT, SLOT + 10, SLOT + 10])
        result = a.read(request, fetch, lambda: next(moments))
        self.assertEqual(result["marks"], {TICKER: 69})
        self.assertEqual(result["quotes"][0]["ticker"], TICKER)
        self.assertFalse(result["errors"])
        self.assertFalse(result["exitBooks"])
        result = a.read(dict(request, exitsOnly=True), fetch, lambda: SLOT)
        self.assertTrue(result["errors"])
        self.assertFalse(result["exitBooks"])

    def test_exit_targets_must_be_held(self):
        def unused(*args, **kwargs):
            raise AssertionError("No requests allowed")

        for req in ({"target": [TICKER]}, {"target": None}, {"target": ["invalid"]},
                    {"open": [TICKER], "target": TICKER}, {"exitsOnly": "true"}):
            with self.assertRaises(ValueError):
                a.read(req, unused)
        self.assertEqual(a.read({"open": [TICKER], "target": [], "exitsOnly": True}, unused, lambda: SLOT),
                         dict(asOf=SLOT, exitBooks={}, errors=[]))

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
