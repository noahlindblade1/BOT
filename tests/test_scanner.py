"""Network-free regression tests for the public paper scanner."""
from decimal import Decimal as D
import json
import unittest
from unittest.mock import patch

import scanner as s

AT = "2026-12-29T19:00:00Z"
LATER = "2026-12-30T00:00:00Z"
K = (D(".07"), D("10"), D(".01"))
OPEN = "2026-12-29T18:00:00Z"
EVENT = "TEST-26DEC29"


def example():
    def market(outcome, ask, bid):
        return dict(ticker=EVENT + "-" + outcome, event_ticker=EVENT, status="active",
                    market_type="binary", notional_value_dollars="1", close_time=LATER,
                    open_time=OPEN, yes_ask_dollars=ask, yes_bid_dollars=bid,
                    no_ask_dollars=str(1 - D(bid)), yes_ask_size_fp="150.23",
                    yes_bid_size_fp="5.99", yes_sub_title=outcome)
    return dict(event_ticker=EVENT, series_ticker="TEST", title="High temperature",
                category="Climate and Weather", mutually_exclusive=True, collateral_return_type="MECNET",
                markets=[market("COLD", ".66", ".65"), market("HOT", ".35", ".34")])


def pm():
    event = dict(slug="rate", seriesSlug="policy", title="Rate decision", category="macro")
    def side(long, name):
        return dict(long=long, description=name, tradable=True,
                    marketSideType="MARKET_SIDE_TYPE_INSTRUMENT", identifier="rate-hold")
    market = dict(slug="rate-hold", endDate=LATER, startDate=OPEN, minimumTradeQty=.01,
                  feeCoefficient=.11, marketSides=[side(False, "Change"), side(True, "Hold")],
                  active=True, closed=False, status="MARKET_STATUS_OPEN",
                  bestBidQuote=dict(value=".3"), bestAskQuote=dict(value=".4"))
    def level(p, n):
        return dict(px=dict(value=p, currency="USD"), qty=n)
    book = dict(marketSlug=market["slug"], state="MARKET_STATE_OPEN",
                bids=[level(".32", "90"), level(".344", "5.75")],
                offers=[level(".38", "120"), level(".345", "4.7")])
    return event, market, book


class ScannerTests(unittest.TestCase):
    def test_bid_size_backs_no_with_exact_metadata(self):
        cold, hot, basket = s._kalshi_event(example(), AT, *K)
        self.assertEqual((cold["category"], cold["open_time"]), ("Climate and Weather", OPEN))
        self.assertEqual((cold["series"], cold["event"], hot["id"]), ("TEST", EVENT, EVENT + "-HOT"))
        self.assertEqual((cold["yes"], cold["no"], cold["yes_size"], cold["no_size"]),
                         (.66, .35, 150, 5))
        self.assertEqual((basket["kind"], basket["qty"], basket["payout"]), ("basket", 5, 5))
        self.assertLess(basket["net"], 0)

    def test_exclusivity_and_identity_required(self):
        event = example()
        for key, value in (("mutually_exclusive", False), ("collateral_return_type", "DIRECNET")):
            self.assertEqual(len(s._kalshi_event(dict(event, **{key: value}), AT, *K)), 2)
        event["markets"][1]["ticker"] = event["markets"][0]["ticker"]
        self.assertFalse(any(x["kind"] == "basket" for x in s._kalshi_event(event, AT, *K)))

    def test_event_fee_override_and_unsupported_fees(self):
        event = example()
        event["fee_multiplier_override"] = 1.5
        rows = s._kalshi_event(event, AT, *K)
        self.assertTrue(rows)
        self.assertTrue(all(r["fee_rate"] == .105 for r in rows))
        event["fee_type_override"] = "unsupported"
        self.assertEqual(s._kalshi_event(event, AT, *K), [])

    def test_stale_invalid_empty_and_crossed_book_skipped(self):
        event = example()
        for key, value in (("no_ask_dollars", ".32"), ("yes_ask_dollars", ".6"),
                           ("status", "inactive"), ("yes_bid_size_fp", "0.99"),
                           ("close_time", AT), ("yes_bid_dollars", "NaN"),
                           ("yes_bid_size_fp", None), ("is_provisional", True),
                           ("open_time", LATER), ("mve_collection_ticker", "combo"),
                           ("mve_selected_legs", [{"leg": "A"}])):
            bad = dict(event["markets"][0], **{key:value})
            self.assertFalse(s._kalshi_event(dict(event, markets=[bad]), AT, *K))

    def test_profitable_basket_and_cost_cap(self):
        nos = [s._leg(label, "NO", label, ".6", 40) for label in "ABC"]
        row = s._basket(dict(event="e"), nos, *K)
        self.assertEqual((row["qty"], row["payout"]), (5, 10))
        self.assertEqual((row["premium"], row["fees"], row["slippage"]), (9, .27, .15))
        self.assertEqual((row["cost"], row["net"]), (9.42, .58))
        self.assertTrue(all(x["side"] == "NO" for x in row["legs"]))
        self.assertIsNone(s._basket(dict(event="e"), nos, D(".07"), D(".4"), D(".01")))

    def test_apparent_edge_lost_to_costs(self):
        legs = [s._leg(label, "NO", label, ".49", 1) for label in "AB"]
        row = s._basket(dict(event="e"), legs, *K)
        self.assertEqual((row["fees"], row["net"]), (.04, -.04))

    def test_subcent_premium_cannot_create_false_profit(self):
        legs = [s._leg(label, "NO", label, ".499", 1) for label in "AB"]
        row = s._basket(dict(event="e"), legs, D(0), D(10), D(0))
        self.assertEqual((row["rounding"], row["net"], row["cost"]), (.002, 0, 1))

    def test_directional_hedge_buys_easier_yes_and_harder_no(self):
        for direction, keyword, field, strikes in (
                ("greater", "above", "floor_strike", [2, 3]),
                ("less", "below", "cap_strike", [3, 2])):
            event = dict(example(), mutually_exclusive=False, collateral_return_type="DIRECNET")
            easy, hard = event["markets"]
            for m, strike in zip(event["markets"], strikes):
                m.update(strike_type=direction, **{field:strike},
                         rules_primary=f"If inflation is {keyword} {strike}.0% in June, then the market resolves to Yes.")
            easy.update(yes_ask_dollars=".35", yes_bid_dollars=".34", no_ask_dollars=".66")
            hard.update(yes_ask_dollars=".61", yes_bid_dollars=".60", no_ask_dollars=".40")
            def pairs():
                return [r for r in s._kalshi_event(event, AT, *K) if r["kind"] == "basket"]
            pair, = pairs()
            self.assertEqual(pair["basket_type"], "threshold")
            self.assertGreater(pair["net"], 0)
            self.assertEqual([(x["id"], x["side"]) for x in pair["legs"]],
                             [(easy["ticker"], "YES"), (hard["ticker"], "NO")])
            for update in ({"rules_secondary":"Different settlement rules"},
                           {"close_time":"2026-12-31T00:00:00Z"},
                           {"custom_strike":{"city":"B"}}, {field:7},
                           {"rules_primary":hard["rules_primary"].replace("June","July")},
                           {"rules_primary":hard["rules_primary"].replace(" is ", " is not ")}):
                event["markets"] = [easy, dict(hard, **update)]
                self.assertEqual(pairs(), [])
            event.update(markets=[easy,hard], collateral_return_type="")
            self.assertEqual(pairs(), [])

    def test_poly_long_short_and_quantity(self):
        e, m, book = pm()
        row = s._poly_row(e, m, book, AT, *K[1:])
        self.assertEqual((row["category"], row["series"], row["open_time"]), ("Macro", "policy", OPEN))
        self.assertEqual((row["yes_label"], row["no_label"]), ("Hold", "Change"))
        self.assertEqual((row["yes"], row["no"], row["yes_size"], row["no_size"]),
                         (.345, .656, 4, 5))
        self.assertEqual((row["qty"], row["fee_rate"]), (4, .11))
        for key, value in (("marketSlug", "different"), ("state", "MARKET_STATE_EXPIRED"),
                           ("bids", []), ("offers", [])):
            self.assertIsNone(s._poly_row(e, m, dict(book, **{key: value}), AT, *K[1:]))

    def test_fractional_quote_is_not_extrapolated_to_full_size(self):
        event, market, book = pm()
        book["offers"][1]["qty"] = "0.01"
        book["bids"][1]["qty"] = "0.75"
        row = s._poly_row(event, market, book, AT, *K[1:])
        self.assertTrue(row["skipped_fractional"])
        self.assertEqual((row["yes"], row["no"], row["yes_size"], row["no_size"]),
                         (.38, .68, 120, 90))
        book["offers"][1]["px"]["value"] = ".16"
        self.assertIsNone(s._poly_row(event, market, book, AT, *K[1:]))

    @patch("scanner._get", side_effect=TimeoutError("private test text"))
    def test_outage_returns_no_signals_or_sensitive_error_text(self, _get):
        snapshot = s.scan()
        self.assertEqual(snapshot["rows"], [])
        self.assertTrue(all(v["status"] == "error" for v in snapshot["venues"]))
        self.assertNotIn("private test text", json.dumps(snapshot))

    def test_partial_data_preserved_and_sorted(self):
        event = example()
        def response(url, **params):
            if url == s.K_API + "/series":
                return {"series": [dict(ticker="TEST", category="Climate and Weather",
                                        fee_type="quadratic", fee_multiplier=1)]}, AT
            if url == s.K_API + "/events" and not params.get("min_updated_ts"):
                return dict(events=[event]), AT
            raise TimeoutError()
        with patch("scanner._get", side_effect=response):
            snapshot = s.scan()
        self.assertEqual([v["status"] for v in snapshot["venues"]], ["partial", "error"])
        self.assertEqual(snapshot["venues"][0]["seen"], 2)
        self.assertEqual(len(snapshot["rows"]), 3)
        values = [r["net"] / r["qty"] for r in snapshot["rows"]]
        self.assertEqual(values, sorted(values, reverse=True))

    def test_full_traversal_excludes_combo_and_deduplicates(self):
        e, m, book = pm()
        e["markets"] = [m, dict(m, slug="combo")]
        def response(url, **params):
            if url == s.K_API + "/series":
                return {"series": [dict(ticker="TEST", fee_type="quadratic", fee_multiplier=1)]}, AT
            if url == s.K_API + "/events":
                return dict(events=[example()], cursor="" if params.get("cursor") else "next"), AT
            if url == s.P_API + "/events":
                return dict(events=[] if params["offset"] else [e]), AT
            if url == s.P_API + "/markets/rate-hold/book":
                return {"marketData": book}, AT
            raise ValueError("Unexpected query")
        with patch("scanner._get", side_effect=response) as get:
            snapshot = s.scan(full=True)
        self.assertTrue(any(x.kwargs.get("cursor") == "next" for x in get.call_args_list))
        self.assertEqual([v["status"] for v in snapshot["venues"]], ["ok", "ok"])
        self.assertFalse(any(v["truncated"] for v in snapshot["venues"]))
        self.assertEqual(len(snapshot["rows"]), 4)
        self.assertEqual({r["category"] for r in snapshot["rows"]}, {"Climate and Weather", "Macro"})

    def test_category_quota_prefers_distinct_events(self):
        groups = {"A": [("a", 1), ("a", 2), ("b", 3)], "B": [("x", 9)]}
        self.assertEqual(s._balanced(groups, 2, lambda t:t[1], lambda t:t[0]),
                         [("a", 1), ("b", 3), ("x", 9)])


if __name__ == "__main__":
    unittest.main()
