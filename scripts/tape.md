# Unusual market activity

This is an informational screen of Polymarket's public international market data. It is separate from the Polymarket US scanner. It uses no account, trading connection, private information or identity matching. Market activity can change because of public news, hedges, short-term liquidity, expiry or ordinary trading. A high ratio cannot establish insider knowledge or wrongdoing. This screen has no role in strategy qualification, historical returns or paper orders.

## What the numbers measure

1. The script reads the first 100 active events ranked by rolling 24-hour volume from [Gamma](https://docs.polymarket.com/market-data/overview), requesting exclusion of the sports tag. It also rejects known sports tags and requires an eligible topic. It takes one active YES/NO question per event, choosing the question with the highest reported 24-hour volume. It stops at 60 conditions. Labels are based on event tags and can overlap.
2. Each selected market contributes its latest page of up to 500 fills from the [public Data API v2](https://docs.polymarket.com/api-reference/feeds/list-trades). Only taker rows count, avoiding a second count for the maker. The feed's minimum-size and pagination conventions apply. The script retains only timestamp, share quantity and directional classification for the calculation. It does not keep account identifiers, wallet addresses, prices or transaction hashes.
3. The comparison time is the most recent quarter-hour boundary that has passed by at least two minutes. The interval includes its start and excludes its end. The baseline is the same market's median **positive** 15-minute share volume across the 24 earlier intervals. If the page is truncated, its oldest interval is discarded because it may be partial. At least eight earlier active intervals and three current fills are required.
4. The ratio divides current volume by the median, in shares rather than dollars. At least 100 shares and a ratio of at least 3 trigger a flag. The screen compares unrounded values. Flags appear first, then larger ratios. The disclosure is an aggregate for each market interval. It does not classify individual traders.
5. A YES purchase or NO sale contributes toward YES pressure. A NO purchase or YES sale contributes toward NO pressure. A side needs 70% of current shares to be displayed. Otherwise the label is Mixed. Unknown mappings suppress the direction. These are taker-side signals, independent of the probability forecast or the eventual winning side.

## Snapshot

For 20:00–20:15 UTC on December 29, 2026, the sample included 60 market conditions. Ten met the coverage rules, seven reached the volume threshold and 1,626 fills contributed to the eligible comparisons, including the earlier windows. An unlisted market may have been too quiet, too new or too active for the bounded page to cover enough intervals.

The universe is selected at retrieval time, **after** the measured interval. The volume baseline uses only prior intervals, but eligibility can reflect more recent trading. This is unsuitable for a historical performance claim. The two-minute delay cannot guarantee complete indexing. Most sampled markets did not qualify for a comparison, and low denominators can produce unusually large ratios.

## Local refresh

Run `python3 scripts/tape.py` using Python 3.10 or newer to produce `data/tape.json`. To update your local static dashboard, run `python3 scripts/tape.py --out docs/tape.json`. Data on a deployed static site remains frozen until a deployment. Run `python3 -m unittest discover -s tests -p test_tape.py` to check interval boundaries, direction handling, truncation and output privacy.

The client spaces requests by at least half a second, backs off on transient failures and refuses to replace local results if more than one quarter of requests fail. The screen is for personal research. Review [Polymarket's terms](https://polymarket.com/tos) before using its data in any other context. Institutional and distribution uses can require separate permissions.
