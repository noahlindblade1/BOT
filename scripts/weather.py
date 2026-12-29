"""Timestamped station signals on a separate Kalshi daily high/low cohort."""

from collections import defaultdict, Counter
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import time
from urllib.parse import urlencode
from urllib.request import urlopen

if __package__:
    from . import history
else:
    import history

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/weather.json"
OUTPUT = ROOT / "docs/weather.json"
MANIFEST = Path(__file__).with_suffix(".tsv")
IEM = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?"
DAYS = {
    "seasonal": ("2026-09-18", "2026-10-18"),
    "confirmation": ("2026-10-19", "2026-11-12"),
    "discovery": ("2026-11-14", "2026-11-23"),
    "validation": ("2026-11-25", "2026-12-08"),
    "test": ("2026-12-10", "2026-12-27"),
}
LAG = 7 * 60
LIMIT = 5
MODELS = [
    "Observed crossing",
    "Evening low support",
    "Late low avoidance",
    "Late high avoidance",
    "Low inside range",
    "High inside range",
    "Low outside range",
    "High outside range",
    "Dew point support",
    "Evening cooling",
]
BANK = 50000


def unix(s):
    return int(history.parse(s).timestamp())


def metar(texts):
    obs = {}
    for text in texts:
        for row in csv.DictReader(io.StringIO(text)):
            msg = row.get("metar") or ""
            m = re.search(r"\bT([01]\d{3})([01]\d{3})?\b", msg)
            if not m or "COR" in msg or "K" + row["station"] + " " not in msg:
                continue

            def convert(s):
                return round(32 + 0.18 * int(s[1:]) * (-1 if s[0] == "1" else 1), 2) if s else None

            key = (row["station"], unix(row["valid"] + "Z"))
            obs[key] = [convert(m[1]), convert(m[2])]
    return [[*key, *obs[key]] for key in sorted(obs)]


def manifest_rows(path):
    for row in path.read_text(encoding="utf8").splitlines():
        event, station, codes = row.split("\t")
        for code in codes.split(","):
            yield event + "-" + code.rstrip("*"), station, code.endswith("*")


def identifiers():
    return {t: st for t, st, _ in manifest_rows(MANIFEST)}


def normalize(contracts, quotes, obs, ids=None):
    if ids is None:
        ids = identifiers()
    if set(contracts) != set(ids) or set(quotes) != set(ids):
        raise ValueError("Historical ticker mismatch")
    if set(ids.values()) - {o[0] for o in obs}:
        raise ValueError("Missing station " + str(set(ids.values()) - {o[0] for o in obs}))
    events = defaultdict(list)
    for t, station in sorted(ids.items()):
        m = contracts[t]
        if not (
            m["ticker"] == t
            and m["status"] == "finalized"
            and m["result"] in ("yes", "no")
            and "CLI" + station in m["rules_primary"]
            and "The Weather Company" in m["rules_primary"]
            and m["market_type"] == "binary"
            and float(m["notional_value_dollars"]) == 1
            and m["strike_type"] in ("greater", "less", "between")
        ):
            raise ValueError("Unexpected terms " + t)
        event = m["event_ticker"]
        if not t.startswith(event + "-"):
            raise ValueError("Unexpected event")
        close = unix(m["close_time"])
        offset = next(
            i
            for i, group in {
                5: "BOS DCA EWR MCO SDF TTN ATL MIA NYC PHL",
                6: "DFW HOU MSP MSY OKC SAT AUS MDW",
                7: "DEN PHX",
                8: "LAS SAN SEA LAX SFO",
            }.items()
            if station in group.split()
        )
        code = event.split("-")[1]
        month = {"SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}[code[2:5]]
        start = int(datetime(2026, month, int(code[-2:]), offset, tzinfo=timezone.utc).timestamp())
        if not (
            start % 3600 == 0
            and 5 <= start % 86400 // 3600 <= 8
            and unix(m["settlement_ts"]) >= close
            and unix(m["open_time"]) < start
            and close - start in (86340, 86400, 90000)
        ):
            raise ValueError("Unexpected close " + t)
        low = m.get("floor_strike")
        high = m.get("cap_strike")
        if m["strike_type"] == "greater":
            low += 1
        if m["strike_type"] == "less":
            high -= 1
        books = []
        for stamp, bid, ask, *_ in quotes[t]:
            if not (stamp % 3600 == 0 and start < stamp < min(start + 86400, close) and bid and ask):
                continue
            b, a = round(float(bid) * 100), round(float(ask) * 100)
            if 0 < b < a < 100:
                if abs(b - float(bid) * 100) > 1e-8 or abs(a - float(ask) * 100) > 1e-8:
                    raise ValueError("Unexpected price increment")
                books.append([stamp, b, a])
        events[event].append(
            dict(
                ticker=t,
                station=station,
                start=start,
                close=close,
                settled=unix(m["settlement_ts"]),
                result=int(m["result"] == "yes"),
                lower=low,
                upper=high,
                quotes=books,
            )
        )
    for e, group in events.items():
        if len(group) != 6 or len({(m["station"], m["start"]) for m in group}) != 1:
            raise ValueError("Event structure changed " + e)
    used = set(ids.values())
    return dict(events=events, observations=[r for r in obs if r[0] in used])


def fetch_obs(ids, first="2026-11-13", until="2026-12-29"):
    a, b = map(datetime.fromisoformat, (first, until))
    texts = []
    stations = sorted(set(ids.values()))
    for i in range(0, len(stations), 5):
        params = dict(
            station=stations[i : i + 5],
            data=["tmpf", "metar"],
            year1=a.year,
            month1=a.month,
            day1=a.day,
            year2=b.year,
            month2=b.month,
            day2=b.day,
            tz="Etc/UTC",
            format="onlycomma",
            latlon="no",
            elev="no",
            missing="M",
            trace="T",
            direct="no",
            report_type=[3, 4],
        )
        for j in range(5):
            try:
                with urlopen(IEM + urlencode(params, doseq=True), timeout=60) as f:
                    text = f.read().decode()
                if not text.startswith("station,valid,"):
                    raise ValueError("Incomplete station file")
                texts.append(text)
                break
            except (OSError, ValueError):
                if j == 4:
                    raise
                time.sleep(5 * 2**j)
        time.sleep(3)
    return metar(texts)


def download():
    ids = identifiers()
    markets, active = history.contracts(ids)
    books = history.quotes(markets, active)
    history.save(normalize(markets, books, fetch_obs(ids)), SOURCE)


def proposals(is_high, hour, lower, upper, ext, current, dew, bid, ask):
    """Inputs available at the decision. Prices in cents, temperatures in Fahrenheit."""
    if not 0 < bid < ask < 100 or ask - bid > 6:
        return
    mid = (bid + ask) / 200
    no_price = 100 - bid

    def side(name, yes, edge=0.08, certainty=None):
        baseline = mid if yes else 1 - mid
        p = certainty if certainty else min(0.985, baseline + edge)
        return name, yes, ask if yes else no_price, p, baseline

    # Guard against conversion uncertainty by at least one degree.
    crossed = (is_high and upper is not None and ext >= upper + 1) or (
        not is_high and lower is not None and ext <= lower - 1
    )
    confirmed = (is_high and upper is None and ext >= lower + 1) or (
        not is_high and lower is None and ext <= upper - 1
    )
    if crossed or confirmed:
        yield side(MODELS[0], confirmed, certainty=0.99)
        return
    if not is_high and lower is not None and ext >= lower - 0.25 and hour >= 16 and 40 <= ask < 80:
        yield side(MODELS[1], True)
    if lower is None or upper is None:
        return
    direction = 1 if is_high else -1
    distance = (lower - ext) if is_high else (ext - upper)
    remaining = (lower - current) if is_high else (current - upper)
    if (
        distance >= 0.5
        and remaining >= 0.6 * (24 - hour)
        and hour >= (17 if is_high else 19)
        and 78 <= no_price <= 96
    ):
        yield side(MODELS[3 if is_high else 2], False, 0.075)
    if lower - 0.25 <= ext <= upper + 0.25 and 53 <= ask <= 95 and hour >= (16 if is_high else 10):
        if (ext - current) * direction >= 1.5:
            yield side(MODELS[5 if is_high else 4], True, 0.064)
    if distance >= 1.5 and hour >= (15 if is_high else 13) and 65 <= no_price <= 95:
        if remaining >= 3:
            yield side(MODELS[7 if is_high else 6], False, 0.067)
    if (
        not is_high
        and hour >= 8
        and dew is not None
        and dew >= upper + 1
        and distance >= 0.5
        and 60 <= no_price <= 96
    ):
        yield side(MODELS[8], False, 0.07)
    if not is_high and hour >= 17 and distance >= 0.5 and current - ext <= 0.5 and 25 <= ask < 75:
        yield side(MODELS[9], True, 0.08)


def candidates(bundle, period, lag=LAG):
    start, stop = DAYS[period]
    observations = defaultdict(list)
    for station, stamp, temp, dew in bundle["observations"]:
        observations[station].append((stamp, temp, dew))
    result = defaultdict(list)
    for event, group in bundle["events"].items():
        first = group[0]
        begin = first["start"]
        if not start <= history.iso(begin)[:10] <= stop:
            continue
        high = "HIGH" in event
        reports = [r for r in observations[first["station"]] if begin <= r[0] < first["close"]]
        for m in group:
            for stamp, bid, ask in m["quotes"]:
                if not begin < stamp < min(m["settled"], m["close"]):
                    raise ValueError("Timestamp violation")
                seen = [r for r in reports if r[0] + lag <= stamp]
                if not seen or stamp - seen[-1][0] > 5400:
                    continue
                obs, current, dew = seen[-1]
                extreme = (max if high else min)(r[1] for r in seen)
                for name, yes, price, p, baseline in proposals(
                    high,
                    (stamp - begin) // 3600,
                    m["lower"],
                    m["upper"],
                    extreme,
                    current,
                    dew,
                    bid,
                    ask,
                ):
                    result[name].append((stamp, event, price, m["ticker"], obs, yes, p, baseline, m))
    return result


def size(price, probability, equity, reserved, slip):
    fill = price + slip
    if not 0 < fill < 100 or fill / 100 >= probability:
        return
    budget = min(100 * LIMIT, equity // 10 - reserved)
    for n in range(min(20, budget // fill), 0, -1):
        fee = (7 * n * fill * (100 - fill) + 9999) // 10000
        paid = n * fill + fee
        unit = paid / (100 * n)
        if unit < probability and paid <= min(budget, equity * 0.15 * (probability - unit) / (1 - unit)):
            return n, paid, fee


def replay(rows, period, slip=1):
    cash = peak = BANK
    used = fees = cost = draw = 0
    pending = []
    settled = []
    seen = set()

    def settle(until):
        nonlocal cash, used, peak, draw
        while pending and pending[0]["settled"] < until:
            item = pending.pop(0)
            used -= item["cost"]
            cash += item["pnl"]
            peak = max(peak, cash)
            draw = max(draw, 1 - cash / peak)
            settled.append(item)

    for stamp, event, price, ticker, obs, yes, p, base, m in sorted(rows, key=lambda r: r[:4]):
        settle(stamp)
        if event in seen:
            continue
        order = size(price, p, cash, used, slip)
        if not order:
            continue
        n, paid, fee = order
        won = int(yes == m["result"])
        seen.add(event)
        used += paid
        cost += paid
        fees += fee
        pending.append(
            dict(
                ticker=ticker,
                observation=obs,
                at=stamp,
                side="YES" if yes else "NO",
                ask=price,
                qty=n,
                fee=fee,
                cost=paid,
                p=p,
                mid=base,
                settled=m["settled"],
                won=won,
                pnl=n * won * 100 - paid,
            )
        )
        pending.sort(key=lambda t: t["settled"])
    cutoff = {
        "seasonal": "2026-10-20",
        "confirmation": "2026-11-14",
        "discovery": "2026-11-25",
        "validation": "2026-12-10",
        "test": "2026-12-29",
    }[period]
    settle(unix(cutoff + "T00:00:00Z"))
    total = len(settled)

    def brier(field):
        return sum((r["won"] - r[field]) ** 2 for r in settled) / total if total else None

    daily = Counter()
    for r in settled:
        daily[history.iso(r["settled"])[:10]] += r["pnl"]
    return (
        dict(zip(("from", "until"), DAYS[period])),
        dict(
            count=total,
            wins=sum(r["won"] for r in settled),
            pnl=(cash - BANK) / 100,
            cost=cost / 100,
            fees=fees / 100,
            days=len(daily),
            maxDrawdown=draw,
            openCost=used / 100,
            daily={k: v / 100 for k, v in daily.items()},
            brier=brier("p"),
            marketBrier=brier("mid"),
            score=(cash - BANK - used - 0.25 * BANK * draw) / 100,
        ),
        settled,
    )


def run(bundle, period, lag=LAG, slip=1, models=MODELS):
    rows = candidates(bundle, period, lag)
    reports = {}
    logs = {}
    for name in models:
        dates, stats, logs[name] = replay(rows[name], period, slip)
        reports[name] = {**dates, **stats}
    return reports, logs


def select(validation):
    return max(MODELS, key=lambda k: (validation[k]["count"] >= 20, validation[k]["score"]))


def checks(v, t, s):
    return {
        "20 validation trades": v["count"] >= 20,
        "Positive validation score": v["score"] > 0,
        "30 test trades": t["count"] >= 30,
        "Positive test after costs": t["pnl"] > 0 and s["pnl"] > 0,
        "Lower forecast error": t["count"] > 0 and t["brier"] < t["marketBrier"],
    }


def evaluate():
    bundle = json.loads(SOURCE.read_text())
    events = bundle["events"]
    for path in ("history_universe.tsv", "history_prior.tsv", "extension.tsv"):
        old = {line.split("\t")[0] for line in (MANIFEST.parent / path).read_text().splitlines()}
        if old & events.keys():
            raise ValueError("Cohort overlap")
    discovery, _ = run(bundle, "discovery")
    validation, vlog = run(bundle, "validation")
    name = select(validation)
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    lock = dict(winner=name, validation=validation)
    history.save(lock, dist / "weather-lock.json")
    test, tlog = run(bundle, "test", models=[name])
    stress, slog = run(bundle, "test", slip=2, models=[name])
    slow, slowlog = run(bundle, "test", lag=15 * 60, models=[name])
    revised, vslow = run(bundle, "validation", lag=15 * 60, models=[name])
    additional, sslow = run(bundle, "test", lag=15 * 60, slip=2, models=[name])
    slow_gate = checks(revised[name], slow[name], additional[name])
    history.save(
        dict(
            validation=vlog[name],
            test=tlog[name],
            stress=slog[name],
            sensitivity=dict(validation=vslow[name], test=slowlog[name], stress=sslow[name]),
        ),
        dist / "weather-trades.json",
    )
    v, t, s = validation[name], test[name], stress[name]
    gate = checks(v, t, s)
    report = dict(
        name=name,
        source="IEM METAR · Kalshi",
        until="2026-12-27",
        series=len({k.split("-")[0] for k in events}),
        events=len(events),
        contracts=sum(map(len, events.values())),
        observations=len(bundle["observations"]),
        stations=len({r[0] for r in bundle["observations"]}),
        models=len(MODELS),
        discovery=discovery[name],
        validation=v,
        test=t,
        stress=s,
        delay=slow[name],
        passed=all(gate.values()),
        checks=gate,
        limits=[
            "One winter interval. No recorded feed arrival times or order book depth.",
            "Archived station reports may be revised. The Weather Company decides outcomes.",
            "Hourly quotes cannot prove fills. The 15-minute lag is a separate sensitivity check.",
        ],
        validationGrid=validation,
        bankroll=500,
        sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
    )
    report["from"] = "2026-11-14"
    report["sensitivity"] = dict(
        validation=revised[name],
        test=slow[name],
        stress=additional[name],
        passed=all(slow_gate.values()),
        checks=slow_gate,
    )
    report["windows"] = {
        key: sum(a <= history.iso(group[0]["start"])[:10] <= b for group in events.values())
        for key, (a, b) in DAYS.items() if key != "seasonal"
        if key != "confirmation"
    }
    history.save(report, OUTPUT)
    print(name, gate, t["count"], t["pnl"], s["pnl"], slow[name]["pnl"])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    if parser.parse_args().download:
        download()
    evaluate()
