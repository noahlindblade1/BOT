# Bitcoin reference-price research

The [test plan](spot-plan.json) was [published before fitting](https://github.com/noahlindblade1/BOT/commit/bdc21a167bdf7704b8c62f015aecacbfcd158111). The sample contains 2,560 distinct 15-minute Kalshi Bitcoin contracts and 11,610 usable two-sided quotes in December 2026. Only one quote time per contract can enter a given simulation.

## Data and assumptions

The [official exchange terms](https://help.kalshi.com/en/articles/13823838-crypto-markets) describe a reference index averaged over the last minute. The forecasts here use public [Binance spot archives](https://github.com/binance/binance-public-data) for BTCUSDT, an imperfect proxy. Actual realized YES or NO outcomes come from Kalshi. A difference between Binance and the settlement index can consume the modeled edge.

For each quote, calculate the log change since the mean close of the 60 seconds preceding contract opening. Lag the most recent second by 10 seconds. Measure volatility with the preceding hour of ten-second log returns. The basic model assumes a normal random walk. Uncertainty scales with the time to the final minute plus one third of a minute to approximate the variance of a time average. The other two models apply ridge logistic regression using market log odds, the standardized move and, for the last model, the standardized change over the last minute. The recent change coefficient is learned and can have either sign.

Train regressions on settlements before December 13 UTC, select on December 13–19 and test December 20–27. Search five decision minutes, three models and four edge thresholds. Limit the quoted spread to 4¢. The simulation reserves cash at whole-share quantities with 15% Kelly, a $5 position cap and 4% maximum exposure. Charge one cent slippage and a 7% quadratic taker coefficient rounded up to cents. Rerun at two cents. Hourly or minute bars do not establish order depth, latency or executable fills. Brier errors cover all scored quotes at the selected decision minute. The weather study scores executed positions instead.

## Result

The 13-minute volatility rule with an 8¢ minimum edge made $45.33 on 120 validation positions and lost $18.75 on 128 later positions. Higher slippage produced a $45.20 loss. Drawdown reached 46.33% and the model's forecast error exceeded the midpoint's. Three of five checks passed, leaving this strategy on hold.

## Rebuild

Run `python3 scripts/spot_history.py` followed by `python3 scripts/spot.py` in the repository root with NumPy installed. The first command requires the current [Kalshi batch candle endpoint](https://docs.kalshi.com/api-reference/market/batch-get-market-candlesticks). Once those contracts are archived, reuse the local research file `data/spot.json` with the second command. `dist/spot-selection.json` stores the 60 ranked validation records before calculating test returns. The public snapshot excludes per-market observations.
