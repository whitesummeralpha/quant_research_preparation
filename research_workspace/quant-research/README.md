# Global equities research infrastructure

The daily job collects data, archives vendor responses, validates completed
sessions, and publishes queryable daily bars. It runs independently of any
strategy. The optional experiment shows how a separate research project can
consume the published data.

## Install and collect real data

From this directory with Python 3.11 or later:

```sh
python -m pip install -r requirements.txt
python -m pytest -q
equity-ingest --mode full --config configs/universe.yaml --data-root data
equity-ingest --mode incremental --config configs/universe.yaml --data-root data
```

Use `python -m data_pipeline.ingest` if the console command is unavailable.
Use `python -m venv .venv` if you want an isolated local environment. The daily
cloud schedule and regional discovery run through GitHub Actions. The local
ingestion command returns nonzero for failed symbols. Query the `runs` and
`events` tables in `data/metadata.db` for status and adjustment-repair history.

## Use the resulting data

From Python:

```python
from datetime import date
from pathlib import Path
from data_pipeline.loader import load_bars

bars = load_bars(Path("data"), region="US", symbols=["AAPL", "MSFT"],
                 start=date(2025, 1, 1), end=date(2025, 12, 31))
print(bars.select("symbol", "timestamp", "raw_close", "adj_close", "volume").tail())
```

Inputs are cached as immutable symbol-level vendor exports in `data/raw/`.
Processed files use stable paths at
`data/processed/1d/{region}/year=YYYY/month=MM/data.parquet`. The updater writes each
changed partition in sorted order with Zstandard compression. When incoming
rows match their stored values, they retain the original observation time and
the partition is untouched. Corporate-action revisions can update older years.
Departing partition versions are retained in the local ignored `data/.history/`
directory. Published revisions can be recovered from Git history.

The repository workflow runs daily at 05:30 UTC and can be run manually.
It checks configured and enrolled symbols and commits Parquet and SQLite only
after DuckDB verification passes. The Actions checkout provides the data
state for the next run. For a regional rebuild, run:

```sh
equity-ingest --backfill-region IN,JP --start-date 2015-01-01
```

Incremental mode requests a five-calendar-day overlap and upserts on symbol
and UTC timestamp. A changed adjustment ratio, changed corporate-action
fields, or a newly reported split/dividend triggers a full-history fetch.
A change of provider also requires a complete replacement of stored sessions.
Missing recent expected sessions after the publication grace period, and
repairs that would remove stored observations, fail visibly.

A timezone-aware `as_of` argument queries the latest archived partition
versions available by that time. It cannot reconstruct revisions before
collection began. The snapshot timestamp records the ingestion run time.
Yahoo's un-auto-adjusted vendor close is stored as `raw_close`; vendor
conventions can still reflect historical split adjustments. Stooq serves an
adjusted-only fallback series. Its raw close and volume are deliberately
null, so those rows cannot pass the raw dollar-volume screen. Tiingo is
optional and requires an independently eligible account and `TIINGO_TOKEN`.
The default workflow requires no API key. The US route tries Tiingo, Stooq,
then Yahoo. Europe and Japan try Stooq when a symbol has a verified Stooq
mapping, followed by Yahoo. For recent Indian sessions the router downloads
one NSE cash-equity Bhavcopy per date and combines official raw OHLC and
volume with Yahoo adjustments. Long India backfills use Yahoo directly.
The remaining markets use threaded Yahoo batches with a reusable session.
The router prefers a complete raw-and-adjusted series to an adjusted-only
fallback. Stooq does not supply raw OHLC or volume through this adapter.

The workflow accepts `TIINGO_API_KEY` for instruments with Tiingo mappings.
It exposes an optional `JQUANTS_REFRESH_TOKEN` for future integration; no
J-Quants provider is implemented. Data availability, retention, limits, and
reuse rights depend on each source. `provider_source` records which feed(s)
supplied the bar. `currency` identifies the major unit and
`quote_multiplier` converts native prices into it.

The NSE and Japan feeds accept historical vendor dates with positive volume
when the configured calendar disagrees. Their UTC close is inferred using
the exchange time zone and normal close applicable on the date. Those dates
are logged in SQLite. Recent expected sessions still undergo coverage checks.
The per-symbol liquidity threshold is in local
quote units. The UK quote-unit convention can differ by ticker. The sample
does not use FX conversion or maintain point-in-time index membership.

## Listing inventory and liquidity

The workflow runs independent market jobs for US, CA, BR, UK (stored as GB),
DE, FR, NL, CH, IN, JP, HK, CN, KR, TW, AU and SG. A single writer merges
completed shards into SQLite and publishes the checked monthly Parquet files.
Missing or failed shards retain their previous published data.

US and India use exchange directories, Japan uses the JPX listed-issues
workbook, and the other configured markets use FinanceDatabase mapped by
listing suffix. Coverage depends on the directories and provider histories.
There is no ingestion liquidity gate. Raw NSE Bhavcopy batches have no
per-ticker admission cap. Unadjusted-only rows remain available for research
and are excluded from return runs until adjusted prices arrive. Other markets
resume up to 250 history requests per region per run using SQLite checkpoints.
A symbol that disappeared from a current directory retains its published
history.

Use **Actions ? Full equity backfill** for the next historical batch. This
includes adjusted history for NSE listings and Tiingo-supported delisted US
stocks with a last date in 2015 or later. Tiingo history requires a working
`TIINGO_API_KEY`. Historical runs are resumable, and each can leave candidates
pending or record provider errors.

`adv_20d` at t is the median traded value over the 20 preceding bars.
`in_universe` also requires the previous bar's price to pass the market floor.
These columns are for strategy selection. They do not determine which rows
are written. UK quotes in pence use an explicit 0.01 multiplier.

## Optional research example

### NSE weekly momentum baseline

From this directory, with the report dependencies installed, run:

```sh
python run_experiment.py --config configs/nse_momentum_baseline.yaml
```

The config starts with INR 10 million, ranks 20-session adjusted returns at
each completed week's final published NSE close, and buys up to 15 eligible
names at the next published open. Targets are equal-weighted up to 10%.
The engine prices fractional shares on the adjusted basis, applies a flat
15 bps one-way fee, and marks equity at adjusted close. The fill timestamp
uses the configured regular open unless a special-session override is supplied.

The report includes the trade ledger, daily holdings and equity, a log of
blocked or scaled orders, an equal-weight benchmark of the same eligible
universe, fee sensitivity, year-by-year attribution, and HTML reports.
`input_manifest.json` records the hashes of the NSE Parquet inputs.
The engine requires an adjusted open for a fill. The published history has
uneven backfill coverage and is subject to listing and survivorship bias.
For Actions, use `configs/nse_momentum_baseline.yaml` with region `IN`.

For a rebuilt official NSE snapshot, register its DuckDB views and point
`configs/nse_pit_momentum.yaml` at that database. It uses the dated top-500
turnover universe and keys custody by persistent security ID. After five
missing exchange sessions, the ledger books a modeled terminal sale at the
last adjusted close less the configured haircut. The last quoted date and
the later confirmation date are recorded separately. Modeled exit proceeds
are available only at confirmation. This rule can also catch a suspension,
so the transaction flag alone does not certify a delisting or actual proceeds.

### Factor experiments

On GitHub, open **Actions → Run equity backtest → Run workflow** and select a
config and region list. Results are downloadable for 30 days. Setting
`commit_results` also publishes metrics and the Markdown summary to Git.
Use `pip install -e '.[reports]'` for local HTML generation. The full CLI is
`python run_experiment.py --config configs/baseline_momentum.yaml --regions ALL`.
It writes the QuantStats tear sheet, alpha diagnostics, CSVs, metrics JSON,
and summary under a timestamped `experiments/` directory. Quantile spread
compounding uses only the one-session horizon to avoid overlap.

The daily workflow produces a plain-text and HTML digest after the data job.
Set the repository Actions secrets `SMTP_USERNAME` and `SMTP_PASSWORD` to the
Gmail sender address and its app password. The digest is sent to
`whitesummeralpha@gmail.com`. Without both secrets GitHub still produces a
downloadable preview. Net added rows are the change in database row count,
and an inactive listing is one removed from the monitored current directory.

```sh
equity-experiment --config configs/baseline_momentum.yaml
```

The runner loads and ranks one market at a time, using its own session clock.
The weights CSV contains nonzero allocations. Recent bars warm up the rolling
features. Cross-sectional ranks include only assets meeting the trailing
20-bar median price-times-volume threshold. Forward labels are computed
separately for diagnostics. The output includes target weights, daily
returns and costs, per-session Rank IC and quantile spreads, mean IC by
horizon, and summary metrics. Use a fresh output directory per run.

The vectorized simulator applies timestamp-t targets to the next
close-to-close return. This models a frictionless decision at the close
before applying flat costs. A signal using the final closing print cannot
assume a real fill at that same print. The simulator uses drift-adjusted
turnover and a proportional fee approximation. Dollar-neutral sizing is a
research tool and does not model borrow, financing, margin, or short-sale
constraints. Use the dated weight output as an interface to an event-driven
simulator when you need executable order timing.

Daily data and analytics are implemented. Intraday ingestion and
session-close flattening, a general Qlib expression language, an exchange
order simulator, historical constituent membership, model training,
volatility targeting, and HTML tear sheets are outside this version.

## Reference designs

- [Microsoft Qlib](https://github.com/microsoft/qlib) for configuration-driven workflows.
- [yfinance](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html) for daily downloads.
- [DuckDB Parquet](https://duckdb.org/docs/stable/data/parquet/overview) and [Polars](https://github.com/pola-rs/polars) for storage queries and columnar analytics.
- [Alphalens Reloaded](https://github.com/stefan-jansen/alphalens-reloaded) and [QuantStats](https://github.com/ranaroussi/quantstats) for evaluation conventions.
- [NautilusTrader](https://github.com/nautechsystems/nautilus_trader) as a future event-driven integration target.
