# Project specification

**Status** · Project selected. Architecture scaffolded.

## Hypothesis

Test whether a learned trading policy improves on a transparent residual mean-reversion baseline after trading frictions. Use one U.S. equity universe, daily decisions, one rolling PCA factor model and a common execution convention. The forecast or policy at each decision uses data available by that point.

## Evidence

The [authors' code and paper](reference/README.md) define the primary method. Secondary references can clarify methodology, data or implementation choices. Document each source alongside the decision it informs.

## Methodology

1. Build a historically eligible daily stock return panel with auditable data lineage.
2. Fit factor exposures and hedge weights on past information. Compute residual returns and convert trailing residuals into model inputs.
3. Establish a simple residual mean-reversion rule. Then implement the authors' convolutional transformer on the corresponding residual sequences.

## Portfolio and implementation

Apply the same eligible universe, exposure assumptions, gross limits, decision-to-fill lag and cost model to both policies. Track stock-level holdings, traded notional, trading and borrow costs, and realised exposures. Account for the underlying hedge trades when measuring turnover.

## Validation

Use chronological development windows and an untouched final holdout. Predeclare the sample boundaries, baseline, costs and primary comparison before reviewing holdout results. Report gross and net P&L, turnover, risk exposures, drawdown and a dependence-aware uncertainty estimate for the paired performance difference.

## Feasibility

The original authors' stock returns and characteristics are restricted. Record the data source, universe definition, timestamps, corporate-action policy, coverage and any gaps. If we use a substitute panel, describe the work as a methodology replication. Exact estimation windows, data source and fill assumptions remain open until the input audit is complete.

## Original extension

Compare the learned policy and the simple rule under identical portfolio and cost assumptions. Attribute the net difference to changes in gross performance, turnover and financing or borrow costs.
