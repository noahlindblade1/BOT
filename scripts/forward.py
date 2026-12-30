"""Local forward observation study. Public GET requests only. No real orders."""

import argparse
import gzip
from datetime import datetime, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
import json
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

if __package__:
    from . import weather as w
else:
    import weather as w

ROOT = w.ROOT / "private"
STATIONS = {t.split("-")[0]: s for t, s in w.identifiers().items() if t.startswith("KXLOWT")}
OFFSETS = {
    st: h
    for h, group in {
        5: "BOS DCA EWR SDF TTN ATL MIA NYC PHL",
        6: "DFW HOU MSP MSY OKC SAT AUS MDW",
        7: "DEN PHX",
        8: "LAS SAN SEA LAX SFO",
    }.items()
    for st in group.split()
}
if set(STATIONS.values()) != set(OFFSETS) or len(STATIONS) != 24:
    raise ValueError("Unexpected station list")
NAME = "Low inside range"
API = "https://api.elections.kalshi.com/trade-api/v2/"
METAR = "https://aviationweather.gov/api/data/metar"
CLOCK = lambda: int(time.time())
iso = w.history.iso
DAY = 86400
GRACE = 120
WEATHER_LAG = 900
BOOKS = {"validation": 1, "test": 1, "stress": 2}
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def get(path, **params):
    host = METAR if path == "metar" else API + path
    request = Request(
        host + "?" + urlencode(params, safe=",", doseq=True),
        headers={
            "User-Agent": "MarketLab/1.0 (public weather research, github.com/noahlindblade1/BOT)",
            "Cache-Control": "no-cache",
            "Accept-Encoding": "gzip",
        },
    )
    with urlopen(request, timeout=15) as r:
        raw = r.read()
        payload = json.loads(gzip.decompress(raw) if r.headers.get("Content-Encoding") == "gzip" else raw)
        stamp = int(parsedate_to_datetime(r.headers["Date"]).timestamp())
    at = CLOCK()
    if not -2 <= at - stamp <= (600 if path == "metar" else 25):
        raise ValueError("Stale server response")
    return payload, at


def day_start(t):
    return t // DAY * DAY


def schedule(slot):
    rows = {}
    for series, st in STATIONS.items():
        offset = OFFSETS[st] * 3600
        local = slot - offset
        hour = local % DAY // 3600
        if hour < 10:
            continue
        day = datetime.fromtimestamp(local, timezone.utc)
        event = f"{series}-{day.year%100:02d}{MONTHS[day.month-1]}{day.day:02d}"
        rows[event] = (st, day_start(local) + offset, hour)
    return rows


def reports(rows, at, slot):
    out = {}
    for row in rows:
        try:
            station = row["icaoId"][1:]
            obs = int(row["obsTime"])
            receipt = w.unix(row["receiptTime"])
            raw = row["rawOb"]
            value = re.search(r"\bT([01])(\d{3})(?:[01]\d{3})?\b", raw)
            if (
                not value
                or "COR" in raw
                or "K" + station + " " not in raw
                or station not in OFFSETS
                or not obs <= receipt <= min(at, slot)
                or obs + WEATHER_LAG > slot
            ):
                continue
            temp = round(32 + int(value[2]) * 0.18 * (-1 if value[1] == "1" else 1), 2)
            out[station, obs] = (obs, receipt, temp)
        except (TypeError, ValueError, KeyError, AttributeError):
            continue
    return {st: sorted(v for (s, _), v in out.items() if st == s) for st in OFFSETS}


def point(value):
    a = Decimal(str(value)) * 100
    if not a.is_finite() or a != int(a) or not 0 < a < 100:
        raise ValueError("Wrong tick")
    return int(a)


def quote(m, event, st, start, at):
    if (
        m["event_ticker"] != event
        or not m["ticker"].startswith(event + "-")
        or m["status"] != "active"
        or m.get("result")
        or m.get("is_provisional")
        or m.get("mve_selected_legs")
        or m["market_type"] != "binary"
        or Decimal(m["notional_value_dollars"]) != 1
        or m["strike_type"] != "between"
        or "CLI" + st not in m["rules_primary"]
        or "The Weather Company" not in m["rules_primary"]
        or "minimum temperature" not in m["rules_primary"].lower()
        or not w.unix(m["open_time"]) < start <= at < min(start + DAY, w.unix(m["close_time"]))
    ):
        return
    lo, hi = m["floor_strike"], m["cap_strike"]
    if int(lo) != lo or hi != lo + 1:
        return
    b, a = point(m["yes_bid_dollars"]), point(m["yes_ask_dollars"])
    depth = int(Decimal(m["yes_ask_size_fp"]))
    if b >= a or depth < 1 or Decimal(m["yes_bid_size_fp"]) < 1 or point(m["no_ask_dollars"]) + b != 100:
        return
    return dict(
        ticker=m["ticker"],
        event=event,
        station=st,
        day=day_start(start),
        bid=b,
        ask=a,
        depth=depth,
        lower=lo,
        upper=hi,
        quoteAt=at,
        close=w.unix(m["close_time"]),
    )


def signal(q, start, hour, data, slot):
    seen = [r for r in data if start <= r[0] <= slot - WEATHER_LAG and r[1] <= slot]
    if not seen or slot - seen[-1][0] > 5400:
        return
    low = min(t for _, _, t in seen)
    observed, receipt, current = seen[-1]
    for name, yes, price, p, mid in w.proposals(
        False, hour, q["lower"], q["upper"], low, current, None, q["bid"], q["ask"]
    ):
        if name == NAME and yes:
            return dict(q, p=p, mid=mid, observed=observed, receipt=receipt, low=low, current=current)


def verify(q, book, at):
    if book["ticker"] != q["ticker"] or not q["quoteAt"] <= at < min(q["close"], q["quoteAt"] + 30):
        return
    levels = book["orderbook_fp"]
    bid, bsize = max((point(p), int(Decimal(s))) for p, s in levels["yes_dollars"])
    no, depth = max((point(p), int(Decimal(s))) for p, s in levels["no_dollars"])
    if (bid, 100 - no) != (q["bid"], q["ask"]) or min(depth, bsize) < 1:
        return
    return dict(q, bookAt=at, bookDepth=depth)


def snapshot(slot, fetch=get):
    wanted = schedule(slot)
    snap = dict(slot=slot, errors=[], quotes=[], observations={}, eligible=[], signals=[], confirmed=[])
    if not wanted:
        return snap
    try:
        catalog, _ = fetch("series", category="Climate and Weather")
        standard = {
            r["ticker"]
            for r in catalog["series"]
            if r.get("fee_type") == "quadratic" and r.get("fee_multiplier") == 1
        }
        weather, at = fetch(
            "metar", ids=",".join("K" + st for st in sorted(OFFSETS)), hours=26, format="json"
        )
        if len(weather) >= 1000:
            raise ValueError("Truncated observation history")
        snap["weatherAt"] = at
        snap["observations"] = reports(weather, at, slot)
        page, quoted = fetch("events", tickers=",".join(wanted), with_nested_markets="true", limit=100)
        for e in page["events"]:
            key = e["event_ticker"]
            if (
                key not in wanted
                or e["series_ticker"] not in standard
                or e["series_ticker"] != key.split("-")[0]
                or not e.get("mutually_exclusive")
                or e.get("fee_multiplier_override") not in (None, 1)
                or e.get("fee_type_override") not in (None, "quadratic")
            ):
                continue
            st, start, hour = wanted[key]
            seen = [r for r in snap["observations"][st] if start <= r[0]]
            if not seen or slot - seen[-1][0] > 5400:
                continue
            markets = e.get("markets") or []
            if any(m.get("status") == "active" and m.get("strike_type") == "between" for m in markets):
                snap["eligible"].append([day_start(start), key])
            for m in markets:
                try:
                    q = quote(m, key, st, start, quoted)
                    if q:
                        snap["quotes"].append(q)
                        order = signal(q, start, hour, seen, slot)
                        if order:
                            snap["signals"].append(order)
                except (KeyError, TypeError, ValueError, ArithmeticError):
                    continue
        if snap["signals"]:
            refreshed, at = fetch(
                "markets/orderbooks", tickers=sorted({q["ticker"] for q in snap["signals"]})
            )
            books = {r["ticker"]: r for r in refreshed["orderbooks"]}
            for q in snap["signals"]:
                try:
                    order = verify(q, books[q["ticker"]], at)
                    if order:
                        snap["confirmed"].append(order)
                except (KeyError, TypeError, ValueError, ArithmeticError):
                    continue
    except Exception as exc:
        snap["errors"].append("Feed unavailable: " + type(exc).__name__ + " " + str(exc)[:90])
    return snap


def initial(now):
    return dict(
        version=1,
        start=day_start(now) + DAY,
        attempt=0,
        last=now,
        snapshots=0,
        coverage=dict(validation=0, test=0),
        accounts={k: [] for k in BOOKS},
    )


def phase(state, day):
    n = (day - state["start"]) // DAY
    return "validation" if 0 <= n < 21 else "test" if 23 <= n < 60 else None


def stats(rows):
    done = sorted((r for r in rows if "pnl" in r), key=lambda r: r["recognized"])
    equity = peak = w.BANK
    draw = 0
    daily = {}
    for r in done:
        equity += r["pnl"]
        peak = max(peak, equity)
        draw = max(draw, 1 - equity / peak)
        key = iso(r["recognized"])[:10]
        daily[key] = daily.get(key, 0) + r["pnl"]
    cost = sum(r["cost"] for r in rows)
    reserved = sum(r["cost"] for r in rows if "pnl" not in r)

    def brier(key):
        return sum((r[key] - r["won"]) ** 2 for r in done) / len(done) if done else None

    return dict(
        count=len(done),
        wins=sum(r["won"] for r in done),
        pnl=(equity - w.BANK) / 100,
        cost=cost / 100,
        fees=sum(r["fee"] for r in rows) / 100,
        open=len(rows) - len(done),
        openCost=reserved / 100,
        maxDrawdown=draw,
        days=len(daily),
        brier=brier("p"),
        marketBrier=brier("mid"),
        daily={k: a / 100 for k, a in daily.items()},
        score=(equity - w.BANK - reserved - 0.25 * w.BANK * draw) / 100,
        cash=(equity - reserved) / 100,
    )


def book(state, snap, now):
    slot = snap["slot"]
    if (
        slot % 3600
        or not slot <= now < slot + GRACE
        or slot <= state["attempt"]
        or snap["errors"]
        or now < state["last"]
    ):
        return
    state["attempt"] = slot
    for day, event in set(map(tuple, snap["eligible"])):
        part = phase(state, day)
        if part:
            state["coverage"][part] += 1
    for item in sorted(snap["confirmed"], key=lambda q: (q["event"], q["ask"], q["ticker"])):
        part = phase(state, item["day"])
        if not part or not (
            slot <= snap["weatherAt"] <= item["quoteAt"] <= item["bookAt"] <= now < item["close"]
            and now - item["quoteAt"] <= 30
            and item["observed"] + WEATHER_LAG <= slot
            and item["receipt"] <= slot
            and slot - item["observed"] <= 5400
        ):
            continue
        for account in (["validation"] if part == "validation" else ["test", "stress"]):
            rows = state["accounts"][account]
            if any(r["event"] == item["event"] for r in rows):
                continue
            slip = BOOKS[account]
            equity = w.BANK + sum(r.get("pnl", 0) for r in rows)
            reserved = sum(r["cost"] for r in rows if "pnl" not in r)
            order = w.size(item["ask"], item["p"], equity, reserved, slip)
            if not order:
                continue
            n, cost, fee = order
            if n > min(item["depth"], item["bookDepth"]):
                continue
            rows.append(
                dict(
                    item,
                    slot=slot,
                    at=now,
                    weatherAt=snap["weatherAt"],
                    qty=n,
                    cost=cost,
                    fee=fee,
                    slip=slip,
                )
            )


def apply_results(state, market_rows, now):
    by_id = {m["ticker"]: m for m in market_rows}
    for rows in state["accounts"].values():
        for row in rows:
            if "pnl" in row or row["ticker"] not in by_id:
                continue
            m = by_id[row["ticker"]]
            if m.get("status") != "finalized" or m.get("event_ticker") != row["event"]:
                continue
            if m.get("result") not in ("yes", "no"):
                row["review"] = True
                continue
            won = int(m["result"] == "yes")
            when = w.unix(m["settlement_ts"])
            if (
                not row["at"] < when <= now
                or Decimal(str(m.get("settlement_value_dollars", won))) != won
            ):
                row["review"] = True
                continue
            row.pop("review", None)
            row.update(won=won, pnl=100 * row["qty"] * won - row["cost"], settled=when, recognized=now)


def settle(state, fetch=get, clock=CLOCK):
    pending = sorted(
        set(r["ticker"] for rows in state["accounts"].values() for r in rows if "pnl" not in r)
    )
    errors = []
    for idx in range(0, len(pending), 50):
        try:
            missing = set(pending[idx : idx + 50])
            for route in ["markets", "historical/markets"]:
                if not missing:
                    break
                data, seen = fetch(route, tickers=",".join(sorted(missing)), limit=100)
                found = [r for r in data["markets"] if r.get("ticker") in missing]
                if seen > clock():
                    raise ValueError("Future settlement observation")
                apply_results(state, found, seen)
                missing.difference_update(r["ticker"] for r in found)
            if missing:
                errors.append("Missing settlement records")
        except Exception as exc:
            errors.append("Settlement deferred: " + type(exc).__name__)
    return errors


def summary(state, snap, now):
    a = {k: stats(r) for k, r in state["accounts"].items()}
    v, t, s = a["validation"], a["test"], a["stress"]
    start = state["start"]
    elapsed = now - start
    past = elapsed >= 60 * DAY + 8 * 3600
    finished = past and not any(b["open"] for b in a.values())
    counts = state["coverage"]
    coverage = {k: counts[k] / (24 * 14 * days) for k, days in [("validation", 21), ("test", 37)]}
    checks = w.checks(v, t, s)
    checks["80% station hours in both periods"] = min(coverage.values()) >= 0.8
    if not finished:
        checks = {k: None for k in checks}
    passed = all(checks.values()) if finished else None
    status = (
        ("passed" if passed else "failed")
        if finished
        else (
            "settling"
            if past
            else "testing" if elapsed >= 23 * DAY else "validating" if elapsed >= 0 else "waiting"
        )
    )
    errors = list(snap["errors"])
    if any(r.get("review") for rows in state["accounts"].values() for r in rows):
        errors.append("Nonbinary or inconsistent settlement requires review")
    return dict(
        paper=True,
        name=NAME,
        status=status,
        asOf=iso(now),
        start=iso(start)[:10],
        end=iso(start + 59 * DAY)[:10],
        validationEnd=iso(start + 20 * DAY)[:10],
        testStart=iso(start + 23 * DAY)[:10],
        nextScan=iso(now // 3600 * 3600 + 3601) if not finished else None,
        snapshots=state["snapshots"],
        stations=len(snap["eligible"]),
        markets=len(snap["quotes"]),
        signals=len(snap["signals"]),
        errors=errors,
        **a,
        checks=checks,
        coverage=coverage,
        passed=passed,
        bankroll=500,
    )


def save(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf8") as tmp:
        json.dump(data, tmp, separators=(",", ":"), allow_nan=False)
        name = tmp.name
    os.replace(name, path)


def cycle(root=ROOT, fetch=get, clock=CLOCK):
    root.mkdir(parents=True, exist_ok=True)
    path = root / "forward-state.json"
    lock = root / "forward.lock"
    with lock.open("x") as f:
        f.write(str(os.getpid()))
    try:
        now = clock()
        state = json.loads(path.read_text()) if path.exists() else initial(now)
        if state.get("version") != 1 or now < state["last"]:
            raise ValueError("Ledger or clock mismatch")
        if state["snapshots"] and now - state["last"] < 60 and (root / "forward-summary.json").exists():
            return json.loads((root / "forward-summary.json").read_text())
        slot = now // 3600 * 3600
        errors = settle(state, fetch, clock)
        snap = (
            snapshot(slot, fetch)
            if now < state["start"] + 60 * DAY + 8 * 3600
            else dict(
                slot=slot, errors=[], quotes=[], observations={}, eligible=[], signals=[], confirmed=[]
            )
        )
        now = clock()
        snap["errors"].extend(errors)
        attempt = state["attempt"]
        book(state, snap, now)
        snap["asOf"] = iso(now)
        snap["scheduled"] = state["attempt"] != attempt
        state["last"] = now
        state["snapshots"] += 1
        report = summary(state, snap, now)
        journal = root / ("forward-" + iso(slot)[:10] + ".json")
        entries = json.loads(journal.read_text()) if journal.exists() else []
        save(journal, entries + [snap])
        save(path, state)
        save(root / "forward-summary.json", report)
        return report
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loop", action="store_true")
    args = parser.parse_args()
    while True:
        result = cycle()
        print(json.dumps(result, indent=2), flush=True)
        if not args.loop or result["passed"] is not None:
            break
        time.sleep(max(1, w.unix(result["nextScan"]) - time.time()))
