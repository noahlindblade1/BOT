"""Tests for weather decision timing, costs, fixed rule replication and privacy."""

import hashlib
import math
import json
import unittest
from scripts import weather as w, weather_confirm as c


def fixture(result=1):
    start = w.unix("2026-12-12T05:00:00Z")
    entry = start + 36000
    event = "KXLOWTBOS-26DEC12"
    m = dict(
        ticker=event + "-B30.5",
        start=start,
        close=start + 86340,
        settled=start + 110000,
        lower=30,
        upper=31,
        station="BOS",
        result=result,
        quotes=[[entry, 69, 72], [entry + 3600, 69, 72]],
    )
    return dict(
        events={event: [m]},
        observations=[
            ["BOS", entry - 4800, 31, 25],
            ["BOS", entry - 900, 34, 26],
            ["BOS", entry - 899, 24, 20],
        ],
    )


class TestWeather(unittest.TestCase):
    def test_parse_precise_reports(self):
        raw = """station,valid,tmpf,metar
BOS,2026-12-12 08:53,34,KBOS 120853Z RMK T00111010
BOS,2026-12-12 09:53,30,KBOS 120953Z COR RMK T10111011
NYC,2026-12-12 10:53,41,KNYC 121053Z 05/01 A3000
"""
        self.assertEqual(w.metar([raw]), [["BOS", w.unix("2026-12-12T08:53:00Z"), 33.98, 30.2]])

    def test_observation_lag_and_future_outcome(self):
        for outcome in [0, 1]:
            data = fixture(outcome)
            rows = w.candidates(data, "test", lag=900)[c.NAME]
            self.assertEqual(len(rows), 1)
            stamp, event, ask, ticker, obs, side, p, mid, market = rows[0]
            self.assertEqual(stamp - obs, 900)
            self.assertEqual(side, True)
            self.assertAlmostEqual(p, mid + 0.064)
            self.assertEqual(ask, 72)
            self.assertEqual(c.prune(data), {ticker})
            self.assertEqual(w.candidates(data, "test", lag=899)[c.NAME], [])

    def test_stale_and_closed_books(self):
        data = fixture()
        data["observations"] = data["observations"][:1]
        self.assertFalse(w.candidates(data, "test", lag=900)[c.NAME])
        data = fixture()
        book = next(iter(data["events"].values()))[0]
        book["quotes"].append([book["close"], 70, 71])
        with self.assertRaisesRegex(ValueError, "Timestamp"):
            w.candidates(data, "test", lag=900)

    def test_rounded_costs_and_risk_limits(self):
        self.assertEqual(w.size(72, 0.8, 50000, 0, 1), (6, 447, 9))
        self.assertIsNone(w.size(72, 0.8, 50000, 4999, 1))
        self.assertIsNone(w.size(72, 0.73, 50000, 0, 1))
        self.assertIsNone(w.size(99, 0.999, 50000, 0, 1))

    def test_pending_cost_excluded_from_validation_and_duplicated_events_skipped(self):
        rows = w.candidates(fixture(), "test", lag=900)[c.NAME]
        _, summary, logs = w.replay(rows + rows, "test")
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["qty"] * 100 - logs[0]["cost"], round(summary["pnl"] * 100))
        rows[0][-1]["settled"] = w.unix("2026-12-29T00:00:00Z")
        _, summary, logs = w.replay(rows, "test")
        self.assertEqual(logs, [])
        self.assertLess(summary["score"], 0)
        self.assertEqual(summary["pnl"], 0)

    def test_published_results_reconcile(self):
        raw = w.OUTPUT.read_text()
        report = json.loads(raw)
        self.assertNotIn("ticker", raw)
        self.assertNotIn("KXLOW", raw)
        self.assertEqual(report["name"], w.select(report["validationGrid"]))
        self.assertFalse(report["passed"])
        for key in [None, "sensitivity"] + (["confirmation"] if "confirmation" in report else []):
            record = report[key] if key else report
            for window in ("validation", "test", "stress"):
                s = record[window]
                self.assertAlmostEqual(sum(s["daily"].values()), s["pnl"])
            self.assertEqual(record["passed"], all(record["checks"].values()))
            self.assertEqual(
                record["checks"], w.checks(record["validation"], record["test"], record["stress"])
            )

    @unittest.skipUnless(w.SOURCE.exists(), "Requires the station data")
    def test_fifteen_minute_prefilter_covers_all_intraday_signals(self):
        # Verify this optimization using the complete independent 38-series input.
        raw = json.loads(w.SOURCE.read_text())
        subset = c.prune(raw)
        for period in ("validation", "test"):
            for row in w.candidates(raw, period, 900)[c.NAME]:
                self.assertIn(row[3], subset)

    def test_disjoint_event_universe(self):
        ids, selected = c.manifest()
        main = w.identifiers()
        self.assertEqual((len(main), len(ids), len(selected)), (9996, 3600, 374))
        self.assertFalse(set(ids) & set(main))
        events = {t.rsplit("-", 1)[0] for t in main.keys() | ids.keys()}
        self.assertEqual(len(events), 2266)
        for name in ("history_universe.tsv", "history_prior.tsv", "extension.tsv"):
            old = {row.split("\t")[0] for row in (w.MANIFEST.parent / name).read_text().splitlines()}
            self.assertFalse(old & events)

    @unittest.skipUnless(w.SOURCE.exists() and c.PRIVATE.exists(), "Requires the private cohorts")
    def test_frozen_rule_replays(self):
        report = json.loads(w.OUTPUT.read_text())
        for source, segment, period, lag in (
            (w.SOURCE, report, "test", 420),
            (w.SOURCE, report["sensitivity"], "test", 900),
            (c.PRIVATE, report["confirmation"], "confirmation", 900),
        ):
            raw = source.read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), segment.get("sha256", report["sha256"]))
            data = json.loads(raw)
            for slip, k in [(1, "test"), (2, "stress")]:
                scores, books = w.run(data, period, lag, slip, [c.NAME])
                self.assertEqual(segment[k], scores[c.NAME])
                for trade in books[c.NAME]:
                    self.assertLessEqual(trade["observation"] + lag, trade["at"])
                    self.assertLess(trade["at"], trade["settled"])
                    self.assertLessEqual(trade["cost"], 500)
                    event = trade["ticker"].rsplit("-", 1)[0]
                    m = next(b for b in data["events"][event] if b["ticker"] == trade["ticker"])
                    self.assertEqual(trade["won"], m["result"])
                    self.assertEqual(trade["side"], "YES")
                    self.assertGreaterEqual(trade["at"], m["start"] + 36000)
                    bid, ask = next((b, a) for ts, b, a in m["quotes"] if ts == trade["at"])
                    self.assertEqual(ask, trade["ask"])
                    self.assertTrue(53 <= ask <= 95 and 0 < ask - bid <= 6)
                    known = [
                        (ts, t)
                        for station, ts, t, _ in data["observations"]
                        if station == m["station"] and m["start"] <= ts <= trade["at"] - lag
                    ]
                    low = min(t for ts, t in known)
                    at, temp = max(known)
                    self.assertTrue(m["lower"] - 0.25 <= low <= m["upper"] + 0.25)
                    self.assertGreaterEqual(temp - low, 1.5)
                    self.assertEqual(at, trade["observation"])
                    self.assertLessEqual(trade["at"] - at, 5400)
                    self.assertAlmostEqual(trade["p"], min(0.985, (bid + ask) / 200 + 0.064))
                    fill = (ask + slip) / 100
                    qty = trade["qty"]
                    cost = math.ceil(0.07 * qty * fill * (1 - fill) * 100 - 1e-9) + qty * (ask + slip)
                    self.assertEqual(trade["cost"], cost)
                    self.assertEqual(trade["pnl"], 100 * qty * m["result"] - cost)


if __name__ == "__main__":
    unittest.main()
