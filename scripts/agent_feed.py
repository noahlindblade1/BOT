"""Read a live public weather and mark snapshot for the three local paper accounts.

The JSON request accepts "open" and its subset "target" as arrays of tickers.
Set "exitsOnly" to true for a fast, bid-only check. All prices are
whole cents, probabilities are fractions and timestamps are UTC Unix seconds.
This worker never opens the independent forward-study journal or sends orders.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import json
import re
import sys
import time
from urllib.error import HTTPError

if __package__:
    from . import forward as f
else:
    import forward as f


def supported(ticker):
    return (isinstance(ticker, str) and ticker.split("-")[0] in f.STATIONS
            and re.fullmatch(r"KXLOWT[A-Z]+-[0-9]{2}[A-Z]{3}[0-9]{2}-B-?[0-9]{1,3}\.5", ticker))


def portfolio(tickers, fetch, clock):
    """Check held markets even outside the station decision window."""
    marks, settled, errors = {}, {}, []
    held = sorted(set(tickers))
    for i in range(0, len(held), 40):
        pending = set(held[i:i + 40])
        for path in ("markets", "historical/markets"):
            if not pending:
                break
            try:
                data, at = fetch(path, tickers=",".join(sorted(pending)), limit=100)
                if not 0 <= clock() - at <= 25:
                    raise ValueError("Quote clock")
                found = {}
                for row in data["markets"]:
                    ticker = row["ticker"]
                    if ticker in pending:
                        if ticker in found:
                            raise ValueError("Duplicate market")
                        found[ticker] = row
                for ticker, row in found.items():
                    pending.remove(ticker)
                    if (row.get("event_ticker") != ticker.split("-B", 1)[0]
                            or row.get("market_type") != "binary"
                            or Decimal(str(row["notional_value_dollars"])) != 1):
                        errors.append("Held market terms require review")
                        continue
                    if row["status"] == "finalized":
                        win = int(row.get("result") == "yes")
                        if (row.get("result") not in ("yes", "no")
                                or not 0 < f.w.unix(row["settlement_ts"]) <= at
                                or Decimal(str(row.get("settlement_value_dollars", win))) != win):
                            errors.append("Settlement requires review")
                            continue
                        settled[ticker] = win
                    elif (row["status"] == "active" and not row.get("result")
                          and not row.get("is_provisional") and at < f.w.unix(row["close_time"])
                          and Decimal(str(row.get("yes_bid_size_fp", 0))) >= 1):
                        try:
                            marks[ticker] = f.point(row["yes_bid_dollars"])
                        except (ValueError, ArithmeticError):
                            pass  # No whole-cent bid. Leave cost basis unchanged.
            except Exception as exc:
                errors.append("Portfolio refresh deferred (" + type(exc).__name__ + ")")
                break
        else:
            if pending:
                errors.append("Held market unavailable")
    return marks, settled, errors


def bracket(market, key, station, at):
    """Use strike bounds, never bid/ask data, to label a listing."""
    terms = market["rules_primary"]
    close = f.w.unix(market["close_time"])
    if (market["event_ticker"] != key or market["status"] != "active"
            or market.get("result") or market.get("is_provisional") or market.get("mve_selected_legs")
            or market["market_type"] != "binary" or Decimal(str(market["notional_value_dollars"])) != 1
            or not f.w.unix(market["open_time"]) <= at < close
            or "CLI" + station not in terms or "The Weather Company" not in terms
            or "minimum temperature" not in terms.lower()):
        return
    lo, hi = market.get("floor_strike"), market.get("cap_strike")
    kind = market["strike_type"]
    if kind == "between" and int(lo) == lo and hi == lo + 1:
        suffix, label = f"B{(lo + hi) / 2:.1f}", f"{int(lo)}–{int(hi)}°F"
    elif kind == "less" and int(hi) == hi:
        suffix, label = f"T{int(hi)}", f"≤ {int(hi) - 1}°F"
    elif kind == "greater" and int(lo) == lo:
        suffix, label = f"T{int(lo)}", f"≥ {int(lo) + 1}°F"
    else:
        return
    if market["ticker"] == key + "-" + suffix:
        return close, dict(ticker=market["ticker"], label=label)


def listings(slot, fetch=f.get):
    """One optional metadata request for two local standard dates, even before 10 AM."""
    wanted = {}
    for series, station in f.STATIONS.items():
        for offset in (0, f.DAY):
            day = datetime.fromtimestamp(slot + offset - 3600 * f.OFFSETS[station], timezone.utc)
            key = f"{series}-{day.year % 100:02d}{f.MONTHS[day.month - 1]}{day.day:02d}"
            wanted[key] = series, station, day.date().isoformat()
    data, at = fetch("events", tickers=",".join(wanted), with_nested_markets="true", limit=100)
    output = {}
    for event in data["events"]:
        key = event.get("event_ticker")
        if key not in wanted or not event.get("mutually_exclusive"):
            continue
        series, station, date = wanted[key]
        if event.get("series_ticker") != series:
            continue
        contracts = {}
        for market in event.get("markets") or []:
            try:
                item = bracket(market, key, station, at)
                if item:
                    contracts[item[1]["ticker"]] = item
            except (AttributeError, ArithmeticError, KeyError, TypeError, ValueError):
                continue
        if contracts:
            title = " ".join(str(event.get("title") or f"{station} daily low").split())[:120]
            close = min(t for t, _ in contracts.values())
            output.setdefault(series, []).append(dict(event=key, date=date, title=title, close=close,
                                                       contracts=[c for _, c in contracts.values()]))
            del wanted[key]
    for group in output.values():
        group.sort(key=lambda e: e["date"])
    return output


def exit_get(path, **params):
    """Use the server date so cached time counts against the 15-second budget."""
    url = f.API + path + "?" + f.urlencode(params, safe=",", doseq=True)
    request = f.Request(url, headers={"User-Agent": "MarketLab/1.0 (public weather research)",
                                      "Cache-Control": "no-cache"})
    with f.urlopen(request, timeout=6) as response:
        stamp = int(f.parsedate_to_datetime(response.headers["Date"]).timestamp())
        return json.load(response), stamp


def exit_bid(market, book, at, now):
    ticker = market["ticker"]
    if (book["ticker"] != ticker or market["event_ticker"] != ticker.split("-B", 1)[0]
            or market["status"] != "active" or market.get("result") or market.get("settlement_ts")
            or market.get("is_provisional") or market.get("mve_selected_legs")
            or market["market_type"] != "binary" or Decimal(str(market["notional_value_dollars"])) != 1
            or not f.w.unix(market["open_time"]) <= at <= now < f.w.unix(market["close_time"])):
        return
    levels = book["orderbook_fp"]
    bids = [(f.point(p), int(Decimal(q))) for p, q in levels["yes_dollars"]]
    if not bids or len(set(p for p, q in bids)) != len(bids):
        return
    bid, depth = max(bids)
    ask = 100 - max((f.point(p) for p, _ in levels.get("no_dollars") or []), default=0)
    size = min(depth, int(Decimal(str(market["yes_bid_size_fp"]))))
    if bid < ask and bid == f.point(market["yes_bid_dollars"]) and size > 0:
        return dict(bid=bid, size=size, at=at)


def exits(tickers, fetch, clock):
    """One concurrent round trip per batch. Missing or stale quotes never fill."""
    fetch = exit_get if fetch is f.get else fetch
    tickers = sorted(set(tickers))
    books, closes, errors = {}, {}, []
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(0, len(tickers), 40):
            batch = tickers[i:i + 40]
            status = pool.submit(fetch, "markets", tickers=",".join(batch), status="open", limit=len(batch))
            depth = pool.submit(fetch, "markets/orderbooks", tickers=batch)
            try:
                markets, seen = status.result()
                orderbooks, read_at = depth.result()
                now = clock()
                at = min(seen, read_at)
                if not now - 15 <= at <= max(seen, read_at) <= now:
                    raise ValueError("Stale exit check")
                rows = {m["ticker"]: m for m in markets["markets"]}
                levels = {b["ticker"]: b for b in orderbooks["orderbooks"]}
                if len(rows) != len(markets["markets"]) or len(levels) != len(orderbooks["orderbooks"]):
                    raise ValueError("Duplicate exit quote")
                for ticker in batch:
                    if ticker not in rows or ticker not in levels:
                        continue
                    try:
                        quote = exit_bid(rows[ticker], levels[ticker], at, now)
                        if quote:
                            books[ticker] = quote
                            closes[ticker] = f.w.unix(rows[ticker]["close_time"])
                    except (AttributeError, ArithmeticError, KeyError, TypeError, ValueError):
                        continue
            except Exception as exc:
                errors.append("Bid check unavailable (" + type(exc).__name__ + ")")
    now = clock()
    if errors:
        books.clear()  # Never trade a partially failed exit batch.
    return dict(asOf=now, exitBooks={k: q for k, q in books.items() if 0 <= now - q["at"] <= 15
                                    and now < closes[k]},
                errors=errors)


def retry_get(path, **params):
    for attempt in range(2):
        try:
            return f.get(path, **params)
        except HTTPError as exc:
            delay = exc.headers.get("Retry-After", "2")
            if attempt or exc.code not in (408, 429, 500, 502, 503, 504) or not delay.isdigit() or int(delay) > 5:
                raise
            time.sleep(max(1, int(delay)))
        except (OSError, ValueError):
            if attempt:
                raise
            time.sleep(.7)


def read(request, fetch=f.get, clock=f.CLOCK):
    tickers = request.get("open", []) if isinstance(request, dict) else None
    if (not isinstance(tickers, list) or len(tickers) > 1000
            or any(not supported(t) for t in tickers)):
        raise ValueError("Invalid weather positions")
    target = request.get("target", [])
    if (not isinstance(target, list) or len(target) > 1000 or any(not supported(t) for t in target)
            or not set(target).issubset(tickers) or type(request.get("exitsOnly", False)) is not bool):
        raise ValueError("Invalid exit targets")
    if request.get("exitsOnly"):
        return exits(target, fetch, clock)
    network = fetch is f.get
    load = retry_get if network else fetch
    if not network:
        marks, settled, errors = portfolio(tickers, load, clock)
    slot = clock()
    if request.get("marksOnly"):
        markets = {}
        snap = dict(confirmed=[], errors=["Signal collection timed out"], eligible=[], quotes=[])
    else:
        with ThreadPoolExecutor(max_workers=1) as pool:
            mapping = pool.submit(listings, slot, load)
            snap = f.snapshot(slot, load)
            if network and snap.get("errors"):
                # Public state must not include local OS, file path or proxy error details.
                snap["errors"] = ["Weather signal unavailable (" +
                                  (match.group(1) if (match := re.match(r"Feed unavailable: ([A-Za-z]{1,48})", str(error))) else "refresh") + ")"
                                  for error in snap["errors"]]
            try:
                markets = mapping.result()
            except Exception:
                markets = {}
    if network:
        marks, settled, errors = portfolio(tickers, load, clock)
    mark_errors = list(errors)
    result = exits(set(target) - set(settled), fetch, clock)
    now = result["asOf"]
    quotes = []
    for ticker, book in result["exitBooks"].items():
        marks[ticker] = book["bid"]
    errors += snap["errors"]
    for q in snap["confirmed"]:
        if (errors or q["ticker"] in settled or not supported(q["ticker"])
                or not slot <= snap["weatherAt"] <= q["quoteAt"] <= q["bookAt"] <= now < q["close"]
                or now - q["quoteAt"] > 30 or now - q["observed"] > 5400
                or q["observed"] + f.WEATHER_LAG > slot or q["receipt"] > slot
                or q["event"] not in f.schedule(now)):
            continue
        ticker = q["ticker"]
        bid = result["exitBooks"].get(ticker)
        if bid and bid["bid"] != q["bid"]:
            continue  # The previously confirmed entry quote moved during the exit check.
        marks[ticker] = q["bid"]
        title = f"{q['station']} daily low · {q['lower']} to {q['upper']}°F"
        reason = (f"Station low {q['low']:.1f}°F, up {q['current'] - q['low']:.1f}°F "
                  f"to {q['current']:.1f}°F. Both prices confirmed.")
        quotes.append(dict(ticker=ticker, event=q["event"], title=title, ask=q["ask"],
                           bid=q["bid"], size=min(q["depth"], q["bookDepth"]), close=q["close"],
                           at=q["bookAt"], observed=q["observed"], p=q["p"], reason=reason))
    return dict(asOf=now, stations=len(snap["eligible"]), books=len(snap["quotes"]), quotes=quotes,
                exitErrors=result["errors"], markErrors=mark_errors, signalErrors=snap["errors"],
                marks=marks, settled=settled, errors=errors, markets=markets, exitBooks=result["exitBooks"])


if __name__ == "__main__":
    request = {}
    try:
        raw = "" if sys.stdin.isatty() else sys.stdin.read(65537).strip()
        if len(raw) > 65536:
            raise ValueError("Request too large")
        request = json.loads(raw or "{}")
        report = read(request)
    except Exception as exc:
        report = dict(asOf=f.CLOCK(), exitBooks={}, errors=["Refresh blocked (" + type(exc).__name__ + ")"])
        if not isinstance(request, dict) or request.get("exitsOnly") is not True:
            report.update(stations=0, books=0, quotes=[], marks={}, settled={}, markets={})
    print(json.dumps(report, allow_nan=False, separators=(",", ":")))
