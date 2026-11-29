# Predicting buyback acceptance

Run `python3 forecast_acceptance.py` from the project folder.

The pilot predicts **small-shareholder shares tendered divided by total shares the company offered to buy**. It fits ridge regression on log offer price and log shares offered, with a fixed penalty. Both inputs come from announced offer terms described in the linked deal filings. Nominal offer price is a weak liquidity and investor-access proxy. We still need to test better features.

Each held-out offer trains only on results publicly available earlier. The CSV uses a conservative availability date when the exact posting date has not been audited. The record date is the evaluation clock in this pilot. Building a trading test requires the decision timestamp before the last eligible buy and exact as-of provenance. The eight deals are a convenience sample, and the error comparison is a pipeline check.

## From demand to a trade

1. Build a consecutive deal panel with the original announcement, dated market prices, shares outstanding, ownership, volatility, liquidity, and results. Measure premium using the executable price and offer size relative to shares outstanding. Record missing fields and compare results across tax regimes. Keep later offer-letter information out of earlier forecasts.
2. Forecast tender demand by shareholder category. Compare a historical median with regularized regression and estimate prediction intervals on chronological holdouts.
3. Convert demand into a category-level acceptance proxy by dividing the available category quota by predicted category tendered shares and capping at 100%. The quota must be known or estimated using only information available at the decision. Individual allocation also depends on entitlement, extra shares submitted, rounding, and spillovers. Public category totals cannot identify exact investor-level fills. Use offer-specific allocation rules and report scenarios or validate against actual anonymized allocations if available.
4. Combine acceptance scenarios with correlated residual-price scenarios, fees and investor-specific taxes. Rank trades by expected net payoff subject to downside and capital-lockup limits. Compare against premium-only ranking with identical pricing and eligibility assumptions.

The pilot has no personal allocation forecast or trading performance estimate. The existing payoff replay remains the accounting layer for the eventual forecast.
