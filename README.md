# Market Lab

[Open the dashboard](https://noahlindblade1.github.io/BOT/) · [Data and sampling](data/README.md) · [Parameter search](scripts/sweep.md) · [Independent audit](scripts/audit.md) · [Separate archive check](scripts/extension.md)

Market Lab is a paper prediction-market bot. It scans public Kalshi and Polymarket US listings, checks conditional arbitrage, simulates directional Kalshi trades, and keeps a local journal. The Windows publisher uses GitHub CLI sign-in. No brokerage account or real order submission is involved.

## [Bots · Paper trading](https://noahlindblade1.github.io/BOT/docs/#agents)

**[Windows setup and troubleshooting](scripts/windows.md)** · [Download ZIP](https://github.com/noahlindblade1/BOT/archive/refs/heads/main.zip) · [Scan history](https://github.com/noahlindblade1/BOT/tree/paper-feed)

Extract the ZIP to a permanent Windows folder. Double-click `Install-Market-Lab.cmd`, install any missing programs and sign in with GitHub. Keep the PC awake, online and signed in. After 10 minutes, run `Check-Market-Lab.cmd`. The Bots scan monitor shows the actual publisher, Arizona start times and catalog progress. [GitHub Actions](https://github.com/noahlindblade1/BOT/actions/workflows/agents.yml) provides a best-effort backup. `Remove-Market-Lab.cmd` removes only the PC task.

Three rule-based portfolios start at $10,000 each. Stable prioritizes capital preservation. Target requires 10% expected net return per trade and a 10% net take-profit bid. Lab studies a 15-minute weather rule. **Trace** explains each decision. The [guide](scripts/team.md) covers limits and private notifications.

The shared scanner checks non-sports listings on Kalshi and Polymarket US. It rechecks eligible Kalshi baskets for depth and net proceeds. Directional entries still use weather data. [Five new forecasts](scripts/target.md) were replayed across 6,756 contracts. None passed the two-period screen. These independent simulations are separate from the $500 research studies.

## Research desk

The [Desk](https://noahlindblade1.github.io/BOT/docs/#desk) adds 1,321 configurations across 10 [weather rules](scripts/weather.md), 243 [weather filters](scripts/season.md), 1,008 [Ether spread settings](scripts/maker.md) and 60 [Bitcoin forecasts](scripts/spot.md). These settings reuse data. **No strategy passed consistently.** A 15-minute weather delay cleared five checks in an exploratory December replay. On [two earlier samples](scripts/season.md) it won 169 of 193 trades but lost $0.88 after costs on $500. Higher slippage increased the loss to $18.77. The later Bitcoin and Ether tests lost $18.75 and $3.49 respectively.

[Signals](https://noahlindblade1.github.io/BOT/docs/#signals) shows public [SEC Form 4 disclosures](scripts/filings.md), [unusual Polymarket volume](scripts/tape.md) and [NASA satellite comparisons](scripts/orbital.md). These snapshots provide research context only. They do not enter the forecasts or establish insider knowledge. Each linked guide covers its data source, limitations and local refresh command.

For a fresh [60-day paper study](scripts/forward.md), install Node.js 22+ and Python 3.10+, extract the repository and run `Start-Forward-Test.cmd` on Windows or `node scripts/start.mjs --forward` on macOS or Linux. Keep the terminal open and the computer online. **Log** shows progress locally. A first scan sets the calendar for 21 validation days, a two-day pause and 37 test days. The study requires at least 80% station-hour coverage in each active period. GitHub Pages displays saved results and cannot run the collector.

Open **Display & feedback** to choose light, dark or system appearance, transparency, motion and haptics. Use Ctrl+K or ⌘K to jump between views. Strong feedback requests longer pulses on supported browsers. The [optional iPhone app](ios/README.md) includes source for native heavy impacts. It still needs an Xcode build and physical device testing.

## Read the results

The dashboard separates the retrospective favorite replay, original validation and test, and a later search across millions of settings. The original research covers 6,756 quoted contracts from 1,135 distinct Kalshi events in nine non-sports categories from November 14 through December 29, 2026 UTC. Of these, 5,931 contracts were quoted at the first eligible observation for their event. The source is a selected sample of settled contracts with two-sided quotes. There is no historical Polymarket US performance claim.

| Experiment | Trades | Net P&L | Interpretation |
| --- | ---: | ---: | --- |
| Original contrarian rule, final period | 115 | −$96.92 | Chosen using earlier results |
| Favorite tilt, full period | 253 | +$80.07 | Examined after seeing results. Weather contributed $60.91 |
| Same favorite tilt, final period | 71 | +$6.64 | An extra 1¢ on the same fills lowers P&L to −$0.19 |
| Top validation score from the expanded search, final period | 51 | −$48.34 | Automatic checks failed |
| Small-stake favorite finalist, final period | 36 | +$5.99 | Replaying at 2¢ slippage gives +$0.73 |

The full-period favorite gained 16.01% on a $500 starting bankroll and returned 3.62% of total dollars staked. Its maximum drawdown based on settled equity was 5.62%. The same 14-date comparison is much weaker. No rule established a repeatable advantage after accounting for selection and costs. The default auto strategy stays in cash on this dataset.

The expanded search evaluated 2,654,208 configurations. Repeated decisions produced approximately 245,838 distinct fill sequences. The 2,000,000 simulated risk paths reuse observed blocks of settlement days. For the smaller favorite finalist, 26.82% of the 14-day paths ended below $500. Its six crypto trades earned $5.89 of the $5.99 profit. The Audit tab lets you change the rule and see how removing any one category affected profit. These are research diagnostics. They cannot demonstrate flawless performance or guaranteed arbitrage.

### Additional archive check

After [freezing the rules](https://github.com/noahlindblade1/BOT/commit/6ccff05bcc369645ecf6f85306daaa94158157f8), we collected 253 more events in eight categories from October 1 through November 13. This brings total historical coverage to 7,009 contracts from 1,388 distinct events. The archive check takes only one candidate per event, which limits comparison with the original sample. All five rules were tested unchanged. The dashboard shows this sample separately on the Audit tab.

| Rule | Oct 1–Nov 13 | Nov 14–23 | Dec 16–29 |
| --- | ---: | ---: | ---: |
| Validation winner | +$11.78 | −$51.68 | −$48.34 |
| Probability shrinkage finalist | −$151.65 | −$100.73 | −$5.44 |
| Smaller favorite finalist | −$19.48 | +$4.55 | +$5.99 |

No finalist was profitable in all three checks. Each column starts fresh at $500. In the additional sample the smaller favorite won 49 out of 60 positions, yet lost $19.48 after costs. It paid high prices for likely outcomes, so a handful of losses erased the small gains on many winners.

## Use the dashboard

GitHub Pages serves the saved aggregate results. The dashboard can open locally generated history, scan and ledger JSON files in browser memory. CSV exports include individual trades only when individual data is available. Load only files you trust. The static site does not run a trading process. The Audit tab always refers to the fixed research run.

To run locally, install [Node.js 22 or newer](https://nodejs.org/) and [Python 3.10 or newer](https://www.python.org/downloads/). The normal bot and server use only standard libraries. Extract the project ZIP fully before launching.

| Mode | Windows | macOS or Linux |
| --- | --- | --- |
| Automatic checks | `Start-Paper-Bot.cmd` | `sh start-paper-bot.sh` |
| Smaller favorite finalist | `Start-Audited-Paper.cmd` | `node scripts/start.mjs --audited` |
| Full-period favorite settings | `Start-Favorite-Paper.cmd` | `node scripts/start.mjs --favorite` |

The launchers download the main historical cohort if needed. Initial collection may take several minutes or much longer when data has moved to the archive. Open [the local dashboard](http://127.0.0.1:8787/) if it does not open automatically. The scanner waits 180 seconds **after** each cycle. Keep the terminal open. Press Ctrl+C to stop. Windows launchers require a local Windows installation and were not exercised on Windows.

A model override explicitly enables paper entries without the auto qualification checks. The smaller favorite configuration uses 15% Kelly, a $5 trade cap, 4% maximum exposure, 3¢ maximum spread and 3.5%–96.5% midpoint eligibility. Its minimum edge is zero, but expected profit must remain strictly positive. The other favorite configuration uses quarter Kelly with a $10 cap and 20% total exposure. Both are experiments.

One journal per project folder is stored in `private/ledger.json`. Use separate extracted folders for independent paper runs. Existing positions stay in the same ledger when switching modes. Seen events are not reconsidered. The standard launcher honors a deliberate override in `private/settings.json`. Settings exported by the UI have no effect until supplied to the bot. No launchers should run concurrently in one folder.

### Commands

From the repository root, use `python` in place of `python3` if needed.

```sh
python3 scripts/history.py
python3 scripts/history.py --prior
python3 scripts/extension.py
python3 scanner.py
node scripts/report.mjs
node scripts/offline.mjs
node scripts/start.mjs --audited
```

The optional prior file enables the complete retrospective replay. The standalone report in `dist/Market-Lab.html` embeds historical quotes and a scanner snapshot, excluding the private journal. Keep it local. The scripts regenerate frozen cohorts. They do not advance their dates or provide a new independent test. If importing a different history, any published audit numbers remain tied to the original source data.

- `node bot.mjs` performs one cycle. Add `--loop` for continuous operation or `--settings audited-paper.json` for an explicit research configuration.
- `python3 scanner.py --full --out data/full.json` removes category sampling caps and follows eligible listing pages. The crawl may take hours, omit inaccessible books, or include quotes too old for simulated entries. Only the sampled mode has been verified against public endpoints end to end.
- `node scripts/serve.mjs` opens the read-only local server without a bot loop. It listens only on 127.0.0.1. Missing scan or ledger files are allowed.
- `node scripts/sweep-view.mjs --verify` reconciles the compressed search archive if present. The [search notes](scripts/sweep.md) explain how to reproduce it with a C++17 compiler.

### Pricing and risk

Each contract normally pays $1 or $0. Using the forecast probability p and all-in cost per unit c, full Kelly is max(0, (p − c)/(1 − c)). Fractional Kelly scales the stake. The engine recomputes rounded fees at whole-contract sizes and limits deployment by cash, per-trade cost and open exposure. A 10,000-share ceiling protects interactive replay. Sizing cannot repair an inaccurate probability model.

The historical engine uses first eligible hourly closing quotes within 48 hours after opening, one position per event, $0.01 adverse movement per share and a 0.07 quadratic taker coefficient rounded upward to whole cents. Actual fee changes, available liquidity, missed fills and taxes are not reconstructed. Open positions are carried at cost and reserved until settlement. Similar events may share risk.

The live paper runner checks first-seen quotes after the first hour boundary. It verifies size and price again before reserving capital, deduplicates positions and retrieves final exchange settlements. Polling and live fills can differ from candle replays. Kalshi is the directional venue. The scanner screens both venues, rejects crossed books and checks eligible same-event NO baskets and matched numeric threshold pairs on Kalshi. Prices, rules, depth and settlement must hold on all legs. None of the scanner's conditional profits are treated as realized income. No automatic cross-venue matching is attempted.

### Verification

The optional independent Python audit requires NumPy. The search requires a C++17 compiler. For full reproduction, build all three histories and run the report commands before the following steps.

```sh
python3 -m pip install numpy
node scripts/sweep.mjs
node scripts/report.mjs
python3 scripts/audit.py
python3 scripts/replication.py
node --test tests/*.mjs
python3 -m unittest discover -s tests -p '*test*.py'
node scripts/sweep-view.mjs --verify
```

### Credits

The interface adapts [Magic UI](https://magicui.design/docs/components) Magic Card and Border Beam effects under the [Magic UI license](docs/MagicUI-LICENSE.txt). It also adapts [Rare UI's Fluid Orb](https://rareui.com/components/fluidorb) by Swami Malode. See the [Rare UI license](docs/RareUI-LICENSE.txt) and [Inter font license](docs/Inter-LICENSE.txt). The dashboard uses original glass styling and locally bundled assets. All displayed profits are simulated.
