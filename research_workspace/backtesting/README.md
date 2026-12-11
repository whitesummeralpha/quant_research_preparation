# Daily equities backtesting

The shared package is in `src/backtesting/`. The [weekly NSE project](../projects/weekly_nse/) contains the signal code, run configuration and sample target CSV. Run these commands from the repository root with Python 3.10 or newer.

```sh
python -m pip install -e "./research_workspace/backtesting[examples,test]"
python -m pytest research_workspace/backtesting/tests -q
cd research_workspace
python projects/weekly_nse/run.py --strategy momentum --output .backtest-runs/momentum
python projects/weekly_nse/run.py --strategy equal --output .backtest-runs/equal
python projects/weekly_nse/run.py --targets projects/weekly_nse/targets.example.csv --output .backtest-runs/manual
```

For notebook use from `research_workspace`, import `weekly_targets` from `projects.weekly_nse.run`, then call `run(bars, weekly_targets(bars, sessions, symbols, "momentum", 2), sessions, config)` with your bars, calendar, universe and engine `Config`.

The CLI defaults to downloading NSE files into `.backtest-cache/`. Use `--bars PATH` for a local CSV or a previous `bars.parquet`, or `--synthetic` for deterministic prices on the same calendar. Use `--cost-bps 0 10 25` to override the configured cost sweep. Each output path must be new. Keep caches, local input data and reports under the ignored `.backtest-cache/` and `.backtest-runs/` directories.

## Input contracts

| Input | CSV columns | Python equivalent |
| --- | --- | --- |
| Daily bars | `session,symbol,open,close,volume` | `dict[(date, str), Bar]` |
| Target weights | `decision_session,symbol,weight` | `dict[(date, str), float]` |

Dates are ISO `YYYY-MM-DD` exchange-local session labels. Supply a sorted, explicit session calendar to `run`. Each symbol needs one row per session, with a finite positive close and a finite positive open or a blank open (`None` in Python). Volume is optional unless a positive target is subject to the configured liquidity check. Volume is in shares and must be finite and nonnegative. CSV loaders reject duplicate keys. Missing rows, off-calendar rows and targets for unknown keys are errors. Provide the complete session calendar to detect missing sessions.

Weights are finite, nonnegative fractions of the portfolio. A zero weight exits the symbol. A session with any targets defines a full replacement portfolio, with omitted symbols set to zero. To request an all-cash rebalance, submit at least one explicit zero that day. On a session without new targets, the book keeps its holdings unless an earlier rebalance is pending.

## Simulation and reports

- The engine takes targets after the decision close and values the existing book at the next eligible open before sizing orders. If an open is absent for any held or positively targeted symbol, the entire rebalance waits for a complete open. A newer close decision supersedes a deferred rebalance. Order status is logged, including any unfilled rebalance at the end.
- The optional liquidity screen uses decision-close price times that session’s volume as a traded-value proxy. It zeros positive weights below the threshold. The engine then caps individual weights and proportionally reduces the basket to the gross limit. These are target limits against pre-cost opening equity. Realized exposure can drift with costs and prices. Adjusted proposed weights are recorded.
- The engine uses fractional long-only shares, immediate settlement and no leverage. Sells fund buys. If fees make the buys unaffordable, the engine scales buys proportionally and records both requested and filled quantities. Fees are a single configurable rate on each fill’s absolute traded notional. Optional fixed slippage raises buy prices and lowers sell prices relative to the open. The ledger reports the reference open, fill price, fee, and slippage separately. The model assumes no market impact, partial liquidity fills, taxes beyond the fee proxy, or interest.
- Gross results come from a separate simulation with fees and slippage set to zero of the same targets. Net equity is cash plus holdings marked at the session close. Turnover is buy-plus-sell notional divided by pre-trade opening equity, summed across sessions. Drawdown uses the running net-equity peak, including starting cash. Daily exposure is the close value of holdings divided by net equity. Supply a positive benchmark level for every session to report benchmark returns, rebased to the first close.
- Each scenario saves normalized input bars as Parquet, plus target, benchmark, order, fill, holdings, risk-adjustment and daily CSVs. `run.json` records the source, settings, code hashes and summary. The sample benchmark buys the same three names at equal weight at the first eligible rebalance and holds them at zero cost.

## NSE example

The example selects INFY, RELIANCE and TCS in the EQ series from 2 January through 14 February 2025, including the [1 February special session](https://nsearchives.nseindia.com/content/circulars/CMTR65729.pdf). This is a hand-picked fixed universe of surviving large caps, so results may have survivorship and selection bias. Both strategies use the last scheduled session of each ISO week after 20 prior sessions. Momentum equally weights the top two by close-to-close return over 20 sessions. Equal weight uses all three proposed at one-third each. A decision on the final date is retained as unfilled.

The adapter reads NSE’s [CM-UDiFF Common Bhavcopy Final](https://www.nseindia.in/all-reports) and caches the original daily ZIPs. It uses reported open, close and volume. Prices are unadjusted. The engine does not account for splits, bonuses, dividends, rights, symbol changes, or delistings. Choose a window free of relevant actions or supply a consistently adjusted local series and document its treatment. For liquidity thresholds, keep price and volume on compatible scales.

## Verification

Both strategies and the sample target CSV ran on 33 public NSE sessions under 0, 10 and 25 bps. At 10 bps, momentum returned −2.7073% net (₹200.35 total costs), equal weight returned −1.4258% net (₹101.28 costs), and the buy-and-hold benchmark returned −1.3232%. The regression suite passed six checks. Replaying the 10 bps momentum scenario from its saved bars and target CSV reproduced the daily, trade, holdings, adjustment and order files byte for byte.

For the first momentum rebalance, the 1 February decision proposed 50% RELIANCE and 50% TCS. Both passed the configured limits and liquidity screen. On 3 February, opening prices were ₹1,251.00 and ₹4,030.90. Starting with ₹100,000 cash, each leg targeted ₹50,000 and traded ₹50,000 / 1.001 = ₹49,950.05 after reserving fees. The executed quantities were 39.928097 RELIANCE and 12.391786 TCS shares. Fees were ₹49.95 per trade, leaving ₹0 cash. At closes of ₹1,245.90 and ₹4,068.65, the independent mark was ₹100,164.26, for net P&L of ₹164.26. The zero-cost book marked at ₹100,264.42.

## Compare execution assumptions and benchmark-relative risk

```sh
python projects/weekly_nse/run.py --strategy momentum --cost-bps 0 10 25 --slippage-bps 0 5 15 --output .backtest-runs/momentum-stress
```

Run from `research_workspace`. This runs every fee/slippage pair and saves each
scenario separately. These inputs are research assumptions. One basis point
is 0.01% of the reference price for slippage, or of fill notional for fees.
The existing `cost` and `total_cost` fields report fees. The summary also
reports slippage and combined execution costs. The difference between the
gross and net books can reflect changed position sizes as well as costs.

The shared summary reports annualized net volatility, tracking error and
information ratio using 252 sessions and sample standard deviation. It
excludes the initial session because there is no prior session within the run.
Benchmark-relative metrics use daily net returns minus benchmark returns.
Unavailable values are null, including the information ratio when tracking
error is zero.

## Public infrastructure comparison

| Source | Application here |
| --- | --- |
| [vectorbt](https://vectorbt.dev/api/portfolio/base/) | Follow its distinction between transaction fees and adverse fill-price slippage while retaining the dated target-weight interface. |
| [Qlib](https://github.com/microsoft/qlib/blob/main/qlib/contrib/evaluate.py) | Follow its benchmark-relative evaluation pattern. Qlib's model and factor pipeline can supply weights through the existing CSV interface. |
| [OpenBB](https://docs.openbb.co/odp/python/reference/equity/price/historical/) | Provider-specific bars can enter through the existing local CSV adapter after normalizing session, symbol, open, close and volume. The included example uses NSE UDiFF cash-equity files. |
| [Riskfolio-Lib](https://github.com/dcajasn/Riskfolio-Lib) | Portfolio optimization belongs upstream of execution. Export the resulting allocations as dated targets. |

## Plug in another signal

Any notebook or Python script can emit a weight mapping or export the same rows to CSV. This third signal allocates 40% to INFY on the first close and leaves the rest in cash.

```python
from backtesting import Config, load_bars, run

bars = load_bars("daily_bars.csv")
sessions = sorted({session for session, _ in bars})
weights = {(sessions[0], "INFY"): 0.40}
for bps in (0, 10, 25):
    result = run(bars, weights, sessions, Config(cost_bps=bps, position_limit=0.50))
    print(result["summary"])
```

Use the supplied exchange calendar for production-quality replay. The snippet infers sessions from a CSV assumed to be complete.
