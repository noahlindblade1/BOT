"""Read-only paper scanner. No keys, orders, account data or cross-venue matching.

Public sources:
https://docs.kalshi.com/api-reference/events/get-events
https://help.kalshi.com/en/articles/13823816-collateral-return
https://kalshi.com/fee-schedule
https://docs.polymarket.us/api-reference/markets/get-market-book
https://docs.polymarket.us/fees

Prices are dollars per contract. "Net" is a modeled floor under standard
settlement if every leg fills. Separate legs are not atomic. The collector
uses the HTTP Date for freshness, not a market's metadata modification time.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal as D, DecimalException, ROUND_CEILING
from email.utils import parsedate_to_datetime
from itertools import combinations
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import time
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

K_API = "https://external-api-read.kalshi.com/trade-api/v2"
P_API = "https://gateway.polymarket.us/v1"
KALSHI, POLY = "Kalshi", "Polymarket US"
K_EVENTS_PER_CATEGORY = 12
P_BOOKS_PER_CATEGORY = 3
# Quick mode scans recent metadata windows alongside general event listings.
K_WINDOWS_HOURS = (0, 24, 48, 168)
K_PAGES_PER_WINDOW = 2
P_MAX_PAGES = 28
PAGE_SIZE = 200
FEE_TYPES = ("quadratic", "quadratic_with_maker_fees")
BAD_DATA = (ValueError, AttributeError, KeyError, IndexError, TypeError, DecimalException, OverflowError)
CENT = D(".01")


def now():
    return datetime.now(timezone.utc)


def stamp(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse(s):
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Missing timezone")
    return dt


def _get(url, **params):
    if params:
        url += "?" + urlencode(params)
    req = Request(url, headers={"User-Agent": "PaperMarketScanner/1.0", "Accept": "application/json",
                                "Accept-Encoding": "gzip"})
    for attempt in range(2):
        try:
            with urlopen(req, timeout=30) as response:
                dt = parsedate_to_datetime(response.headers["Date"])
                if dt.tzinfo is None or not -15 <= (now() - dt).total_seconds() <= 90:
                    raise ValueError("Stale server timestamp")
                if response.headers.get("Content-Encoding") == "gzip":
                    return json.load(gzip.GzipFile(fileobj=response)), stamp(dt)
                return json.load(response), stamp(dt)
        except HTTPError as exc:
            if attempt or exc.code not in (429, 502, 503, 504):
                raise
            retry = exc.headers.get("Retry-After", "2")
            if not retry.isdigit() or int(retry) > 10:
                raise
            time.sleep(max(1, int(retry)))


def _leg(ticker, side, label, price, size):
    price, size = D(str(price)), D(str(size))
    if not (0 < price < 1 and 1 <= size <= 10**15 and price == price.quantize(D(".0001"))):
        return None
    return dict(id=ticker, side=side, label=label, price=float(price), size=int(size))


def _price_set(legs, floor, rate, cap, slip):
    """Fit a whole number of sets under all constraints, including per-leg rounding."""
    prices = [D(str(x["price"])) for x in legs]
    premium = sum(prices)
    reserve = slip * len(legs)
    # The largest quadratic fee in the assumed buy range occurs closest to 50¢.
    peak = [max(p, min(p + slip, D(".5"))) for p in prices]
    fee_per_leg = [rate * p * (1 - p) for p in peak]
    lower_cost = premium + reserve + sum(fee_per_leg)
    upper = min(int(cap / lower_cost), *(x["size"] for x in legs))
    # Fee rounding can change the sign of a small edge. Check all sizes that
    # could still beat the best profitable set under the unrounded cost bound.
    best = None
    for q in range(upper, 0, -1):
        fees = sum((q * f).quantize(CENT, rounding=ROUND_CEILING) for f in fee_per_leg)
        debits = sum(((p + slip) * q).quantize(CENT, rounding=ROUND_CEILING) for p in prices)
        cost = debits + fees
        if cost > cap:
            continue
        net = floor * q - cost
        if best is None or (net > 0 and net > best[0]):
            best = (net, q, fees, cost)
        if lower_cost >= floor or (q - 1) * (floor - lower_cost) <= best[0]:
            break
    if best:
        net, q, fees, cost = best
        # The slippage allowance includes a conservative cent ceiling per debit.
        rounding = cost - fees - (premium + reserve) * q
        return dict(qty=q, premium=float(premium * q), fees=float(fees), rounding=float(rounding),
                    slippage=float(reserve * q + rounding), cost=float(cost), payout=q * floor,
                    net=float(net), fee_rate=float(rate), legs=list(legs))


def _binary(info, yes, no, rate, cap, slip):
    if not yes or not no:
        return None
    # A crossed book on one matching engine is suspect, never a fill signal.
    if D(str(yes["price"])) + D(str(no["price"])) < 1:
        return None
    price = _price_set([yes, no], 1, rate, cap, slip)
    if price:
        return dict(info, **price, kind="binary", id=yes["id"], label=yes["label"],
                    yes=yes["price"], no=no["price"],
                    yes_size=yes["size"], no_size=no["size"], yes_label=yes["label"],
                    no_label=no["label"])


def _basket(info, nos, rate, cap, slip):
    """At most one distinct outcome can win, so k NOs pay at least k−1 dollars."""
    if not 2 <= len(nos) <= 6 or len({x["id"] for x in nos}) != len(nos):
        return None
    best = None
    for k in range(2, len(nos) + 1):
        for legs in combinations(nos, k):
            price = _price_set(legs, k - 1, rate, cap, slip)
            if price and (not best or price["net"] / price["qty"] > best["net"] / best["qty"]):
                best = price
    if best:
        return dict(info, **best, kind="basket", basket_type="exclusive", id=info["event"] + ":NO",
                    yes=None, no=None, yes_size=None, no_size=None, yes_label=None, no_label=None)


_STRIKE = re.compile(r"\b(above|below)\s+\$?(-?\d+(?:\.\d+)?)(?![\d.,])", re.IGNORECASE)


def _threshold_key(m):
    """Require the numeric strike and its rule to agree. Never infer from a title."""
    direction = m.get("strike_type")
    if direction not in ("greater", "less") or m.get("settlement_bounds_type", "default") != "default":
        return None
    field, other, keyword = (("floor_strike", "cap_strike", "above") if direction == "greater" else
                             ("cap_strike", "floor_strike", "below"))
    if m.get(other) is not None or m.get(field) is None:
        return None
    rule = " ".join(m.get("rules_primary", "").split())
    matches = list(_STRIKE.finditer(rule))
    if (len(matches) != 1 or matches[0][1].lower() != keyword
            or not rule.startswith("If ") or not rule.endswith("market resolves to Yes.")
            or re.search(r"\b(not|unless|neither|otherwise|except)\b", rule, re.IGNORECASE)):
        return None
    match = matches[0]
    strike = D(str(m[field]))
    if not strike.is_finite() or D(match[2]) != strike:
        return None
    template = rule[:match.start(2)] + "{strike}" + rule[match.end(2):]
    key = (direction, template, m.get("rules_secondary", ""), m["close_time"],
           m.get("occurrence_datetime"), m.get("expected_expiration_time"),
           m.get("settlement_timer_seconds"), json.dumps(m.get("custom_strike"), sort_keys=True))
    return key, strike


def _directional(info, groups, rate, cap, slip):
    """YES on the easier condition, NO on the harder one. At least one wins."""
    best = None
    for key, contracts in groups.items():
        # A greater-than condition is easier at a lower threshold. A less-than
        # condition is easier at a higher threshold. Compare only distinct strikes.
        ordered = sorted(contracts, key=lambda item:item[0], reverse=key[0] == "less")
        for easy, hard in combinations(ordered, 2):
            yes, no = easy[1], hard[2]
            if not yes or not no or easy[0] == hard[0] or yes["id"] == no["id"]:
                continue
            # Even before fees, sufficiently expensive pairs cannot improve our best.
            if best and 1 - yes["price"] - no["price"] < best["net"] / best["qty"] - 1e-10:
                continue
            price = _price_set([yes, no], 1, rate, cap, slip)
            if price and (not best or price["net"] / price["qty"] > best["net"] / best["qty"]):
                best = dict(price, close=key[3])
    if best:
        return dict(info, **best, kind="basket", basket_type="threshold", id=info["event"] + ":PAIR",
                    yes=None, no=None, yes_size=None, no_size=None, yes_label=None, no_label=None)


def _kalshi_event(e, at, rate, cap, slip):
    event, series = e["event_ticker"], e["series_ticker"]
    if e.get("fee_type_override") not in (None, "", *FEE_TYPES):
        return []
    if e.get("fee_multiplier_override") is not None:
        rate = max(rate, D(".07") * D(str(e["fee_multiplier_override"])))
        if not 0 < rate <= 1:
            return []
    info = dict(venue=KALSHI, series=series, event=event, title=e["title"],
                category=e.get("category") or "Uncategorized", as_of=at)
    rows, nos, closes = [], [], []
    directional = e.get("collateral_return_type") == "DIRECNET" and e.get("mutually_exclusive") is False
    groups = defaultdict(list)
    for m in e["markets"]:
        try:
            if (m["event_ticker"] != event or m["status"] != "active" or m.get("result")
                    or m["market_type"] != "binary" or D(m["notional_value_dollars"]) != 1
                    or not parse(m["open_time"]) <= parse(at) < parse(m["close_time"])
                    or m.get("is_provisional") or m.get("mve_collection_ticker")
                    or m.get("mve_selected_legs")):
                continue
            ticker = m["ticker"]
            label = m.get("yes_sub_title") or m.get("title") or "Yes"
            y, n = D(m["yes_ask_dollars"]), D(m["no_ask_dollars"])
            # The displayed NO ask consumes YES bid depth on the same book.
            if (n + D(m["yes_bid_dollars"]) != 1 or y + n < 1
                    or not 0 <= y <= 1 or not 0 <= n <= 1):
                continue
            yes = _leg(ticker, "YES", label, y, m["yes_ask_size_fp"])
            no = _leg(ticker, "NO", "Not " + label, n, m["yes_bid_size_fp"])
            if no:
                nos.append(no)
                closes.append(m["close_time"])
            title = e["title"]
            if label.casefold() not in ("yes", title.casefold()):
                title += " · " + label
            item = dict(info, close=m["close_time"], title=title, open_time=m["open_time"])
            row = _binary(item, yes, no, rate, cap, slip)
            if row:
                rows.append(row)
            if directional and (strike := _threshold_key(m)):
                groups[strike[0]].append((strike[1], yes, no))
        except BAD_DATA:
            continue
    if nos and e.get("mutually_exclusive") is True and e.get("collateral_return_type") == "MECNET":
        # A subset of mutually exclusive outcomes also has at most one winner.
        # Limit combinatorics to the six cheapest NO asks on large slates.
        selected = sorted(nos, key=lambda leg: leg["price"])[:6]
        basket = _basket(dict(info, close=min(closes)), selected, rate, cap, slip)
        if basket:
            rows.append(basket)
    if groups and (pair := _directional(info, groups, rate, cap, slip)):
        rows.append(pair)
    return rows


def _problem(scope, exc):
    return scope + " " + ("HTTP " + str(exc.code) if isinstance(exc, HTTPError) else type(exc).__name__)


def _balanced(groups, limit, rank, distinct):
    """Choose independently within each category and prefer distinct events or series."""
    result = []
    for category in sorted(groups):
        used, first, rest = set(), [], []
        for item in sorted(groups[category], key=rank):
            key = distinct(item)
            (rest if key in used else first).append(item)
            used.add(key)
        result.extend((first + rest)[:limit])
    return result


def _venue(name, seen, rows, errors, truncated, categories):
    status = ("partial" if seen else "error") if errors else "ok"
    info = dict(venue=name, status=status, seen=seen, truncated=truncated,
                categories=sorted(categories), quoted=sum(r["kind"] == "binary" for r in rows),
                baskets=sum(r["kind"] == "basket" for r in rows),
                error=", ".join(dict.fromkeys(errors)) or None)
    return info, rows


def _k_pages(**params):
    """Cursor traversal. The exchange excludes prebuilt multivariate events here."""
    cursor, past = "", set()
    while True:
        page, at = _get(K_API + "/events", status="open", limit=PAGE_SIZE,
                        **params, **({"cursor": cursor} if cursor else {}))
        yield page["events"], at
        cursor = page.get("cursor")
        if not cursor:
            break
        if cursor in past:
            raise ValueError("Repeated event cursor")
        past.add(cursor)


def _k_discover(series, per_category, errors):
    """Collect recency windows and seek additional categories via the series catalog."""
    events = {}
    def read_window(hours):
        params = {"min_updated_ts": int(now().timestamp()) - hours * 3600} if hours else {}
        found = []
        try:
            for n, (items, _) in enumerate(_k_pages(**params), 1):
                found.extend(items)
                if n >= K_PAGES_PER_WINDOW:
                    break
        except Exception as exc:
            errors.append(_problem("Event discovery", exc))
        return found

    def extra_category(group):
        # Some categories in the catalog have only expired contracts.
        missing = sorted(group, key=lambda e: e.get("last_updated_ts", ""), reverse=True)
        # Always try the most recently updated series. Rotate a second probe
        # so a single inactive series cannot crowd out its category indefinitely.
        if len(missing) > 1:
            index = 1 + (int(now().timestamp()) // 300) % (len(missing) - 1)
            missing = [missing[0], missing[index]]
        for entry in missing:
            try:
                items, _ = next(_k_pages(series_ticker=entry["ticker"]))
                if items:
                    return items
            except Exception as exc:
                errors.append(_problem("Series discovery", exc))
        return []

    with ThreadPoolExecutor(max_workers=3) as pool:
        for items in pool.map(read_window, K_WINDOWS_HOURS):
            events.update((e["event_ticker"], e) for e in items)
        present = {e["category"] for e in events.values()}
        missing = defaultdict(list)
        for entry in series.values():
            if entry.get("category") and entry["category"] not in present:
                missing[entry["category"]].append(entry)
        for items in pool.map(extra_category, missing.values()):
            events.update((e["event_ticker"], e) for e in items)
    groups = defaultdict(list)
    for event in events.values():
        groups[event.get("category") or "Uncategorized"].append(event)
    # New metadata makes it more likely that a market still lies in the model's entry window.
    chosen = _balanced(groups, per_category,
                       lambda e: -parse(e["last_updated_ts"]).timestamp() if e.get("last_updated_ts") else 0,
                       lambda e: e["series_ticker"])
    return [e["event_ticker"] for e in chosen], set(groups)


def _kalshi(cap, slip, full, per_category):
    rows, seen, errors, categories = [], set(), [], set()
    count = 0
    try:
        # Bulk fee metadata prevents one network request for every series.
        catalog, _ = _get(K_API + "/series")
        series = {entry["ticker"]: entry for entry in catalog["series"]}

        def ingest(events, at):
            nonlocal count
            for event in events:
                try:
                    if event["event_ticker"] in seen:
                        continue
                    seen.add(event["event_ticker"])
                    categories.add(event.get("category") or "Uncategorized")
                    count += len(event["markets"])
                    meta = series[event["series_ticker"]]
                    if meta["fee_type"] not in FEE_TYPES:
                        continue
                    rate = D(".07") * max(D("1"), D(str(meta["fee_multiplier"])))
                    if 0 < rate <= 1:
                        rows.extend(_kalshi_event(event, at, rate, cap, slip))
                except BAD_DATA as exc:
                    errors.append(_problem("Market data", exc))
        if full:
            for events, at in _k_pages(with_nested_markets="true"):
                ingest(events, at)
        else:
            tickers, categories = _k_discover(series, per_category, errors)
            def snapshot(start):
                try:
                    return next(_k_pages(with_nested_markets="true", tickers=",".join(tickers[start:start+35])))
                except Exception as exc:
                    errors.append(_problem("Event quotes", exc))
                    return [], None
            with ThreadPoolExecutor(max_workers=3) as pool:
                for events, at in pool.map(snapshot, range(0, len(tickers), 35)):
                    ingest(events, at)
    except Exception as exc:
        errors.append(_problem("Kalshi listings", exc))
    return _venue(KALSHI, count, rows, errors, not full or bool(errors), categories)


def _poly_row(e, m, book, at, cap, slip):
    ticker = m["slug"]
    if (book["marketSlug"] != ticker or book["state"] != "MARKET_STATE_OPEN"
            or not parse(m["startDate"]) <= parse(at) < parse(m["endDate"])
            or D(str(m["minimumTradeQty"])) > 1 or not book["bids"] or not book["offers"]):
        return None
    # The long side is the YES contract. Selling long at its bid buys the short side.
    sides = {s["long"]: s for s in m["marketSides"] if s.get("tradable") is True}
    if (len(m["marketSides"]) != 2 or len(sides) != 2
            or not all(s["marketSideType"] == "MARKET_SIDE_TYPE_INSTRUMENT"
                       and s["identifier"] == ticker for s in sides.values())):
        return None
    asks = sorted(book["offers"], key=lambda x: D(x["px"]["value"]))
    bids = sorted(book["bids"], key=lambda x: D(x["px"]["value"]), reverse=True)
    if D(asks[0]["px"]["value"]) < D(bids[0]["px"]["value"]):
        return None
    # A fractional order at the inside price may be too small for one contract.
    # Use the first level that independently has a whole contract. Credit no
    # price improvement or additional size from smaller orders ahead of it.
    ask = next((x for x in asks if D(x["qty"]) >= 1), None)
    bid = next((x for x in bids if D(x["qty"]) >= 1), None)
    if not ask or not bid or not all(side["px"]["currency"] == "USD" for side in (ask, bid)):
        return None
    yes = _leg(ticker, "YES", sides[True]["description"], ask["px"]["value"], ask["qty"])
    no = _leg(ticker, "NO", sides[False]["description"], 1 - D(bid["px"]["value"]), bid["qty"])
    category = _p_category(e, m)
    title = e.get("title") or m["question"]
    if m.get("title") and m["title"].casefold() != title.casefold():
        title += " · " + m["title"]
    info = dict(venue=POLY, series=e.get("seriesSlug") or e["slug"], event=e["slug"], title=title,
                category=category, as_of=at, close=m["endDate"], open_time=m["startDate"],
                book_changed=book.get("transactTime"),
                skipped_fractional=ask is not asks[0] or bid is not bids[0])
    # Reserve published retail tier 1 or higher. No discounted API fee or promotional rebate.
    rate = max(D(".11"), D(str(m["feeCoefficient"])))
    if not 0 < rate <= 1:
        return None
    return _binary(info, yes, no, rate, cap, slip)


def _p_category(e, m):
    return (e.get("category") or m.get("category") or "Uncategorized").capitalize()


def _poly(cap, slip, full, per_category):
    groups, rows, errors, past = defaultdict(list), [], [], set()
    categories, seen, finished = set(), 0, False

    def page(index):
        try:
            payload, at = _get(P_API + "/events", active="true", closed="false",
                               limit=PAGE_SIZE, offset=index * PAGE_SIZE)
            return payload["events"], at
        except Exception as exc:
            errors.append(_problem("Event listings", exc))
            return None, None

    def read_book(item):
        e, m, _ = item
        try:
            path = P_API + "/markets/" + quote(m["slug"], safe="") + "/book"
            payload, timestamp = _get(path)
            return _poly_row(e, m, payload["marketData"], timestamp, cap, slip)
        except Exception as exc:
            errors.append(_problem("Book", exc))
            return None

    def collect(pool, requests):
        nonlocal seen
        seen += len(requests)
        rows.extend(row for row in pool.map(read_book, requests) if row)

    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            index = 0
            while not finished and (full or index < P_MAX_PAGES):
                before = len(past)
                good = False
                for events, at in pool.map(page, range(index, index + 4)):
                    if events is None:
                        continue
                    good = True
                    for e in events:
                        if e.get("closed") or e.get("archived"):
                            continue
                        for m in e.get("markets", []):
                            try:
                                if (m["slug"] in past or not m.get("active") or m.get("closed")
                                        or m.get("archived") or m.get("status") != "MARKET_STATUS_OPEN"
                                        or len(m.get("marketSides", [])) != 2):
                                    continue
                                past.add(m["slug"])
                                category = _p_category(e, m)
                                categories.add(category)
                                if not parse(m["startDate"]) <= parse(at) < parse(m["endDate"]):
                                    continue
                                sides = m["marketSides"]
                                if not all(s.get("marketSideType") == "MARKET_SIDE_TYPE_INSTRUMENT"
                                           and s.get("identifier") == m["slug"] for s in sides):
                                    continue
                                # Listing prices only rank candidates. Size and final prices
                                # always come from a subsequent order book request.
                                bid, ask = m.get("bestBidQuote"), m.get("bestAskQuote")
                                gap = float(ask["value"]) - float(bid["value"]) if bid and ask else 2
                                if not full and not 0 <= gap < 1:
                                    continue
                                detail = {k:e.get(k) for k in ("slug", "title", "category", "seriesSlug")}
                                groups[category].append((detail, m, gap))
                            except BAD_DATA:
                                continue
                    if len(events) < PAGE_SIZE:
                        finished = True
                        break
                index += 4
                if not good or (not finished and len(past) == before):
                    errors.append("Event pagination stalled")
                    break
                if full:
                    for group in groups.values():
                        for offset in range(0, len(group), 100):
                            collect(pool, group[offset:offset+100])
                    groups.clear()
            if not full:
                chosen = _balanced(groups, per_category + 1, lambda t: t[2], lambda t: t[0]["slug"])
                by_category = defaultdict(list)
                for item in chosen:
                    by_category[_p_category(*item[:2])].append(item)
                collect(pool, [item for batch in by_category.values() for item in batch[:per_category]])
                # Seek one alternative if all selected books in a category were unusable.
                represented = {r["category"] for r in rows}
                collect(pool, [batch[-1] for cat, batch in by_category.items()
                               if cat not in represented and len(batch) > per_category])
    except Exception as exc:
        errors.append(_problem("Polymarket US listings", exc))
    return _venue(POLY, seen, rows, errors, not full or bool(errors), categories)


def scan(stake_cap=10, slip_per_leg=.01, *, full=False,
         kalshi_events_per_category=K_EVENTS_PER_CATEGORY, poly_books_per_category=P_BOOKS_PER_CATEGORY):
    """Scan both venues without category filters. Full mode can take a long time."""
    cap, slip = D(str(stake_cap)), D(str(slip_per_leg))
    if not (0 < cap <= 10000 and 0 <= slip <= 1):
        raise ValueError("Expected 0 < stake_cap <= 10000 and 0 <= slip_per_leg <= 1")
    if min(kalshi_events_per_category, poly_books_per_category) < 1:
        raise ValueError("Category limits must be positive")
    venues, rows = [], []
    with ThreadPoolExecutor(max_workers=2) as pool:
        k = pool.submit(_kalshi, cap, slip, full, kalshi_events_per_category)
        p = pool.submit(_poly, cap, slip, full, poly_books_per_category)
        for task in (k, p):
            venue, collected = task.result()
            venues.append(venue)
            rows.extend(collected)
    rows.sort(key=lambda r: (-r["net"] / r["qty"], r["id"]))
    return dict(as_of=stamp(now()), venues=venues, rows=rows, stake_cap=float(cap),
                slip_per_leg=float(slip), mode="full" if full else "sample",
                kalshi_events_per_category=None if full else kalshi_events_per_category,
                poly_books_per_category=None if full else poly_books_per_category)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="data/scan.json", type=Path)
    parser.add_argument("--stake-cap", default="10")
    parser.add_argument("--slip-per-leg", default="0.01")
    parser.add_argument("--full", action="store_true",
                        help="Follow all listing pages and request every eligible book. Can take hours.")
    parser.add_argument("--kalshi-events-per-category", type=int, default=K_EVENTS_PER_CATEGORY)
    parser.add_argument("--poly-books-per-category", type=int, default=P_BOOKS_PER_CATEGORY)
    args = parser.parse_args()
    result = scan(args.stake_cap, args.slip_per_leg, full=args.full,
                  kalshi_events_per_category=args.kalshi_events_per_category,
                  poly_books_per_category=args.poly_books_per_category)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=args.out.parent, encoding="utf-8", delete=False) as tmp:
        tmp.write(json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n")
    Path(tmp.name).replace(args.out)
    print(result["as_of"], result["venues"])
    print("Positive modeled floors:", sum(r["net"] > 0 for r in result["rows"]))
