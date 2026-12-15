# Independent strategy replication projects

The first project is [Deep Learning Statistical Arbitrage replication](dlsa_replication/README.md). Its workspace is set up for independent implementation. Use the catalogue's project_candidates.csv for future projects and start each with [the project specification template](templates/project_spec.md).

Ernie Chan’s *Algorithmic Trading* in Python has separate study plans and progress logs for [Garvit](chan_algorithmic_trading_Garvit/README.md) and [Harsh](chan_algorithmic_trading_Harsh/README.md).

Suggested per-project layout once selected:
- README.md and SPEC.md: hypothesis, sources and approved design.
- configs/: reproducible experiment settings.
- notebooks/: exploratory analysis.
- src/: reusable research functionality.
- tests/: financial correctness and statistical validation.
- results/: experiment metrics, figures and logs.
- data/README.md: data provenance and access instructions, not restricted raw data.

Create actual implementation folders only as needed. Do not start strategy implementation during literature discovery.
