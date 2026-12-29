"""Read a live public weather and mark snapshot for the three local paper accounts.

The JSON request is {"open": ["KXLOWTBOS-26DEC30-B30.5"]}. All prices are
whole cents, probabilities are fractions and timestamps are UTC Unix seconds.
This worker never opens the independent forward-study journal or sends orders.
"""
from decimal import Decimal
import json
import re
import sys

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


def read(request, fetch=f.get, clock=f.CLOCK):
    tickers = request.get("open", []) if isinstance(request, dict) else None
    if (not isinstance(tickers, list) or len(tickers) > 1000
            or any(not supported(t) for t in tickers)):
        raise ValueError("Invalid weather positions")
    marks, settled, errors = portfolio(tickers, fetch, clock)
    slot = clock()
    snap = f.snapshot(slot, fetch)
    now = clock()
    quotes = []
    errors += snap["errors"]
    for q in snap["confirmed"]:
        if (errors or q["ticker"] in settled or not supported(q["ticker"])
                or not slot <= snap["weatherAt"] <= q["quoteAt"] <= q["bookAt"] <= now < q["close"]
                or now - q["quoteAt"] > 30 or now - q["observed"] > 5400
                or q["observed"] + f.WEATHER_LAG > slot or q["receipt"] > slot
                or q["event"] not in f.schedule(now)):
            continue
        ticker = q["ticker"]
        marks[ticker] = q["bid"]
        title = f"{q['station']} daily low · {q['lower']} to {q['upper']}°F"
        reason = (f"Station low {q['low']:.1f}°F, up {q['current'] - q['low']:.1f}°F "
                  f"to {q['current']:.1f}°F. Both prices confirmed.")
        quotes.append(dict(ticker=ticker, event=q["event"], title=title, ask=q["ask"],
                           bid=q["bid"], size=min(q["depth"], q["bookDepth"]), close=q["close"],
                           at=q["bookAt"], observed=q["observed"], p=q["p"], reason=reason))
    return dict(asOf=now, stations=len(snap["eligible"]), books=len(snap["quotes"]), quotes=quotes,
                marks=marks, settled=settled, errors=errors)


if __name__ == "__main__":
    try:
        raw = "" if sys.stdin.isatty() else sys.stdin.read(65537).strip()
        if len(raw) > 65536:
            raise ValueError("Request too large")
        report = read(json.loads(raw or "{}"))
    except Exception as exc:
        report = dict(asOf=f.CLOCK(), stations=0, books=0, quotes=[], marks={}, settled={},
                      errors=["Refresh blocked (" + type(exc).__name__ + ")"])
    print(json.dumps(report, allow_nan=False, separators=(",", ":")))
