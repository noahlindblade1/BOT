# Independent quantitative audit

The original validation-selected strategy lost **$96.92** on the December 16–29 holdout. Applying the favorite tilt to exactly that window yielded **$6.64** on $500. An additional cent of cost per filled contract consumes the entire gain. The favorite tilt was examined after the holdout, so its result is exploratory. Keep it in paper mode until it has been evaluated prospectively.

## Historical results

The independent Python replay starts each comparison at $500. The original rule is the contrarian tilt selected on validation. The favorite tilt raises midpoint odds to the power 1.35 before converting them back to a probability.

| Measure | Original, Dec 16–29 | Favorite, Dec 16–29 | Favorite, Nov 14–Dec 29 |
| --- | ---: | ---: | ---: |
| Settled trades | 115 | 71 | 253 |
| P&L | −$96.92 | +$6.64 | +$80.07 |
| P&L after a further 1¢ per filled contract | −$181.64 | −$0.19 | +$53.70 |
| P&L excluding the best UTC settlement day | −$226.71 | −$7.97 | +$65.99 |
| P&L excluding the largest category by dollars spent | −$90.47 | −$0.32 | +$19.16 |
| Largest settled-equity drawdown | 39.68% | 7.49% | 5.62% |
| Forecast Brier score | 0.11890 | 0.11386 | 0.11971 |
| Midpoint Brier score | 0.11253 | 0.11253 | 0.11866 |

Lower Brier scores indicate better probability forecasts. Neither rule beats the midpoint across all scored contracts. The full favorite ledger allocates 62.9% of total spend to Climate and Weather. Its 160 trades there contributed $60.91 of the $80.07 gain. Exclusions and cost shocks hold the original fill list fixed. A fresh replay with changed execution prices or eligibility could change both selection and size.

## Two million simulated paths

| Result | Original, 14 UTC dates | Favorite, 14 UTC dates | Favorite, 46 UTC dates |
| --- | ---: | ---: | ---: |
| Paths ending below $500 | 72.46% | 41.80% | 3.07% |
| 5th percentile P&L | −$275.36 | −$57.22 | +$9.45 |
| Median P&L | −$97.13 | +$8.45 | +$80.83 |
| 95th percentile P&L | +$223.27 | +$72.14 | +$157.40 |
| Mean P&L in the worst 5% | −$302.30 | −$72.27 | −$7.62 |
| 95th percentile daily drawdown | 58.76% | 13.76% | 8.91% |
| Losing paths under a further 1¢ charge | 86.15% | 48.34% | 10.18% |

One million simulated 14-date sequences apply the same resampled dates to the two original rules and the three search finalists. The quarter-Kelly favorite finished ahead of the original contrarian on 71.88% of those sequences. A separate million sequences use the full favorite ledger. Each model comparison, fee shock and reported metric reuses the same scenario dates within its window. They do not increase the path count.

The unit of resampling is the UTC settlement day, including zero-return days and partially covered first and last days. The script divides daily P&L by opening settled equity, samples three consecutive dates at a time with replacement, wraps at the final date and trims the last block to the original length. It then compounds those daily returns from $500. The stress ledger also deducts one cent per contract before computing its daily returns. Daily drawdown compares each closing balance with the highest previous closing balance, including the starting bankroll.

The approach keeps same-day clusters together and preserves some short serial dependence. It assumes the observed blocks can recur. It cannot represent a new market regime, rebuild position sizes on synthetic paths, reproduce every open exposure or capture intraday losses. The short window has only 14 dates and at most 537,824 different ordered combinations of five three-day block starts. Draws repeat. These frequencies describe sensitivity to a small historical sample. They cannot establish future loss probabilities, independent backtests or a statistically proven edge.

## Finalists on the same 14 dates

| Search finalist | Observed P&L | Exclude best day | Paths below $500 | Middle 90% of P&L | Mean of worst 5% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Contrarian | −$48.34 | −$71.01 | 90.06% | −$101.99 to +$15.20 | −$112.00 |
| Probability shrinkage | −$5.44 | −$80.54 | 57.23% | −$132.09 to +$171.58 | −$142.07 |
| Favorite with $5 cap | +$5.99 | +$2.65 | 26.82% | −$12.82 to +$21.42 | −$17.53 |

The smaller favorite bet 15% of full Kelly with at most 4% of equity open. It won 32 of 36 positions, risking $124.01 in total. Six crypto trades contributed $5.89. Removing those six leaves ten cents of profit with all other orders fixed. Two of the five categories traded lost money. A further 1¢ charge per contract on the fixed list reduces the total to $4.56. Replaying all decisions at the higher price changes the fill list to 37 positions and yields $0.73. The default strategy cannot use this retrospective result as a reason to unlock orders.

## Integrity and limitations

- The 6,756 quotes cover 1,135 distinct events in two time-disjoint cohorts. No ticker appeared twice. Each quote passed a strict check for an ordered book, opening time before entry, decision within 48 hours after listing and entry before close and settlement. All 186 earlier events settled before the first main-window observation.
- The independent check rebuilt the chronological split and excluded every settlement at or beyond the validation cutoff. It matched 71 realized validation trades, 21 pending validation positions, 115 holdout trades and 253 favorite trades. It also recomputed the favorite strategy from a fresh $500 for the same holdout. The audit also reconciles the three finalists in four windows each, including the stress replay. Altogether it compares 934 overlapping trade records across 15 ledgers. It does not independently re-rank the entire search.
- The Python calculation searches whole-contract quantities and applies the standard 7% quadratic taker fee in integer cents. Its probability calculation uses a power ratio instead of the engine's log-odds form. Forty-seven selections had candidates within $0.0000000001 of the maximum modeled EV. In seventeen cases, numerical rounding changed the tied ticker. The recorded choice was accepted only after independently checking maximum EV within tolerance and verifying the same quantity, cost and realized payout.
- Of 663 events labeled mutually exclusive, none had multiple observed winners. Sixty-four sampled groups contained no YES winner. The count rises to 75 when restricting to simultaneous entry quotes. A subset cannot justify an all-YES basket paying exactly $1. Checking observed winners cannot establish future settlement terms, synchronized fills or executable liquidity.
- The source set includes finalized contracts with eligible quotes. Selection by settlement and liquidity can bias the results. Partial series coverage, overlapping common risks, later model choice and the retrospective addition of earlier dates all limit inference. More simulations leave this uncertainty in place.

## Reproduce locally

Python 3.10 or later with NumPy is required for this optional audit. The paper trader does not use NumPy. The following commands assume the repository root and a working Node installation. Skip the first two commands if the private historical files are already present.

```sh
python scripts/history.py
python scripts/history.py --prior
node scripts/report.mjs
python -m pip install numpy
python scripts/audit.py
python -m unittest discover -s tests -p 'audit*.py'
```

The published aggregate was produced with NumPy 2.3.5. The seed is 20261229 for the complete ledger and 20261230 for the paired sample. For a quick smoke test, use `python scripts/audit.py --draws 1000 --out dist/audit-smoke.json`. The default run writes aggregate diagnostics to `docs/audit.json`. Raw quotes and individual trades remain local.
