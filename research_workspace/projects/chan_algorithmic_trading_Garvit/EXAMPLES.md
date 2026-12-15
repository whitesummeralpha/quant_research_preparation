# Example checklist

Check an example off after running its Python implementation and explaining the result. When using substitute data, record the substitution and track the historical comparison separately.

## Day 1

- [ ] 1.1 Futures momentum hypothesis tests. Compare the three null hypotheses and verify signal-to-return timing. The Python synthetic demo and accounting checks are ready. Historical reproduction and the fitted Pearson null are pending.
- [ ] 2.1 ADF. Compare unit-root decisions for a stationary process and a random walk, then apply the book's USD/CAD settings.
- [ ] 2.2 Hurst exponent. Check how the estimated slope changes with lag range.
- [ ] 2.3 Variance ratio. Compare variance growth over several return horizons.
- [ ] 2.4 Half-life. Fit changes against the lagged level and interpret the sign of the coefficient.
- [ ] 2.5 Linear mean reversion on one series. Reconcile the rolling signal, signed position, and subsequent return.
- [ ] 2.6 CADF. Estimate a hedge ratio and test whether the fitted residual is stationary.
- [ ] 2.7 Johansen. Inspect rank decisions and normalize an eigenvector into hedge weights.
- [ ] 2.8 Linear portfolio mean reversion. Reconcile the return of the spread with the P&L and capital of the underlying legs.
- [ ] 3.1 Price spread, log spread, and price ratio. Compare their signals and the implied positions.
- [ ] 3.2 Bollinger bands. Trace entry, holding, and exit through a threshold crossing.
- [ ] 3.3 Kalman filter. Compare the predicted spread and innovation with the updated hedge estimate.

## Day 2

- [ ] 4.1 Buy on gap. Confirm when the threshold and eligible universe become known.
- [ ] 4.2 SPY versus its components. Reconcile the two legs and check constituent history.
- [ ] 4.3 Daily equity long–short. Check cross-sectional demeaning, gross normalization, and lagged weights.
- [ ] 4.4 Intraday equity long–short. Match the weights from relative overnight returns to the open-to-close holding interval.
- [ ] 5.1 FX pair using a Johansen eigenvector. Align dates and reconcile the hedge across currency legs.
- [ ] 5.2 AUD/CAD with rollover interest. Reconcile the signed funding cash flows.
- [ ] 5.3 Spot and roll returns. Fit the term structure model against known synthetic parameters.
- [ ] 5.4 Calendar spread mean reversion. Verify contract leg signs and expiry handling.

## Day 3

- [ ] 6.1 TU momentum. Reuse the Chapter 1 signal code and compare APR, Sharpe ratio, and drawdown with Table 6.2.
- [ ] 6.2 Cross-sectional equity momentum. Check ranked membership and overlapping holdings.
- [ ] 7.1 FSTX opening gap. Trace long and short P&L from open to close and check the sign in the printed formula.
- [ ] 7.2 Post-earnings announcement drift. Verify the first tradable session using the announcement timestamp.
- [ ] 8.1 Constant leverage. Reconcile exposure and equity after a sequence of gains and losses.
- [ ] 8.2 Constrained allocation. Compare the optimal constrained weights with proportional scaling of unconstrained weights.
