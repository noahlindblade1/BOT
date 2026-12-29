# Additional weather replication protocol

Before inspecting returns on September 18 through October 18, 2026, lock two comparisons. Use the same 24 daily-low station series, normalized The Weather Company terms and standard-time windows as the prior archive. Keep only complete six-contract finalized events. Screen candidate contracts using weather alone, exactly as in the first archive. This historical sample has different daylight and weather conditions. The dates precede development and cannot establish forward trading performance.

1. Replicate the unchanged 15-minute delayed rule from [the first confirmation](weather-confirm.md). Use the original November 25 through December 8 validation result. Report all five checks on this separate month and both archive months together. On the two months together require the usual conditions using a single $500 bankroll over both periods. Never choose one repetition over another based on performance.
2. Record a fixed filter study as a diagnostic. Development data already included the previous four windows. Explore 243 combinations of minimum local hour, maximum spread, required rebound, maximum ask and probability uplift. The first search maximized the weakest of eight base and stress scores, requiring 12 fills per run and 20 in October validation. Its best rule failed October validation. Also requiring a positive October validation score left zero qualifying rules. The unqualified diagnostic is fixed at noon local standard time or later, 4¢ maximum spread, a 1.5°F rebound, 95¢ maximum ask and a 6.4 percentage point forecast increment. Do not promote this variant even if a later result is profitable.

All settings and checks use the same fee, slippage, delayed observation and settlement model as the initial weather test. Calendar coverage is selected retrospectively. The additional replication is being conducted because the first one was weak. A positive isolated result would be subject to repeated-testing bias.

## Replication results

The [protocol recorded before evaluating this sample](https://github.com/noahlindblade1/BOT/commit/3f1333fea5687a9ab93f1b257c43ed083365e46e) fixes the two comparisons above. The added month contained 744 station dates across 24 series and 4,464 contracts. The weather screen selected 469 contracts for quote requests. All 744 event IDs were absent from the earlier manifests. Weather systems can affect several cities at once, so trade results can still be correlated.

| Market dates in 2026 | Wins / trades | Net at 1¢ | Trades at 2¢ | Net at 2¢ |
| --- | ---: | ---: | ---: | ---: |
| Sep 18–Oct 18 | 86 / 100 | −$3.06 | 91 | −$10.32 |
| Oct 19–Nov 12 | 83 / 93 | +$2.18 | 91 | −$8.45 |
| Both archives, continuous $500 account | 169 / 193 | −$0.88 | 182 | −$18.77 |

The combined replay sorts the two periods together and reserves capital until settlement. It excludes December trades. At the quoted ask, the 951 shares in the base replay earned $15.63 before costs. Slippage used $9.51 and fees used $7.00. The resulting account closed at **$499.12**. The 2¢ replay recalculates quantities and eligibility, leaving 867 shares. Its $4.03 gross gain fell to a loss of $18.77 after $17.34 slippage and $5.46 fees.

Only three of the five checks passed on each archive and the combined replay. Validation cleared the trade and score thresholds, and the test met the minimum trade count. Both profitability under stress and forecast accuracy failed. Across the combined base trades, mean squared probability error was 0.10263 versus 0.10143 for the market midpoint. Lower is better. These hourly quotes cannot establish real fills or order depth.

The noon diagnostic earned −$2.53 on 62 trades in the added month and −$5.30 under stress. None of the 243 settings qualified in development. The diagnostic remains excluded from the paper study.

## Reproduce the comparison

After rebuilding the [two weather samples](weather.md), run the commands below in the project root with Python 3.10 or newer. Skip the download when the private `data/season.json` is present. Changed source coverage can invalidate the original comparison.

```sh
python3 scripts/season.py --lock
python3 scripts/season.py --download
python3 scripts/season.py --evaluate
python3 -m unittest discover -s tests -p test_season.py
```

The public [results](../docs/season.json) report dollars and daily settlement totals. The local `dist/season-orders.json` stores per-order costs and profit in cents. The final test replays the private archives when available. Without them, the public checks cover the planned station dates, selection, costs and daily totals.
