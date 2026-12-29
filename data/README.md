# Historical backtest sample

Run `python scripts/history.py` from the project root using Python 3.10 or newer. It reads public Kalshi REST data and creates `data/history.json`. Use `--out data/comparison.json` to rebuild separately. The script uses only Python's standard library. A full rebuild can take several minutes while the batch API covers the sample. When the markets move to Kalshi's archive, per-contract candle requests can take over an hour. Rebuilding the fixed window will not advance its dates.

Keep the downloaded data local. Review [Kalshi's API terms](https://docs.kalshi.com/welcome) before sharing market data.

## Sample and coverage

The sample runs from November 24, 2026 at 00:00 UTC through December 29 at 12:00 UTC. The source was Kalshi's public API on December 29, 2026. The snapshot includes 73 series. The first eligible quote was November 24 at 01:00 UTC. The last observed settlement was December 29 at 05:02 UTC.

| Category | Quoted contracts | Events | Contracts at first event quote |
| --- | ---: | ---: | ---: |
| Climate and Weather | 1,746 | 330 | 1,726 |
| Commodities | 1,125 | 116 | 911 |
| Crypto | 194 | 86 | 193 |
| Economics | 576 | 112 | 522 |
| Elections | 1 | 1 | 1 |
| Entertainment | 765 | 86 | 506 |
| Financials | 654 | 133 | 558 |
| Politics | 473 | 64 | 443 |
| Science and Technology | 139 | 21 | 130 |
| **Total** | **5,673** | **949** | **4,990** |

The sample is a retrospective selection across categories. It covers 8,279 candidate binary contracts in 973 events. A total of 2,606 contracts had no qualifying quote. Another 683 had their first eligible quote later than the first timestamp for their event. The replay groups simultaneous siblings and considers the first timestamp only.

The original snapshot has SHA-256 `594af09baff5fe50a520865878b631a8cef3343534f96280cd4d11cae035866c`. A later data correction may change this value.

## Earlier comparison period

Run `python scripts/history.py --prior` to create a separate `data/prior.json` from `scripts/history_prior.tsv`. The comparison period covers November 14–23, 2026 UTC. It draws on recurring series from the main sample with the same eligibility and quote rules. The earlier window contains 1,083 eligible contracts across 186 events, 34 series and eight categories. Of 1,613 candidates, 530 lacked an eligible quote. A total of 941 contracts were quoted at their event's first eligible timestamp.

No event IDs overlap. Every prior settlement precedes the main sample's first entry. This additional window was selected after reviewing the main backtest. Use it as a retrospective robustness check. An independent forward evaluation would require fixing the model before subsequent trading dates.

The earlier snapshot has SHA-256 `351a3f3343fcd6a38571c21efa838f9fcdd0f834e773a444103cbe2c830dad81`.

## How the selection works

1. The event pool combines a selection of recent public series and a sample of settled event listings. The collector considered $1 binary contracts with a finalized YES or NO result, opened on or after the window start, with expected expiration and actual settlement no later than the cutoff. Requiring expected expiration within the window limits early-resolved contracts from events scheduled years later.
2. The fixed manifest in `scripts/history_universe.tsv` stores the event ID, series ID, category, mutually exclusive flag and comma-separated contract suffixes. It contains no quotes or outcomes. For large events the sample takes at most 12 eligible tickers, ranked by SHA-256 of the ticker to avoid choosing by volume or P&L. The manifest fixes the exact sample when the exchange changes its pagination.
3. The collector reads hourly candle closes in chronological order. It selects the first two-sided quote after listing, within 48 hours, strictly before both trading close and settlement. Both sides must be priced strictly between $0 and $1 and the bid must be below the ask. A candle can represent less than an hour of activity if the contract opened partway through the hour.
4. The YES ask is the closing YES ask. The NO ask is $1 minus the closing YES bid. All times are UTC. The final binary result and actual settlement timestamp are stored separately from the quote. The replay may learn from the result only once the contract has settled.
5. The replay uses a standard taker-fee assumption of `0.07 × quantity × price × (1 − price)` with conservative cent rounding. Historical contract-specific discounts, fee waivers or changes could affect results.

## Limits

This is one exchange and a five-week period. Contracts must already be settled and have an eligible quote, which can introduce selection bias. The event pool is a convenience sample. Weather has substantial weight, and one election event provides no useful estimate for that category. Related events, overlapping thresholds and economic releases can be correlated.

Hourly closes do not establish quote depth, queue priority, fill probability, latency or synchronized multi-leg execution. Price differences from this sample should be treated as screening results. Exact historical order-book reconstruction and live performance require additional data.

## Primary sources

- [Kalshi event metadata](https://docs.kalshi.com/api-reference/events/get-events)
- [Kalshi current market records](https://docs.kalshi.com/api-reference/market/get-markets) and [archived market records](https://docs.kalshi.com/api-reference/historical/get-historical-markets)
- [Batched market candles](https://docs.kalshi.com/api-reference/market/batch-get-market-candlesticks) and [archived market candles](https://docs.kalshi.com/api-reference/historical/get-historical-market-candlesticks)
- [Fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf)
