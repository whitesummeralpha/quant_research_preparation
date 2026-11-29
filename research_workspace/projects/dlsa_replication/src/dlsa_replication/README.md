# Independent implementation

Implement in research order. The boundaries below describe where code will go as each stage is needed.

| Module | Responsibility |
| --- | --- |
| `data/` | Daily panel, historical eligibility and input quality checks |
| `factors/` | Rolling PCA, residual returns and factor hedge weights |
| `features/` | Lagged residual windows and cumulative paths |
| `signals/` | Rules-based benchmark and learned trading policy |
| `portfolio/` | Aggregate residual trades into stock-level positions and measure exposure |
| `backtesting/` | Decision and fill timing, holdings, turnover, costs and P&L |
| `evaluation/` | Walk-forward splits, paired inference and diagnostics |
