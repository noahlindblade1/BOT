# Prospective paper study

This experiment follows the [fixed 15-minute weather rule](weather-confirm.md) using newly retrieved station reports and order books. It records hypothetical orders only. It has no credentials or exchange write capability. Historical profitability was fragile under higher costs. Keep this study separate from any actual trading account.

## Run locally

From the extracted repository with Python 3.10 or newer, run the following command and keep the machine awake, online and the terminal open.

```sh
python3 scripts/forward.py --loop
```

On Windows, use `py -3 scripts/forward.py --loop`. Ctrl+C stops the process. Restart the same command in the same folder to resume the saved experiment. Running without `--loop` takes a single snapshot, checks any outstanding positions and exits. The first launch fixes the dates and takes a warm-up snapshot. No recurring job is installed. The local dashboard reads the summary when running. GitHub Pages cannot run the collector.

The loop targets one second past each UTC hour. It accepts new entries only in the first 120 seconds and at most once per hour. A manual run outside that window can collect current observations but cannot add orders. Calls within 60 seconds reuse the last summary. Missing hours stay missing. No candles or old quotes are backfilled into the study.

## Frozen 60-day schedule

Day 1 is the calendar date after the first launch in UTC. Each market is assigned by its own station's standard-time date.

| Days | Use |
| --- | --- |
| 1–21 | Validation at 1¢ slippage |
| 22–23 | Settlement gap with no new positions |
| 24–60 | Independent standard and stress accounts at 1¢ and 2¢ slippage |
| After day 60 | Settlement only until positions close |

Each of the three paper accounts starts with $500. The model, prefilters, forecast and stakes are fixed throughout. Validation does not reselect or tune the strategy. Orders reserve actual simulated cost. Only newly observed final settlements fund subsequent entries. The UTC date of first recognition controls daily profit, and the exchange settlement time is saved separately. Missing, provisional or disputed outcomes stay open. Nonbinary outcomes require review and block a final verdict.

The verdict is pending until the last station's window ends and every position settles. It requires all of the following.

- At least 20 completed validation positions.
- Positive validation profit after subtracting outstanding cost and a quarter of the peak drawdown fraction times $500.
- At least 30 completed standard test positions.
- Positive realized test profit in both accounts.
- Lower mean squared forecast error than the midpoint on the standard account's filled positions.
- An additional data-quality condition of at least 80% of the expected station hours in each period. Each of 24 stations has 14 possible hours per market date, 10 through 23 standard time. Coverage counts station-hours with recent eligible observations and active bracket listings, regardless of whether a quote qualified for entry.

A failure stays recorded. The horizon does not extend to search for a better result. A pass is a screening outcome, with no automatic promotion to live orders or evidence of a guaranteed return.

## Execution assumptions

The collector uses the [NOAA Aviation Weather Center](https://aviationweather.gov/data/api/) for the previous 26 hours of reports, matching the 24 low-temperature series in the original manifest. It retains precise T groups, excluding flagged corrections, and records the report time, NOAA receipt time and fetch time. Only observations at least 15 minutes old, received by the hour, are used. The newest eligible temperature must be no more than 90 minutes old. The daily minimum must be in the bracket with 0.25°F tolerance, and the current temperature must have risen at least 1.5°F.

The [Kalshi events](https://docs.kalshi.com/api-reference/events/get-events) request follows the weather fetch. The event and station must match, the source must be The Weather Company and the listed fee model must be standard quadratic with multiplier one. The model requires a 53–95¢ YES ask, a positive two-sided spread no larger than 6¢, and the historical rule's 6.4 percentage point probability adjustment capped at 98.5%. It rechecks the best prices on both sides against a separate [order book](https://docs.kalshi.com/api-reference/market/get-multiple-market-orderbooks). An unchanged ask and bid plus enough displayed YES ask depth for the entire hypothetical order are required at both observations. The second observation must arrive within 30 seconds of the first. A changed price, thin book or late response skips the fill. A later hourly opportunity can still qualify. There is one position per event per account.

Sizing uses 15% Kelly, a $5 per-position limit, 20 shares per order and at most 10% open exposure at entry. The quadratic 7% fee is rounded upward to the cent. Each account recomputes sizes and costs separately. Simulated fills can differ from real execution because displayed depth can vanish, data providers cache results, other orders compete for priority, and reported temperatures can be revised.

## Files

- `private/forward-state.json` holds fixed dates, coverage, open and settled positions. Entry prices, fees, costs and payouts use integer cents. Times are Unix seconds.
- `private/forward-summary.json` is the dashboard input. Monetary amounts use dollars. A signal is only a qualifying quote. It can be skipped for timing, depth, repeat exposure or insufficient capital.
- `private/forward-YYYY-MM-DD.json` records daily observations, extracted quotes, second checks and feed errors. Store this material locally.
- `private/forward.lock` prevents simultaneous collectors in the same folder. If a crash leaves a lock behind, check the recorded process ID and verify there is no active collector before removing that lock.

Run `python3 -m unittest discover -s tests -p test_forward.py` for offline tests.
