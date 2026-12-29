# Separate historical check

The frozen finalists were in place before collecting this sample. Its opening and settlement window runs from October 1, 2026 at 00:00 UTC through November 14 at 00:00 UTC. It precedes the other two cohorts. The source is the public Kalshi [archive of settled markets](https://docs.kalshi.com/api-reference/historical/get-historical-markets) and [hourly market candles](https://docs.kalshi.com/api-reference/historical/get-historical-market-candlesticks).

## Sample selection

The collector requested the first archived page of up to 1,000 contracts for each of 21 recurring series from the original universe on December 29, 2026. It retained finalized $1 binary contracts with a YES or NO outcome, opening and settlement inside the window and expected expiration by the cutoff. It applied the same eligibility rule to either outcome. Category and exclusivity labels come from the original series manifest.

Within each series events were sorted in ascending order by the SHA-256 digest of the event ID. Within each event the smallest SHA-256 digest of the full ticker determined the single sampled contract. This made the selection independent of prices, volume and winning side. Taking one event per series per round until 320 candidates were selected gave 19 contributing series. The following list preserves the round-robin order.

```text
KXHIGHNY KXHIGHCHI KXHIGHTPHX KXHIGHAUS KXINXDUD KXNASDAQDUD KXEURUSD
KXAAAGASD KXTSAD KXTRUMPAPPROVE KXGOLDD KXWTI KXBTCTHRESHOLD KXSHIBAD
KXETHTHRESHOLD KXTOPALBUM KXTOPSONG KXNETFLIXRANKMOVIE KXGOOGSHARE
KXOPENSHARE KXOPENSOURCESHAREOR
```

The collector froze these 320 identifiers in [extension.tsv](extension.tsv) before downloading price histories. It selected the first two-sided hourly close strictly after opening, within 48 hours of listing, before both close and settlement. It required 0 < YES bid < YES ask < 1. The NO ask equals one dollar less the YES bid. A first qualifying quote at subcent prices is excluded without looking for a replacement. Each observation uses the same 0.07 quadratic taker fee assumption as the main sample.

## Coverage

253 of 320 candidates had usable whole-cent quotes across 19 series and 8 categories. The first quote was 2026-10-01T01:00:00Z and the last settlement was 2026-11-13T18:31:14.569903Z. No sampled event appears in either earlier research file.

| Category | Candidates | Eligible events |
| --- | ---: | ---: |
| Climate and Weather | 92 | 86 |
| Commodities | 43 | 41 |
| Crypto | 22 | 2 |
| Economics | 46 | 21 |
| Entertainment | 16 | 6 |
| Financials | 69 | 65 |
| Politics | 22 | 22 |
| Science and Technology | 10 | 10 |
| **All categories** | **320** | **253** |

Snapshot SHA-256 `5da7d66b1d8fef9c649269d40777d7e2a15d0752d7730aa6f6e3953b0a255701`.

## Limitations

This is a retrospective check on separate dates. It cannot demonstrate live fills or future profitability. One contract per event reduces archive requests and changes the opportunities compared with choosing from several simultaneous siblings. No arbitrage across siblings can be inferred here. Using only finalized contracts and available two-sided prices introduces selection bias. The first archive page may omit earlier events, related markets share risks and several categories have few observations.

## Rebuild

Run `python3 scripts/extension.py` from the project root using Python 3.10 or newer. This uses the frozen IDs and the same standard-library loader as the other historical samples. Archived candles require one request per contract, so a fresh download can take several minutes. Supply `--out data/extension-copy.json` to preserve an existing snapshot.

### Verify the fixed rules

With the original histories, archive history, Node.js 22+ and Python with NumPy installed, run `python3 scripts/replication.py`. The original [published settings](https://github.com/noahlindblade1/BOT/commit/6ccff05bcc369645ecf6f85306daaa94158157f8) predate this collection. The [manifest and replay script](https://github.com/noahlindblade1/BOT/commit/1feb83ae8cbc20c45541c31a2f2becb9186844e3) were published before calculating the results.

| Fixed settings | Trades | Wins | Net profit | Net at 2¢ slippage |
| --- | ---: | ---: | ---: | ---: |
| Contrarian finalist | 50 | 13 | +$11.78 | +$4.94 |
| Shrinkage finalist | 85 | 5 | −$151.65 | −$151.61 |
| Favorite finalist | 60 | 49 | −$19.48 | −$17.38 |
| Quarter-Kelly favorite | 64 | 51 | −$41.05 | −$32.45 |
| Original contrarian | 153 | 14 | −$322.59 | −$230.07 |

Both engines reconciled 722 trade records across ten ledgers, including the reruns at higher slippage. Each baseline uses 1¢ slippage per contract and starts with $500. The stress reruns can change trade counts, position sizes and which trades fit the risk budget. Brier scores for all five forecasts exceeded the quote midpoint's score of 0.12292 on this sample. Higher scores mean larger squared forecast errors.

The public file `docs/replication.json` contains aggregate counts, category results and the checksum of the additional data. Individual simulated positions remain in the local file `dist/replication.json`.
