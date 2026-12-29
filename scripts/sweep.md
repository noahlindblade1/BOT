# Reproducing the portfolio search

The search replayed **2,654,208 different settings** on the same 295 validation events. Every combination settled at least one simulated position. Many settings chose identical orders. The archive contains approximately **245,838 distinct fill sequences**, measured by a 64-bit fingerprint of contract identity, side and quantity in entry order. Simulations share market observations, so their results are dependent.

## Read the saved runs

From the project root, use Node.js 22 or newer. The first command checks the archive checksum and reconciles all records against the public totals. The second prints the validation winner and both other model finalists.

```sh
node scripts/sweep-view.mjs --verify
node scripts/sweep-view.mjs 1794643 841364 907139
```

To export all records, run the following command in a shell with output redirection. The CSV can take several hundred megabytes. It has more rows than a single Excel worksheet.

```sh
node scripts/sweep-view.mjs --csv > dist/sweep-runs.csv
```

The viewer uses the compressed validation archive in `dist/sweep-runs.bin.gz`. The layout, hashes and index order are in `dist/sweep-schema.json`. A run index is zero-based. The last grid dimension varies fastest. Monetary amounts in the archive use integer cents. The viewer converts them to dollars. The search uses double precision for scores and drawdowns and saves these two fields as 32-bit floats in the compressed archive. The lock file preserves full precision for the finalists.

## Rebuild

Use a C++17 compiler such as g++ and Node.js 22 or newer. Set `CXX` to a different compiler executable if needed. OpenMP is optional. To reproduce the original experiment, use the two frozen input files described in [the data notes](../data/README.md). If either file is missing, rebuild it from the corresponding manifest before running the search.

```sh
python3 scripts/history.py
python3 scripts/history.py --prior
node scripts/sweep.mjs
node --test tests/sweep.test.mjs
node scripts/sweep-view.mjs --verify
```

The search overwrites the aggregate in `docs/sweep.json` and local search outputs in `dist/`. Rebuilding can change the results if the exchange revises historical data. Keep the original archive if you want to compare versions.

## Experiment

The grid is fixed in `scripts/sweep.mjs`. It combines three price transformations, 12 minimum edges, eight spread limits, eight limits on extreme probabilities, 12 Kelly fractions, 12 per-position caps and eight portfolio exposure limits. Each portfolio starts with $500. The two additional quote filters use the contract midpoint and quoted spread before sizing.

- `maxSpread` limits YES ask plus NO ask minus one dollar.
- `minTail` limits how close the market midpoint can be to zero or one. A setting of 0.075 admits midpoints from 7.5% through 92.5%.
- `shrink` moves the midpoint 20% toward 50%. The favorite and reversion models multiply midpoint log odds by 1.35 and 0.65, respectively.

The simulation uses the earliest observation for each event and compares only its simultaneous quotes. It takes at most one position per event. Integer quantity, rounded fees, a one-cent adverse fill adjustment, reserved exposure and realized account equity determine the next entry. A settlement affects only later decisions. Timing and cash flows are checked against the main JavaScript engine, including the effect of same-time settlements and scarce depth in test fixtures.

The native simulator receives a censored validation partition containing decisions from December 7, 2026 at 16:00 UTC up to December 16 at 05:00 UTC. An outcome with settlement at or beyond that cutoff is hidden. Its purchase remains an open cost. The search requires at least 20 completed positions on at least five UTC settlement days. It ranks eligible configurations by the following score.

```text
(P − U − 0.25 × 500 × D) / max(1, sqrt(N) × s)
```

Here P is realized dollar profit, U is the entire outstanding purchase cost, D is peak-to-trough fractional drawdown on settled equity, N is the number of UTC calendar dates touched by validation, and s is the sample standard deviation of daily realized profit, including zero days. Ties favor the lower run index. The archive records both the number with positive realized profit and the smaller number still positive after subtracting outstanding costs. The latter is a conservative valuation of unresolved positions.

Before computing later-window results, the program writes the highest-ranked eligible configuration per model to `dist/sweep-lock.json`. Only the three finalists run on the later period, a two-cent slippage sensitivity run and an earlier comparison period. Every evaluation starts with a fresh $500. Previous research had already examined these calendar periods, so the checks remain retrospective.

## Why the search did not establish a reliable edge

The selected reversion configuration made $75.56 on settled validation trades, with $22.91 still exposed. It then lost $48.34 in the later window, $52.96 under higher slippage and $51.68 in the earlier period.

The multiple-testing diagnostic flips signs of whole UTC daily profits in every possible combination and compares the resulting sums with the observed realized profit. It multiplies the one-sided tail frequency by the full grid count and caps the result at one. This diagnostic assumes symmetric, independent daily blocks, an assumption that can fail when contracts overlap or exposures change. At most ten dates were available. Even the smallest possible unadjusted tail probability, 1/1,024, cannot clear the 5% Bonferroni threshold across this search. All finalists consequently have an adjusted value of one.

A profitable family finalist chosen after viewing its later performance would be a new hypothesis. It would need a fresh forward evaluation. Hourly quotes cannot confirm executable depth or actual fills. The search grants no arbitrage profits.
