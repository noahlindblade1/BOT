# Paper agents

[Open Bots](https://noahlindblade1.github.io/BOT/docs/#agents) · [Shared simulation](https://github.com/noahlindblade1/BOT/tree/paper-feed) · [Workflow history](https://github.com/noahlindblade1/BOT/actions/workflows/agents.yml)

The shared paper accounts use fresh observations and simulated fills. No brokerage keys, exchange write functions or real orders are involved. These are deterministic roles implemented in Python and JavaScript. They do not use language models. Each portfolio is an independent alternative with its own $10,000 starting cash. They can reuse the same displayed depth, so their trades cannot be combined into an executable portfolio.

## Risk mandates

| Account | Kelly fraction | Maximum ticket | Maximum exposure | Pause at drawdown | Rules |
| --- | ---: | ---: | ---: | ---: | --- |
| Stable | 5% | $25 | 2% | 2% | At least 70¢ YES ask, at most 2¢ spread, over 1¢ modeled stress margin |
| Target 10% | 25% | $125 | 10% | 10% | At most 5¢ spread, positive modeled stress margin, pause after $1,000 realized profit |
| Lab | 15% | $5 | 10% | 10% | At most 6¢ spread, same forecast as the 15-minute weather experiment. Log the stressed margin separately |

These objectives do not imply future returns. Exposure limits decline with losses. Drawdown compares bid-marked equity to its previous peak and pauses new purchases. It cannot prevent additional losses. Accounts hold contracts until final settlement and do not chase the target by increasing limits.

## Review flow

1. **CFO** checks remaining budget, unsettled exposure, previous entries, data health, drawdown and account goals.
2. **Analyst** checks the contract, report and quote timestamps, bounds and forecast against fresh station evidence. The worker reads [NOAA airport reports](https://aviationweather.gov/data/api/), checks the terms of [Kalshi events](https://docs.kalshi.com/api-reference/events/get-events) and rechecks [order books](https://docs.kalshi.com/api-reference/market/get-multiple-market-orderbooks). It saves the observed low and rebound in the trace.
3. **Quant** computes whole-contract sizing under Kelly, per-trade and exposure limits, displayed size, a 1¢ price buffer and a 7% quadratic fee rounded up to cents.
4. **Skeptic** checks each mandate and tests the same quantity against a 2¢ price buffer. The model's probability adjustment is a research hypothesis. Stress margins are expected values conditional on that forecast.
5. **CEO** records the first veto or a paper buy, then summarizes the scan. Pending positions get a bid mark when available. A missing bid is flagged and prevents further purchases. Only final binary outcomes release cash. A paper ticket can lose its entire cost.

All three accounts currently share one signal family from [24 weather stations](weather-confirm.md). Other market categories remain available in research and the arbitrage scanner. The 15-minute variation failed to replicate [across both earlier archives](season.md). No public insider filings, satellite imagery or volume alerts are used to initiate these positions. This is a separate experiment from the [60-day validation study](forward.md). Account sizes and observation times differ. The comparisons are exploratory.

## Hosted and local operation

GitHub Actions requests a run at minute 17 of each UTC hour and on a manual workflow dispatch. [Scheduled jobs can be delayed or skipped](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule). Check the timestamp in the UI. The page polls the shared branch every 90 seconds while visible. Caches may delay updates. The bundled copy is a fallback snapshot. Each job restores the previous ledger, runs one scan and pushes only the updated paper state to the separate paper-feed branch. The workflow uses the GitHub-provided token with permission to write repository contents. The runtime never reads messaging credentials. Repository maintainers can stop the shared schedule under Actions by disabling the Paper agents workflow.

To run separate local accounts, extract the [project ZIP](https://github.com/noahlindblade1/BOT/archive/refs/heads/main.zip) with Node 22+ and Python 3.10+ installed. Launch `Start-Agents.cmd` on Windows or `node scripts/start.mjs --team` on macOS or Linux. Keep the terminal open. It opens the [local desk](http://127.0.0.1:8787/#agents), saves to `private/team.json` and waits three minutes after each scan. No additional packages are needed. Use Ctrl+C to stop. Do not run two launchers in the same folder. If interrupted during a write, verify the process has stopped before removing a leftover `private/team.lock`. Only the shared hosted accounts are visible to other people. The last 240 decisions, most recent 720 chart samples per account, held positions and traded event identifiers are retained. The desk lists up to 50 recent decisions for a filter. State money is in integer cents and times are Unix seconds.

## Phone alerts

The public dashboard shows the CEO briefing. Inkbox iMessage delivery is separate and private. After connecting your own Inkbox identity and completing the iMessage handshake, use a private ChatGPT task to read the shared branch, check freshness and send the approved template to your verified conversation. Manage the schedule in ChatGPT. Skip missing reports, stale marks and failed scans. Never put recipients, keys, contact details, personal task IDs or conversation IDs in the public project.

## Tests

```sh
node --test tests/team.test.mjs
python3 -m unittest discover -s tests -p test_agent_feed.py
```

## Changes in account value

The shared ledger carries up to 192 quarter-hour checkpoints, each using the last complete scan in its time slot. An entry holds Unix time and each account's ID, equity and cumulative realized P&L in cents. Missing marks or feed errors leave a gap. At the 5 PM Arizona close, compare the most recent valid scan with the corresponding prior close. Each scan must be no more than two hours before its cutoff. The launch day begins at $10,000 in each account. Net change is the difference in equity, realized change is the difference in realized P&L, and the remaining change comes from open positions. Fees are already included in entry costs.
