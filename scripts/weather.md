# Weather research

The test asks whether a daily temperature contract is underpriced after the station has already reached that range and warmed up. Prices, reported temperatures and final settlements come from different records. The independent data are **station observations**. The separate satellite viewer and insider filings supply no backtest inputs.

## Strategy

Buy YES on a low-temperature bracket only from 10 AM local standard time onward. The day's lowest reported temperature must have reached the bracket, allowing a quarter degree Fahrenheit for conversion. The latest report must be at least 1.5°F warmer. The YES ask must be 53–95¢ and the two-sided spread must be positive and at most 6¢. These conditions leave open the possibility that the minimum drops again before the day ends. The tested probability is the midpoint plus 6.4 percentage points, capped at 98.5%. This is a research assumption. It has no independent calibration guarantee.

A $500 account buys whole contracts with 15% Kelly based on the estimated probability and the all-in unit price. Each order costs at most $5, holds at most 20 shares and keeps total outstanding cost within 10% of current settled equity at entry. The replay adds 1¢ per contract and charges 0.07 times quantity times price times one minus price, rounded up to cents per order. The stress replay starts at $500 and recalculates every decision at 2¢ slippage. This changes both quantity and eligibility.

## Separate events and time splits

The first manifest covers 9,996 contracts from 1,666 Kalshi events across 38 daily low and high series. Its event IDs are disjoint from the original histories and the earlier archive extension. The dates overlap with other experiments, so weather systems may still be correlated. A total of 7,325 contracts had at least one usable intraday two-sided quote. The sample has 87,260 eligible hourly quote observations and 30,192 precise station records across 24 stations, including buffer days.

| Local outcome dates, 2026 | Events | Use |
| --- | ---: | --- |
| Nov 14–23 | 378 | Develop hypotheses and inspect pricing |
| Nov 25–Dec 8 | 532 | Compare ten rules with the seven-minute lag |
| Dec 10–27 | 680 | Replay the selected rule at two costs |
| Nov 24 and Dec 9 | 76 | Gaps between samples |

The experiment checked observed limit crossings, evening cooling, temperature bracket persistence, avoiding distant brackets and a dew-point constraint. It ranks configurations with 20 or more validation settlements first. It then maximizes settled profit less remaining open cost and a quarter of peak drawdown as a fraction of initial capital times $500. The program writes the selected settings before evaluating later trades. The dates were fixed by local event day. A settlement only funds entries strictly later than that timestamp. Validation excludes settlements at and after December 10 at 00:00 UTC. The final test uses a December 29 at 00:00 UTC cutoff. Daily P&L is grouped by UTC settlement date and can fall after the event date.

## Results and sensitivity

| Run | Trades | Wins | P&L | Brier error | Midpoint error |
| --- | ---: | ---: | ---: | ---: | ---: |
| 7 min, validation | 29 | 26 | +$4.29 | 0.08284 | 0.08665 |
| 7 min, test | 47 | 38 | +$1.40 | 0.14292 | 0.14341 |
| 7 min, test at 2¢ | 45 | 37 | −$0.06 | 0.13933 | 0.13961 |
| 15 min, validation | 29 | 26 | +$4.34 | 0.08284 | 0.08669 |
| 15 min, test | 47 | 38 | +$3.72 | 0.14539 | 0.14684 |
| 15 min, test at 2¢ | 44 | 36 | +$0.88 | 0.14402 | 0.14459 |

The 7-minute result missed the stress threshold. The 15-minute sensitivity met all five numerical checks on the same dates. Its strongest UTC settlement day contributed $7.09. Holding the other fills fixed and removing that day gives **−$3.37**. Brier error is the mean squared probability error on filled contracts only. A lower error is better. None of the checks correct for repeated research or establish statistical significance.

The [separate historical protocol](weather-confirm.md) fixes the 15-minute variant before assessing earlier events. It reuses the 15-minute validation result. The archived sample and December test stay separate. See the confirmation section in [the results](../docs/weather.json).

## Separate archive results

The frozen 15-minute rule failed at least one numerical check on the October 19–November 12 comparison. Its validation numbers still come from November 25–December 8. This is an additional test of the same rule on different events. It does not extend the later portfolio's equity curve.

The 24 stations supplied 17,032 precise reports including buffer days. From 3,600 listed markets across 600 city-days, the station filter identified 374 contracts in 373 events. Of the 374 queried contracts, 372 had a two-sided quote during the local day. Weather eligibility alone does not guarantee an executable quote when the other entry criteria hold.

| Archive replay | Settled | Wins | Staked | Fees | Profit | Brier error | Midpoint error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1¢ slippage | 93 | 83 | $419.82 | $3.22 | +$2.18 | 0.09184 | 0.09088 |
| 2¢ slippage | 91 | 82 | $406.45 | $2.71 | −$8.45 | 0.08669 | 0.08624 |

The base replay used 25 UTC settlement days. Removing the single strongest day while holding every other fill fixed gives −$1.17. These dates overlap the October–November calendar used for a different study, with no overlapping events. Seasonal changes, nearby stations, revised observations and unrecorded quote sizes limit generalization.

## Data and limitations

- The [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/request/download.phtml) supplies hourly and special METAR reports in UTC. The loader reads the [T group](https://www.weather.gov/lot/weather_observations_faq), converting signed tenths Celsius to Fahrenheit, and rejects reports flagged COR. If the latest eligible observation is over 90 minutes old, the model skips the decision. Observation times are available, but actual historical receipt times are unknown. The lag is assumed, and later revisions can persist.
- [Kalshi hourly candles](https://docs.kalshi.com/api-reference/market/batch-get-market-candlesticks) supply quoted bids and asks at the close of the interval. The observation window runs from standard-time midnight to the earlier of the market close and next standard-time midnight. The day boundary can differ from the settlement provider's daylight convention. Kalshi's [weather rules](https://help.kalshi.com/en/articles/13823837-weather-markets) make the settlement source important. Each selected contract named The Weather Company, as in this [Chicago example](https://kalshi.com/markets/kxlowtchi/lowest-temperature-chicago/kxlowtchi-26dec27). The simulation uses Kalshi's binary results. The running METAR minimum can differ from the official result.
- We selected US daily low series and additional daily highs outside the prior manifests. We excluded two San Diego event groups without binary settlement and Orlando, where the station feed lacked usable T groups. Only completed series in the fixed manifest are included. The [fee formula](https://kalshi.com/docs/kalshi-fee-schedule.pdf) assumes multiplier one. Depth, latency, contract-specific changes and taxes are unknown. Reserved cost stays at par until settlement. Drawdown excludes interim marking.
- The TSV files list event, station and contract suffixes. A star in the confirmation manifest marks a weather-eligible archive request. Eligibility only saves requests. The time of each proposed order must independently pass all observed conditions. The private ledgers store times in Unix seconds and individual fill prices, fees, cost and profit in integer cents. Dashboard summaries use dollars.

## Rebuild

Python 3.10 or newer with the standard library is sufficient. Remove both download flags when the two private samples are already present. Run in order because the first command rebuilds the base report and the second appends the separate archive check. When the initial exchange data move into the archive, recreating the first sample can require hours of per-contract requests. Later corrections can change samples.

```sh
python3 scripts/weather.py --download
python3 scripts/weather_confirm.py --download
python3 -m unittest discover -s tests -p 'test_weather.py'
```
