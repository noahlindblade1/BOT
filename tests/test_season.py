"""Public snapshot checks plus an optional, independent replay of the private archive."""
from datetime import date, timedelta
import hashlib
import json
import unittest

from scripts import season as s


REPORT = json.loads((s.ROOT / "docs/season.json").read_bytes())
WEATHER = json.loads(s.w.OUTPUT.read_bytes())


def expected_events():
    ids, _ = s.archive.manifest()
    series = {ticker.split("-")[0] for ticker in ids}
    days = [date(2026, 9, 18) + timedelta(days=i) for i in range(31)]
    return {f"{code}-26{'SEP' if d.month == 9 else 'OCT'}{d.day:02}" for code in series for d in days}


class TestSeason(unittest.TestCase):
    def test_planned_event_ids_exclude_prior_manifests(self):
        planned = expected_events()
        self.assertEqual(len(planned), 744)
        self.assertEqual((REPORT["events"], REPORT["contracts"], REPORT["candidates"]), (744, 4464, 469))
        for name in ("weather.tsv", "weather_confirm.tsv", "history_universe.tsv",
                     "extension.tsv", "history_prior.tsv"):
            known = {r.split("\t")[0] for r in (s.ROOT / "scripts" / name).read_text().splitlines()}
            self.assertFalse(planned & known)

    def test_selection_and_checks(self):
        self.assertEqual(REPORT["trials"], 3**5)
        self.assertEqual(REPORT["settings"], dict(hour=12, spread=4, rebound=1.5, ask=95, premium=.064))
        self.assertEqual(REPORT["validation"], REPORT["development"]["confirmation"][0])
        self.assertFalse(REPORT["checks"]["Minimum support in all development windows"])
        for key in ("replication", "combined"):
            record = REPORT[key]
            self.assertEqual(record["validation"], WEATHER["sensitivity"]["validation"])
            gates = s.w.checks(record["validation"], record["test"], record["stress"])
            self.assertEqual(record["checks"], gates)
            self.assertEqual(sum(gates.values()), 3)
            self.assertFalse(record["passed"])

    def test_costs_and_daily_totals(self):
        for run in (REPORT, REPORT["replication"], REPORT["combined"]):
            for name, slip in (("test", 1), ("stress", 2)):
                stats = run[name]
                attr = run["attribution"][name]
                self.assertEqual(stats["openCost"], 0)
                self.assertEqual(len(stats["daily"]), stats["days"])
                self.assertEqual(sum(round(x * 100) for x in stats["daily"].values()),
                                 round(stats["pnl"] * 100))
                self.assertEqual(attr["fees"], stats["fees"])
                self.assertEqual(attr["shares"] * slip, round(attr["slippage"] * 100))
                self.assertAlmostEqual(attr["gross"] - attr["fees"] - attr["slippage"], attr["net"])
                self.assertEqual(attr["net"], stats["pnl"])
        combined = REPORT["combined"]
        self.assertEqual((combined["test"]["wins"], combined["test"]["count"]), (169, 193))
        self.assertEqual(combined["attribution"]["test"],
                         dict(shares=951, gross=15.63, slippage=9.51, fees=7, net=-.88))
        self.assertEqual(combined["stress"]["pnl"], -18.77)

    def test_inconsistent_costs_rejected(self):
        fill = dict(qty=4, won=1, ask=80, fee=5, pnl=71)
        self.assertEqual(s.attribution([fill], 1)["net"], .71)
        with self.assertRaisesRegex(ValueError, "reconciliation"):
            s.attribution([fill], 2)

    @unittest.skipUnless(s.file.exists() and s.archive.PRIVATE.exists(), "Requires both private archives")
    def test_actual_disjoint_events_and_full_replay(self):
        data = s.file.read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), REPORT["sha256"])
        raw = json.loads(data)
        previous = json.loads(s.archive.PRIVATE.read_bytes())
        self.assertEqual(set(raw["events"]), expected_events())
        self.assertFalse(set(previous["events"]) & set(raw["events"]))
        candidates = s.candidates(raw, "seasonal")
        base = [row[0] for row in candidates]
        old = s.w.candidates(previous, "confirmation", lag=900)[s.archive.NAME]
        for record, rows, period in (
            (REPORT, s.subset(candidates, REPORT["settings"]), "seasonal"),
            (REPORT["replication"], base, "seasonal"),
            (REPORT["combined"], base + old, "confirmation"),
        ):
            for name, slip in (("test", 1), ("stress", 2)):
                _, stats, fills = s.w.replay(rows, period, slip)
                self.assertEqual(record[name], stats)
                self.assertEqual(record["attribution"][name], s.attribution(fills, slip))
                self.assertEqual(len({f["ticker"].rsplit("-", 1)[0] for f in fills}), len(fills))
                for f in fills:
                    self.assertLessEqual(f["observation"] + 900, f["at"])
                    self.assertLess(f["at"], f["settled"])
                    self.assertEqual(f["cost"], f["qty"] * (f["ask"] + slip) + f["fee"])


if __name__ == "__main__":
    unittest.main()
