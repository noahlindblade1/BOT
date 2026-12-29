# ETH passive spread research

## Frozen protocol

Use the public Kalshi KXETH15M quarter-hour binary contracts opening December 1–27, 2026 UTC. Restrict to finalized YES or NO contracts with a 15-minute duration and $1 payout. Work with one-minute public candles. No raw quote, execution or instrument data goes to the public report. The account starts at $500 in each independent evaluation.

- Fit on December 1–10, censoring settlements at midnight starting December 11. Select exactly one candidate using fit data alone. Rank by the lower of normal and stressed net profits after subtracting outstanding reservations, 25% of maximum dollar drawdown, and one standard error of total daily profit. Require 40 settled positions and 5 active UTC days in both fit runs. Break ties by original grid order. An eligible rule wins even if it lost money, but negative fit evidence prevents a pass.
- Save the settings lock before reading validation or test candles for analysis. Validation covers December 11–17 with midnight December 18 as the settlement cutoff. The later comparison uses December 18–27 and settlements through December 28 UTC. No reselection on either slice.
- Each rule fixes its decision minute (1, 3, 5, 7, 9 or 11), placement offset (0, 1, 2, 4, 6, 9, 12 or 16 cents behind each bid), lifetime (1, 2, 3 or 5 complete minutes), minimum spread (1, 2 or 4 cents) and midpoint band (20–80 or 35–65 cents). Drop combinations extending past minute 14. The lowest accepted quote on either side is 12 cents. The highest is 88 cents, keeping the two-cent stress within the penny tick region.
- A quote at minute M sets the YES bid to the observed YES bid less the offset and the NO bid to one dollar less the YES ask and offset. Round down to whole cents. Skip any pair whose matched payout would not exceed its cost plus both baseline fees. Wait one full minute and submit the pair only if both offers are still passive against the closing book. This assumes an instantaneous post-only check at the routing boundary. No fills are counted during that waiting minute.
- Post one unit per side. Observe trades in later complete minutes through expiration of the orders. The YES order requires a traded YES low one cent below its limit or lower. The NO order requires a traded YES high one cent above the complementary limit or higher. Count a side at most once. Require at least two units of total volume in a qualifying candle. Quote changes alone never count. Cancel remaining orders at the predetermined end. Count one-sided positions at their actual binary payout, including total losses. Both legs cost the prices posted. There are no rebates or price improvements.
- Reserve both legs with fees up front until settlement even if one or both never fill. The exercise charges 1 cent per executed side. Stress requires a two-cent trade-through and charges 2 cents per side. Separate fee-only and depth-only reruns distinguish the effects. These are explicit research costs. They are not a reconstruction of the historical fee schedule.
- Require a positive penalized fit, 20 validation and 30 later settled positions, positive validation after outstanding reserves and a quarter of dollar drawdown, positive normal and stressed profits in both periods, and positive later profit after a 10% haircut to paired profits. Also require a positive fifth percentile of 50,000 circular two-day resamples of later daily P&L, using seed 20261229. A settled market with any simulated fill counts once, even if both sides filled. UTC settlement buckets include zero days. The short sample and selection process still limit inference.

## Limitations

These are historical fill proxies. The one-minute OHLC summary cannot recover exact timestamps, trade direction, size per price, book depth, queue order, partial fills, latency, or whether a live order could have rested at the claimed time. Rejecting both legs when either would cross assumes a synchronized preflight check. A real system can have one leg rejected while the other rests. Trades seen after posting could have changed if a real order had been present. The temporal split and stress tests do not resolve these issues. Related ETH outcomes can cluster and trade timing may span rapid changes. The historical API can revise records or move them into archival storage.

## Reproduce

Use Python 3.10 or later and NumPy. Run from the project folder.

```sh
python3 -m pip install numpy
python3 scripts/maker_history.py
python3 scripts/maker.py
python3 -m unittest discover -s tests -p test_maker.py
```

The private cache is in `data/cache-maker/`. The candidate ledger, selection lock and detailed fills stay under `dist/`. The `docs/maker.json` snapshot contains only aggregates and settings. The collector fails on missing batches. Keep the cache for reproducibility when the exchange archives old records.

Source documentation covers [market metadata](https://docs.kalshi.com/api-reference/market/get-markets), [minute candles](https://docs.kalshi.com/api-reference/market/batch-get-market-candlesticks) and [fees](https://kalshi.com/fee-schedule).
