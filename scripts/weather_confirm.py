"""Fixed earlier replication of the lower-temperature range signal. See weather-confirm.md."""

if __package__:
    from . import weather as w
else:
    import weather as w

from collections import defaultdict
from pathlib import Path
import json
import hashlib

ROOT = w.ROOT
PRIVATE = ROOT / "data/weather-confirm.json"
MANIFEST = Path(__file__).with_suffix(".tsv")
NAME = "Low inside range"


def prune(bundle):
    selected = set()
    station_reports = defaultdict(list)
    for station, stamp, temp, _ in bundle["observations"]:
        station_reports[station].append((stamp, temp))
    for event, group in bundle["events"].items():
        first = group[0]
        begin = first["start"]
        reports = [r for r in station_reports[first["station"]] if begin <= r[0] < first["close"]]
        for hour in range(10, 24):
            ts = begin + hour * 3600
            seen = [r for r in reports if r[0] + 900 <= ts]
            if not seen or ts - seen[-1][0] > 5400 or ts >= first["close"]:
                continue
            low = min(r[1] for r in seen)
            current = seen[-1][1]
            for m in group:
                lo, hi = m["lower"], m["upper"]
                if (
                    lo is not None
                    and hi is not None
                    and lo - 0.25 <= low <= hi + 0.25
                    and current - low >= 1.5
                ):
                    selected.add(m["ticker"])
    return selected


def manifest():
    ids = {}
    marked = set()
    for t, st, eligible in w.manifest_rows(MANIFEST):
        if t in ids or not t.startswith("KXLOWT"):
            raise ValueError("Unexpected additional market")
        ids[t] = st
        if eligible:
            marked.add(t)
    return ids, marked


def download():
    ids, marked = manifest()
    markets, active = w.history.contracts(ids)
    obs = w.fetch_obs(ids, "2026-10-18", "2026-11-14")
    books = {t: [] for t in ids}
    if prune(w.normalize(markets, books, obs, ids)) != marked:
        raise ValueError("Weather-only eligibility changed since the original sample")
    books.update(w.history.quotes({t: markets[t] for t in marked}, active & marked))
    w.history.save(w.normalize(markets, books, obs, ids), PRIVATE)


def evaluate():
    history = w.history
    first = json.loads(w.OUTPUT.read_text())
    raw = json.loads(PRIVATE.read_text())
    events = raw["events"]
    ids, marked = manifest()
    if first["name"] != NAME or first["sha256"] != hashlib.sha256(w.SOURCE.read_bytes()).hexdigest():
        raise ValueError("Run scripts/weather.py on the original cohort first")
    if prune(raw) != marked or {m["ticker"]: m["station"] for g in events.values() for m in g} != ids:
        raise ValueError("Cohort or meteorological conditions changed")
    for path in ("history_universe.tsv", "history_prior.tsv", "extension.tsv", "weather.tsv"):
        old = {line.split("\t")[0] for line in (MANIFEST.parent / path).read_text().splitlines()}
        if old & events.keys():
            raise ValueError("Event overlap")
    if any(m["quotes"] for g in events.values() for m in g if m["ticker"] not in marked):
        raise ValueError("Market outside prescreened coverage")
    test, logs = w.run(raw, "confirmation", lag=900, models=[NAME])
    stress, slogs = w.run(raw, "confirmation", lag=900, slip=2, models=[NAME])
    v = first["sensitivity"]["validation"]
    t, s = test[NAME], stress[NAME]
    gate = w.checks(v, t, s)
    first["confirmation"] = dict(
        validation=v,
        test=t,
        stress=s,
        checks=gate,
        passed=all(gate.values()),
        events=len(events),
        contracts=len(ids),
        candidates=len(marked),
        observations=len(raw["observations"]),
        stations=len(set(ids.values())),
        sha256=hashlib.sha256(PRIVATE.read_bytes()).hexdigest(),
    )
    history.save(dict(test=logs[NAME], stress=slogs[NAME]), ROOT / "dist/weather-confirm-trades.json")
    history.save(first, w.OUTPUT)
    print("Archive check", gate, t["count"], t["pnl"], s["pnl"])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    if parser.parse_args().download:
        download()
    evaluate()
