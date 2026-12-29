"""Offline tests for prospective snapshots, entry timing and settlement."""

from pathlib import Path
import tempfile
import unittest
from scripts import forward as f

SLOT = f.w.unix("2026-12-30T16:00:00Z")
EVENT = "KXLOWTBOS-26DEC30"
TICKER = EVENT + "-B30.5"


def fixture(path, **params):
    if path == "series":
        return {"series": [dict(ticker="KXLOWTBOS", fee_type="quadratic", fee_multiplier=1)]}, SLOT + 1
    if path == "metar":
        return [
            dict(
                icaoId="KBOS",
                obsTime=SLOT - mins * 60,
                receiptTime=f.iso(SLOT - mins * 60 + 30),
                rawOb="METAR KBOS 301500Z RMK T" + temp + "1010",
            )
            for mins, temp in [(120, "1011"), (15, "0022"), (3, "1033")]
        ], SLOT + 3
    if path == "events":
        market = dict(
            ticker=TICKER,
            event_ticker=EVENT,
            status="active",
            market_type="binary",
            strike_type="between",
            notional_value_dollars="1.0000",
            rules_primary="minimum temperature at Boston (CLIBOS) according to The Weather Company",
            open_time=f.iso(SLOT - f.DAY),
            close_time=f.iso(SLOT + 13 * 3600 - 60),
            floor_strike=30,
            cap_strike=31,
            yes_bid_dollars="0.6900",
            yes_ask_dollars="0.7200",
            no_ask_dollars="0.3100",
            yes_ask_size_fp="12.5",
            yes_bid_size_fp="5.0",
        )
        return (
            dict(
                events=[
                    dict(
                        event_ticker=EVENT,
                        series_ticker="KXLOWTBOS",
                        mutually_exclusive=True,
                        markets=[market],
                    )
                ]
            ),
            SLOT + 6,
        )
    if path == "markets/orderbooks":
        return (
            dict(
                orderbooks=[
                    dict(
                        ticker=TICKER,
                        orderbook_fp=dict(yes_dollars=[["0.69", "10"]], no_dollars=[["0.28", "17"]]),
                    )
                ]
            ),
            SLOT + 9,
        )
    if path == "markets":
        return (
            dict(
                markets=[
                    dict(
                        ticker=TICKER,
                        event_ticker=EVENT,
                        status="finalized",
                        result="yes",
                        settlement_ts=f.iso(SLOT + f.DAY),
                    )
                ]
            ),
            SLOT + f.DAY + 50,
        )
    raise AssertionError(path)


def ready(stage="validation"):
    state = f.initial(SLOT - f.DAY)
    if stage == "test":
        state = f.initial(SLOT - 24 * f.DAY)
    return state, f.snapshot(SLOT, fixture)


class Forward(unittest.TestCase):
    def test_fresh_boot_and_timestamp_guard(self):
        state = f.initial(SLOT)
        snap = f.snapshot(SLOT, fixture)
        f.book(state, snap, SLOT + 10)
        self.assertFalse(any(state["accounts"].values()))
        report = f.summary(state, snap, SLOT + 10)
        self.assertEqual(report["status"], "waiting")
        self.assertIsNone(report["passed"])
        self.assertTrue(all(v is None for v in report["checks"].values()))
        for delay in [-1, 37, f.GRACE, 3601]:
            state, snap = ready()
            f.book(state, snap, SLOT + delay)
            self.assertFalse(any(state["accounts"].values()))

    def test_weather_lag_publication_and_terms(self):
        state, snap = ready()
        self.assertEqual(len(snap["confirmed"]), 1)
        q = snap["confirmed"][0]
        self.assertAlmostEqual(q["low"], 30.02)
        self.assertAlmostEqual(q["current"], 35.96)
        self.assertAlmostEqual(q["p"], 0.769)

        def late(path, **opts):
            data, t = fixture(path, **opts)
            if path == "metar":
                data[1]["receiptTime"] = f.iso(SLOT + 1)
            return data, t

        self.assertFalse(f.snapshot(SLOT, late)["signals"])
        for patch in [dict(fee_multiplier_override=2), dict(mutually_exclusive=False)]:

            def terms(path, **opts):
                data, t = fixture(path, **opts)
                if path == "events":
                    data["events"][0].update(patch)
                return data, t

            self.assertFalse(f.snapshot(SLOT, terms)["signals"])

    def test_quoted_and_rechecked_depth(self):
        for condition in ["first", "second", "changed", "late"]:
            state, snap = ready()

            def changed(path, **opts):
                data, t = fixture(path, **opts)
                if path == "events" and condition == "first":
                    data["events"][0]["markets"][0]["yes_ask_size_fp"] = "5.99"
                if path == "markets/orderbooks":
                    book = data["orderbooks"][0]["orderbook_fp"]
                    if condition == "second":
                        book["no_dollars"] = [[".28", "5.9"]]
                    if condition == "changed":
                        book["no_dollars"] = [[".27", "100"]]
                    if condition == "late":
                        t = SLOT + 40
                return data, t

            f.book(state, f.snapshot(SLOT, changed), SLOT + 11)
            self.assertFalse(any(state["accounts"].values()))

    def test_two_ledgers_dedupe_and_settlement(self):
        state, snap = ready("test")
        f.book(state, snap, SLOT + 12)
        f.book(state, snap, SLOT + 13)
        self.assertEqual(state["accounts"]["validation"], [])
        self.assertEqual(len(state["accounts"]["test"]), 1)
        self.assertEqual(state["accounts"]["test"][0]["cost"], 447)
        self.assertEqual(state["accounts"]["stress"][0]["cost"], 377)
        data, stamp = fixture("markets")
        f.apply_results(state, data["markets"], SLOT + 10)
        f.apply_results(state, [dict(data["markets"][0], status="determined")], stamp)
        self.assertEqual(f.stats(state["accounts"]["test"])["open"], 1)
        f.settle(state, fixture, lambda: stamp)
        f.settle(state, fixture, lambda: stamp)
        a = f.stats(state["accounts"]["test"])
        self.assertEqual((a["count"], a["open"], a["pnl"], a["cash"]), (1, 0, 1.53, 501.53))
        self.assertEqual(sum(a["daily"].values()), 1.53)
        self.assertEqual(f.stats(state["accounts"]["stress"])["pnl"], 1.23)

    def test_fixed_horizon_and_coverage(self):
        state, snap = ready()
        start = state["start"]
        for n, expected in [
            (0, "validation"),
            (20, "validation"),
            (21, None),
            (22, None),
            (23, "test"),
            (59, "test"),
            (60, None),
        ]:
            self.assertEqual(f.phase(state, start + n * f.DAY), expected)
        final = f.summary(state, snap, start + 61 * f.DAY)
        self.assertEqual(final["status"], "failed")
        self.assertFalse(final["passed"])
        self.assertFalse(final["checks"]["80% station hours in both periods"])

    def test_final_verdict_waits_for_both_account_settlements(self):
        state, snap = ready()
        start = state["start"]
        state["coverage"] = dict(validation=21 * 24 * 14, test=37 * 24 * 14)
        for name in f.BOOKS:
            n = 20 if name == "validation" else 30
            state["accounts"][name] = [
                dict(recognized=start + i * f.DAY, cost=80, fee=1, pnl=20, won=1, p=0.9, mid=0.75)
                for i in range(n)
            ]
        end = start + 61 * f.DAY
        self.assertIsNone(f.summary(state, snap, start + 59 * f.DAY)["passed"])
        self.assertTrue(f.summary(state, snap, end)["passed"])
        state["accounts"]["stress"].append(dict(cost=100, fee=2))
        self.assertEqual(f.summary(state, snap, end)["status"], "settling")
        self.assertIsNone(f.summary(state, snap, end)["passed"])

    def test_journal_lock_restart_and_missing_feed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            f.save(root / "forward-state.json", f.initial(SLOT - f.DAY))
            a = f.cycle(root, fixture, lambda: SLOT + 10)
            self.assertEqual(a["validation"]["open"], 1)
            b = f.cycle(root, fixture, lambda: SLOT + 76)
            self.assertEqual(b["validation"]["open"], 1)
            self.assertEqual(a["coverage"], b["coverage"])

            def broken(*a, **kw):
                raise OSError("offline")

            c = f.cycle(root, broken, lambda: SLOT + 3602)
            self.assertTrue(c["errors"])
            self.assertEqual(c["validation"]["open"], 1)
            (root / "forward.lock").touch()
            with self.assertRaises(FileExistsError):
                f.cycle(root, fixture, lambda: SLOT + 7200)


if __name__ == "__main__":
    unittest.main()
