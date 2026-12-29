# Predefined weather replication

The original seven-minute reporting lag failed the stress check. The fifteen-minute delay sensitivity passed the same numerical checks retrospectively. This protocol freezes that alternative before collecting its archived quotes or evaluating any profits from the additional sample.

## Sample and role

Use October 19 through November 12, 2026 inclusive, local station dates. Take all US daily minimum temperature series in the existing weather manifest, with the same station mappings. The archive sample precedes all development dates and must have no event identifiers in common with any prior dataset, including the October extension. Finalized binary observations only. Check one archived page of up to 1,000 markets per series and require The Weather Company as settlement source. Filter out malformed and void results. Use local standard time for consistency with the winter model and stop before both the contract close and the next standard-time midnight. Uncertainty over whether the provider used a different daylight boundary is a limitation. Dates are earlier, so this is a retrospective replication and cannot establish forward performance.

Retain the same November 25–December 8 validation result at 15 minutes. It only qualifies the fixed configuration. No ranking, refitting or selecting a new configuration on these older events. Do not combine the October profits with any earlier experiment. The December 10–27 result at 15 minutes remains exploratory.

## Rule and costs

Take a full day of hourly and special METAR reports, using only precise T groups, excluding flagged corrections. Apply a 15-minute reporting delay and reject a latest reading older than 90 minutes. From 10 AM local standard time, buy YES in a two-degree range if the running reported minimum is inside that range with 0.25°F tolerance and the latest reading is at least 1.5°F higher. These weather-only conditions establish a candidate list before requesting candles. Omitting contracts with no eligible time reduces archive requests without changing the model's choices. For each candidate, decisions still use only reports already observable by that hour.

At the first eligible two-sided hourly close with a positive spread no wider than 6¢ and YES ask 53–95¢, use midpoint plus 6.4 percentage points, capped at 98.5%. Allow a single position per event. Add 1¢ slippage per share, or 2¢ in the stress replay. Charge the 7% quadratic fee rounded up to cents. Use $500 per replay, 15% Kelly, $5 per trade, 20 contracts per order and 10% open exposure. Use the exact same order sizing, chronology and tie rules as the initial weather replay.

## Numerical checks

Require at least 20 validation trades, a positive validation score after open cost and a quarter of settled drawdown scaled by the initial bankroll, at least 30 archive trades, positive archive P&L at both cost assumptions and lower mean squared probability error than the midpoint on the base replay's trades. Archive positions pending at November 14 at 00:00 UTC remain at cost and do not contribute to realized gains. Report all five checks even on failure. No change to live trading permissions or the automatic strategy.
