# Public insider transaction screen

The screen uses the SEC's [latest ownership feed](https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=4&owner=only&count=100&output=atom) and complete public submissions in EDGAR. It shows disclosures by people and entities reporting their ownership. A transaction alone does not establish improper conduct or predict a related market outcome.

## Read the snapshot

The December 29, 2026 snapshot has an SEC feed timestamp of 20:20:20 UTC. Its 100 entries refer to 50 distinct filings. The screen retained 21 eligible transaction lines from 16 filings covering 11 issuers. Four lines were purchases and 17 were sales. Four lines occurred in filings with the Rule 10b5-1 checkbox marked. Fifty transaction lines were excluded, and one amended filing was quarantined. These counts describe a short rolling sample. They cannot establish daily totals or net insider sentiment.

- **Accepted** is the filing's SEC acceptance time. The script checks the timestamp and accession against the complete submission header. It converts the feed's explicit Eastern time offset to UTC. **Trade date** is the date in the non-derivative table. A trade may have taken place days or weeks before the filing.
- **Amount** is shares multiplied by reported price, rounded to cents. Rows are sorted by descending gross amount. For example, the [Darden Restaurants filing](https://www.sec.gov/Archives/edgar/data/940944/000122520826009879/0001225208-26-009879-index.htm) reports several sale lines in one document. The [MiMedx filing](https://www.sec.gov/Archives/edgar/data/1376339/000137633926000101/0001376339-26-000101-index.htm) reports a purchase. Follow the links to check footnotes, average prices, currency and related activity. The screen does not perform foreign-exchange conversion.
- **Buy and Sell** are Form 4 codes P and S. The [SEC instructions](https://www.sec.gov/files/form4.pdf) allow private transactions as well as open-market trades under these codes. Only positive-priced non-derivative P acquisitions and S dispositions are included. Grants, gifts, derivatives, exercises, tax withholding codes, equity swaps, missing prices and missing ticker symbols are excluded. A sale can still occur as part of an option exercise or tax transaction disclosed elsewhere in the filing.
- **Plan flag** reflects the filing's Rule 10b5-1 checkbox. A marked filing can include multiple transactions. An unmarked box does not prove a discretionary trade. The screener does not interpret free-text footnotes.
- **Role** combines reporting relationships listed on the document. Direct and indirect holdings are distinguished per transaction. The output omits reporting owner names, addresses and identifiers. One accession may cover multiple people or transactions. Separate accessions can still report the same underlying economic interest.
- **Corrections** are handled conservatively. The screen removes Form 4/A filings and original filings matching an amended issuer, reporter and period in the current sample. It does not reconstruct amendment histories, earlier pages, corrected dates or subsequent removals.

## Timing and use

The date filter retains only documents accepted by the selected cutoff. The difference between acceptance and public dissemination matters. A filing should enter a prospective study only after an actual observation or recorded publication time. This rolling feed is unsuitable for reconstructing what was public at an arbitrary historical instant. No SEC signal feeds the trading engine or counts toward a backtest.

## Refresh locally

Use Python 3.10 or newer. Set `SEC_USER_AGENT` to your own organization or project name and monitored contact address before routine refreshes, consistent with the [SEC fair access guidance](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data). The script defaults to a declared project identifier. It spaces requests at least 550 milliseconds apart, allows up to four in flight and stops on an access limit. Avoid parallel refreshes.

```sh
python3 scripts/filings.py
python3 -m unittest discover -s tests -p 'test_filings.py'
```

The first command replaces `docs/filings.json` locally after a complete successful refresh. The static hosted copy changes only on deployment. A failed refresh leaves the prior snapshot intact. Always check the displayed timestamp before using a snapshot.

Use `--out data/filings.json` to keep a separate private result. Use `--as-of 2026-12-29T19:00:00Z` to restrict the current sample by acceptance time. A cutoff earlier than all the entries raises an error. Use `--source-dir` for a locally archived Atom file named `feed.atom` alongside matching complete submissions named by accession with a `.txt` extension. Keep any original files private. The ordinary refresh processes them in memory.
