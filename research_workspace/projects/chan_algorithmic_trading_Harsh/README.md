# Algorithmic Trading in Python — Harsh

Study notes for Ernest P. Chan's [Algorithmic Trading: Winning Strategies and Their Rationale](https://drive.google.com/file/d/1M3gF2DNeqx8qBnZb9-7nhmoBcStZWciz/view) (Wiley, 2013). Page numbers below are the book's printed page numbers.

## Three-day study plan

Use [Harsh’s study log](LOG.md) to resume each session. Keep all edits for Harsh inside this directory. Run pytest from here to isolate the two studies.

Allow six focused hours each day. Use roughly two hours for reading, three for implementation and comparisons, and one for recall and notes. Keep an entry for each numbered example with its inputs, method, expected result, actual result, and any difference in data or assumptions.

| Day | Reading | Python practice | Checkpoint |
| --- | --- | --- | --- |
| 1 · Dec 15 | Preface and Chapters 1–3, pp. 1–86 | 1.1 and 2.1–2.8 and 3.1–3.3. Backtest timing and three null hypotheses. ADF, Hurst, variance ratio, half-life, cointegration, linear spreads, Bollinger bands, and Kalman hedge ratios. | Explain when an order can first earn P&L and identify which property each test measures. Walk through the automated execution section with a simulated order and fill. |
| 2 · Dec 16 | Chapters 4–5, pp. 87–132 | 4.1–4.4 and 5.1–5.4. Equity gaps, ETF/component arbitrage, daily and intraday long–short models, FX hedge weights and rollover, futures spot and roll returns, and calendar spreads. | Reconcile the position and cash flows for one equity basket, one currency pair, and one futures spread. |
| 3 · Dec 17 | Chapters 6–8 and Conclusion, pp. 133–189 | 6.1–6.2, 7.1–7.2, and 8.1–8.2. Time-series and cross-sectional momentum, opening gaps, earnings drift, constant leverage, and constrained allocation. | Compare mean reversion and momentum after costs and on a held-out period. Explain the effect of leverage on drawdown. |

The eight chapters contain 26 numbered examples. Use the [example checklist](EXAMPLES.md) to track each implementation and its historical reproduction. The [study specification](SPEC.md) describes how to validate the work. For formulas and workflows outside the examples, write one concrete check or explanation per section.

## Project layout

This study lives in `research_workspace/projects/chan_algorithmic_trading_Harsh/` alongside the repository's replication projects. Follow the book's numbering in `src/` and keep financial correctness checks in `tests/`. Put data sourcing and reproduction instructions in `data/README.md`. Add project notebooks and result files as exercises need them.

The shared `research_workspace/backtesting/` engine models long-only daily cash equities with next-open execution. The vectorized equity simulator in `research_workspace/quant-research/` has its own portfolio and trade accounting. The futures exercise uses signed futures exposure normalized by the holding window and close-to-close returns. Its accounting lives in the study code. The top-level `study_material` directory is an external Git submodule.

## Start with Example 1.1

Read Chapter 1 through Example 1.1 on pp. 18–21. The example relies on the strategy shown in Example 6.1 on p. 138. Open [the Python implementation](src/ch01_backtesting/example_01_01.py) and run the synthetic demo from this directory.

```bash
python -m pip install -r requirements.txt
python -m src.ch01_backtesting.example_01_01 --trials 1000
python -m pytest -q
```

The input defaults to a seeded synthetic series with positively autocorrelated returns. See [data and reproduction notes](data/README.md) for the CSV input format and the historical replication requirements. The demo uses IID empirical resampling for the second null. The MATLAB implementation uses a fitted Pearson distribution. The Gaussian p-value uses the independence assumption for daily strategy returns, which can fail when positions overlap.

Set `--cost-bps 5` to charge five basis points when net exposure changes by one unit. Each simulated strategy pays the same rate at the close. The hypothesis tests use net returns at the configured rate, which defaults to zero for the book exercise.

1. With closes `100, 103, 102, 106, 105`, a two-bar lookback, and a two-bar holding period, compute the signals, closing positions, and first nonzero strategy return by hand.
2. Run the demo with `--lookback 20 --holding 5`. At 1,000 trials the p-values are about 0.015, 0.199, and 0.033. Describe what each null preserves and what it removes. Explain why changing the null can change the conclusion.
3. In the printed entry-permutation fragment, trace where the position starts, where the assignments write, and which variable the return calculation uses. Compare that with the Python function's use of a fresh position for every draw.
4. Replace the first synthetic return that comes after a newly formed signal with a sharp reversal. Predict the effect on P&L using the lagged position and check it in Python.
