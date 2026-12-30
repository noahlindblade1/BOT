# Target 10% per trade

[Results JSON](../docs/target.json) · [Replay code](target_replay.py) · [Five-minute scanner](windows.md) · [Portfolio limits](team.md)

Target needs an expected settlement payout at least 110% of entry cost, including slippage and fees. A simulated early exit needs proceeds of at least 110% of entry cost after sale costs and a bid deep enough for the full order. Neither condition guarantees a gain.

**No alternative qualified for live signals.** The existing daily-low rule can reach only 5.67% expected return after costs across its allowed quotes and sizes. Target can manage existing positions. The two other portfolios follow separate thresholds. The broad scanner checks conditional Kalshi baskets independently. A watchlist count is never a recommendation.

## Historical results

The two repository manifests supplied 9,892 Kalshi tickers. The replay found 6,756 eligible contracts across 1,135 events in nine categories. The data covers markets opening from November 14, 2026 and settled by noon UTC on December 29, 2026. No Polymarket US fills were assumed.

| Forecast | Dec 5–14 ROI | Dec 15–29 entries | Net 10% exits | Dec 15–29 ROI | Later net |
| --- | ---: | ---: | ---: | ---: | ---: |
| Price bands | No entries | 0 | 0 | No entries | — |
| Category bands | −76.04% | 19 | 8 | −43.29% | −$12.46 |
| Favorite tilt | +7.90% | 57 | 35 | −9.96% | −$44.02 |
| Mean reversion | −41.18% | 38 | 14 | −3.54% | −$2.71 |
| Momentum | −63.85% | 18 | 10 | −8.03% | −$7.06 |

ROI divides total simulated net by cumulative entry costs. It is a return on deployed trade volume. A 10% exit on some contracts can be outweighed by losses on others.

## How to reproduce

Run from the repository root with Python 3.10 or newer.

```sh
python scripts/target_data.py
python scripts/target_replay.py
python -m unittest discover -s tests -p test_target.py
```

Check the download counts before comparing results. The public API can move dated data to archives or stop serving old candles. The downloader caches inputs under `data/cache-target`. The aggregate JSON is checked into the project. Raw candles stay local.

- Read YES bid and ask closes for the first 48 hours. Exclude missing, crossed and expired quotes. The first observed two-sided hour for each event sets its clock. Use only contracts quoting at that time, round against the trader, allow at most 5¢ spread and choose at most one side of one contract per event per model.
- Fit global and category corrections to midpoint deciles using only events settled before December 5 UTC. Each event gets one vote within a cell. Require at least 20 events and shrink by 20 neutral observations. The favorite model raises each side's probability to power 1.7 and renormalizes. The other two models follow or oppose 75% of a one-hour change of at least five points, capped at 15 points.
- Simulate 10 contracts at the ask plus 1¢. Charge a quadratic fee at coefficient 0.07 rounded up per order. Check only subsequent hourly quotes through the observation window. Use the bid less 1¢ and a second fee for a sale. Otherwise use the final binary payout. Stress runs reselect entries at 2¢ slippage and require the exit to persist at the next hourly close.
- Exclude validation events unresolved by December 15. Show both periods for every model. In each period require 50 entries on at least seven distinct days, positive net, a positive first percentile of 4,000 resampled daily totals, and positive stress net with at least 30 stress entries.
- Historical quotes do not reconstruct depth, five-minute timing, actual fills, venue-specific fee changes or taxes. Filtering by known settlements and reusing the manifests introduces selection bias. Day resampling does not eliminate serial dependence or multiple-model bias. Treat the results as exploratory.

## Current catalog coverage

The hosted worker pages through public Kalshi events and Polymarket US markets with no category quota. It skips closed, sports and unclassified listings. Tags and title filters can miss or misclassify markets. If the scan budget expires it resumes from the prior cursor. Moving catalogs can repeat or omit records between pages. The dashboard gives counts per run.

Both venues receive a spread and research screen. Only compatible Kalshi contracts with matching settlement conditions are considered for basket alerts. Mutually exclusive sets consider up to six of the cheapest NO offers. A candidate needs another matching book, sufficient size and positive modeled net after fees and slippage. Quotes expire after 90 seconds. Separate legs can fill at different times or fail. The PC never submits an order.
