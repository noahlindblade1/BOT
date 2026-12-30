# Paper agents

[Open Bots](https://noahlindblade1.github.io/BOT/docs/#agents) · [Shared simulation](https://github.com/noahlindblade1/BOT/tree/paper-feed) · [Workflow history](https://github.com/noahlindblade1/BOT/actions/workflows/agents.yml)

The shared paper accounts use fresh observations and simulated fills. No brokerage keys, exchange write functions or real orders are involved. These are deterministic roles implemented in Python and JavaScript. They do not use language models. Each portfolio is an independent alternative with its own $10,000 starting cash. They can reuse the same displayed depth, so their trades cannot be combined into an executable portfolio.

## Risk mandates

| Account | Kelly fraction | Maximum ticket | Maximum exposure | Pause at drawdown | Rules |
| --- | ---: | ---: | ---: | ---: | --- |
| Stable | 5% | $25 | 2% | 2% | At least 70¢ YES ask, at most 2¢ spread, over 1¢ modeled stress margin |
| Target 10% | 25% | $125 | 10% | 10% | At most 5¢ spread, positive modeled stress margin, require 10% expected return per trade and take profit at 10% net |
| Lab | 15% | $5 | 10% | 10% | At most 6¢ spread, same forecast as the 15-minute weather experiment. Log the stressed margin separately |

These objectives do not imply future returns. Exposure limits decline with losses. Drawdown compares bid-marked equity to its previous peak and pauses new purchases. It cannot prevent additional losses. Stable and Lab hold until final settlement. Target may also sell early.

### Target's two 10% rules

1. New entries require expected net return of at least 10% on the all-in position cost. Divide the modeled settlement payout (100¢ × probability × quantity) by the entry cost including 1¢ slippage per share and rounded fees, then subtract one. This forecast assumes settlement. It gives no credit for a possible early sale.
2. A simulated sale needs a fresh bid for the entire position. Subtract 1¢ per share and the rounded sale fee before comparing proceeds with 110% of total entry cost. A stale, crossed, conflicting or undersized bid cannot close a position. Earlier positions retain their original costs. Final settlement takes priority and can result in a total loss. An early sale cannot reopen that event.

The existing daily-low model adds 6.4 percentage points to the midpoint and caps the forecast at 98.5%. The [range test](../tests/team.test.mjs) checks every integer ask from 53¢ to 95¢, spread from 1¢ to 6¢ and size from 1 to 200. Across these 51,600 combinations, the highest modeled return after entry costs is 5.67% at a 53¢ ask and 52¢ bid. This is an upper bound, not a backtested return. No new Target entry can currently pass. A different, independently validated forecast would be needed.

## Review flow

1. **CFO** checks remaining budget, unsettled exposure, previous entries, data health, drawdown and account goals.
2. **Analyst** checks the contract, report and quote timestamps, bounds and forecast against fresh station evidence. The worker reads [NOAA airport reports](https://aviationweather.gov/data/api/), checks the terms of [Kalshi events](https://docs.kalshi.com/api-reference/events/get-events) and rechecks [order books](https://docs.kalshi.com/api-reference/market/get-multiple-market-orderbooks). It saves the observed low and rebound in the trace.
3. **Quant** computes whole-contract sizing under Kelly, per-trade and exposure limits, displayed size, a 1¢ price buffer and a 7% quadratic fee rounded up to cents.
4. **Skeptic** checks each mandate and tests the same quantity against a 2¢ price buffer. The model's probability adjustment is a research hypothesis. Stress margins are expected values conditional on that forecast.
5. **CEO** records the first veto or a paper buy, then summarizes the scan. Pending positions get a bid mark when available. A missing bid is flagged and prevents further purchases. A qualifying Target sale or final binary outcome releases cash. A paper ticket can lose its entire cost.

All three accounts currently share one signal family from [24 weather stations](weather-confirm.md). Other market categories remain available in research and the arbitrage scanner. The 15-minute variation failed to replicate [across both earlier archives](season.md). No public insider filings, satellite imagery or volume alerts are used to initiate these positions. This is a separate experiment from the [60-day validation study](forward.md). Account sizes and observation times differ. The comparisons are exploratory.

## Hosted and local operation

The [Windows runner](windows.md) starts the shared scanner immediately, on sign-in and every five minutes while available. It checks the currently published ledger before publishing with the same file version. A conflict cannot overwrite the other runner. The dashboard shows actual starts and feed health. [Market coverage and the Target replay](target.md) describe the additional non-sports catalog scan. These quotes remain separate from directional weather positions.

As a backup, GitHub Actions requests a scan every five minutes, starting at minute 02 of each UTC hour and on a manual workflow dispatch. [Scheduled jobs can be delayed or skipped](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule). Check the timestamp in the UI. The page polls the shared branch every 30 seconds while visible. Caches may delay updates. The bundled copy is a fallback snapshot. When a Windows start was published less than seven minutes ago, the backup stands down. Otherwise each job restores the previous ledger, runs one scan and pushes only the updated paper state to the separate paper-feed branch. The workflow uses the GitHub-provided token with permission to write repository contents. The runtime never reads messaging credentials. Repository maintainers can stop the shared schedule under Actions by disabling the Paper agents workflow.

To run separate local accounts, extract the [project ZIP](https://github.com/noahlindblade1/BOT/archive/refs/heads/main.zip) with Node 22+ and Python 3.10+ installed. Launch `Start-Agents.cmd` on Windows or `node scripts/start.mjs --team` on macOS or Linux. Keep the terminal open. It opens the [local desk](http://127.0.0.1:8787/#agents), saves to `private/team.json` and targets five-minute intervals between scan starts. No additional packages are needed. Use Ctrl+C to stop. Do not run two launchers in the same folder. If interrupted during a write, verify the process has stopped before removing a leftover `private/team.lock`. Only the shared hosted accounts are visible to other people. The last 240 decisions, most recent 720 chart samples per account, held positions and traded event identifiers are retained. The desk lists up to 50 recent decisions for a filter. State money is in integer cents and times are Unix seconds.

While Target holds positions, the local loop also checks its bids between scans, waiting five seconds after each completed check and leaving time for the next full scan. Only bids with a server timestamp at most 15 seconds old and newer than the previous check can fill. Network delays, suspended processes and full scans create blind spots. Use `node scripts/run-team.mjs --exits-only` for one check of an idle local ledger. This is polling. It is unsuitable for high-frequency execution. Shared alerts and published results follow the hosted account only.

## Phone alerts

The public dashboard shows the CEO briefing. Inkbox iMessage delivery is separate and private. After connecting your own Inkbox identity and completing the iMessage handshake, use a private ChatGPT task to read the shared branch, check freshness and send the approved template to your verified conversation. Manage the schedule in ChatGPT. Skip missing reports, stale marks and failed scans. Never put recipients, keys, contact details, personal task IDs or conversation IDs in the public project.

## Tests

```sh
node --test tests/team.test.mjs
python3 -m unittest discover -s tests -p test_agent_feed.py
```

## Changes in account value

The shared ledger carries up to 192 quarter-hour checkpoints, each using the last complete scan in its time slot. An entry holds Unix time and each account's ID, equity and cumulative realized P&L in cents. Missing marks or valuation errors leave a gap. A signal-only error can prevent new entries while a fully marked portfolio still receives a checkpoint. At the 5 PM Arizona close, compare the most recent valid scan with the corresponding prior close. Each scan must be no more than two hours before its cutoff. The launch day begins at $10,000 in each account. Net change is the difference in equity, realized change is the difference in realized P&L, and the remaining change comes from open positions. Fees are already included in entry costs.
