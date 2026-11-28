# Ranked quantitative research projects

Scores are editorial estimates out of 100 based on profile fit, methodological depth, data feasibility, executable portfolio design, and validation potential. They do not estimate returns or hiring outcomes. Each design below is a proposed extension.

| Rank | Project | Score | Main feasibility constraint |
|---:|---|---:|---|
| 1 | NSE single-stock futures multi-alpha portfolio | 93 | Highest relevance and contract-level public starting point. Spread, impact and historical lot completeness are gating items. |
| 2 | Equity statistical arbitrage with adaptive residual baskets | 90 | The original research panel is restricted. A public NSE version is a transfer test. |
| 3 | Point-in-time fundamental ML for neutral equities | 89 | High methodological depth. Free filing data are feasible; comprehensive historical security data are the gating item. |
| 4 | Multi-alpha allocation under costs and selection bias | 87 | Strong first milestone from public factors. Security-level evidence is needed for claims about trade netting. |
| 5 | Cross-asset futures carry, trend and positioning | 82 | Cross-asset transfer tests are strong. A broad contract-level claim depends on licensed depth and suitable open substitutes. |
| 6 | LLM news signal with time and model-vintage controls | 78 | Author supplement improves feasibility but exact headlines, model vintages and gated inputs constrain replication. |

## 1. NSE single-stock futures multi-alpha portfolio

**Hypothesis**  Richer information in combined reversal, relative momentum and basis/carry forecasts. The experiment asks whether the incremental forecast survives lot granularity, roll and turnover.

**Alpha construction**  Use contemporaneously eligible FUTSTK names and test 1/5-session future excess returns. Fit rolling regularised weights to winsorised sector-demeaned scores for 5-day residual reversal, skip-day relative momentum and annualised basis (F/S−1)×365/days. Define sign and timing before research.

**Data**  Dated FUTSTK and cash reports, expiries, settlement, effective lots, corporate actions and levy schedules. Mark unknown spread and impact as scenarios. Restrict sample to validated contiguous coverage. [D01](https://www.nse.in/all-reports-derivatives), [D02](https://www.nseclearing.in/clearing-settlement/equity-derivatives/corporate-actions-adjustment), [D03](https://www.nseindia.com/static/invest/first-time-investor-sebi-turnover-fees-stt-other-levies), [D14](https://www.nseindia.in/resources/historical-reports-capital-market-daily-monthly-archives)

**Portfolio**  Optimise expected P&L minus covariance risk and spread/impact costs. Constrain beta, sector, gross, margin and ADV. Convert rupee targets into signed integer contracts using price × effective lot size, then solve the residual neutrality problem. Roll into an actual listed contract with both legs charged. Exit before physical delivery unless modelling it.

**Validation**  Use next eligible execution price, daily mark-to-market, separate roll P&L, historical charges, preregistered splits and stationary-bootstrap confidence intervals. Compare equal blend, naive rounding, cost-aware rounding and no-trade buffers. Stress impact, margin and participation.

**Original extension**  Report the break-even cost and deployable capital by lot/regime. Decompose losses into signal, constraint, rounding, roll and fee effects. Compare continuous risk forecasts with realised integer portfolios.

**Source-to-stage map**  Contracts and effective dates R04/R05. Alpha mixing and decay R01/R02. Convex trading, continuous targets and costs R21, with empirical cost framing from R03. Buffering and contract-level research workflow R34.

**Research and implementation references**  [R01](https://doi.org/10.1093/rfs/hhz085), [R02](https://onlinelibrary.wiley.com/doi/10.1111/jofi.12080), [R03](https://www.aqr.com/insights/research/working-paper/trading-costs-of-asset-pricing-anomalies), [R04](https://www.nseindia.in/static/products-services/equity-derivatives-contract-specifications), [R05](https://www.nseclearing.in/clearing-settlement/equity-derivatives/securities-transaction-tax), [R21](https://stanford.edu/~boyd/papers/cvx_portfolio.html), [R34](https://www.harriman-house.com/authors/robert-carver/systematic-trading/9780857195005)

## 2. Equity statistical arbitrage with adaptive residual baskets

**Hypothesis**  Temporary residual dislocations after common risks are hedged. Compare simple mean reversion with models that can reject unstable spreads.

**Alpha construction**  Fit exposures in a trailing window, obtain e = r−Bf, compound residuals to a spread x, then estimate x(t+1)=a+b x(t)+ε. Compare OU z-scores with sparse mean-reverting baskets and a small convolutional model. Rank expected convergence relative to uncertainty.

**Data**  Daily exchange reports can support NSE cash/futures prototype. For US replication, use legally sourced prices with historical membership and delistings, and include realistic borrow if using cash equities. [D01](https://www.nse.in/all-reports-derivatives), [D06](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.HTML), [D14](https://www.nseindia.in/resources/historical-reports-capital-market-daily-monthly-archives)

**Portfolio**  Aggregate hedged residual legs into one risk-constrained book with sector and beta bounds; cap liquidity and gross; allow a no-trade region. Fit and screen hedge models before the decision date.

**Validation**  Walk forward on disjoint evaluation blocks. Keep formation, signal and execution timestamps separate. Track beta drift, half-life, net P&L, turnover, borrowing assumptions, stress months and SPA versus an OU benchmark.

**Original extension**  Estimate when residual half-life becomes too uncertain to pay for entry. Treat stress regimes and model fallback as a predeclared experiment. Attribute gains to spread selection versus sizing.

**Source-to-stage map**  Factor residuals and OU R06. Learned policies and official code R07. Candidate spread estimation R39/R40 and distance baseline R37. Coupled position constraints R21. Multiple-comparison validation R25.

**Research and implementation references**  [R06](https://www.tandfonline.com/doi/abs/10.1080/14697680903124632), [R07](https://pubsonline.informs.org/doi/10.1287/mnsc.2022.03132), [R13](https://doi.org/10.1093/rfs/hhs130), [R14](https://onlinelibrary.wiley.com/doi/full/10.1111/joes.12153), [R21](https://stanford.edu/~boyd/papers/cvx_portfolio.html), [R25](https://www.tandfonline.com/doi/abs/10.1198/073500105000000063), [R37](https://doi.org/10.1093/rfs/hhj020), [R39](https://www.tandfonline.com/doi/full/10.1080/14697688.2010.481634), [R40](https://www.tandfonline.com/doi/full/10.1080/14697688.2017.1370122)

## 3. Point-in-time fundamental ML for neutral equities

**Hypothesis**  Slow incorporation of observable fundamentals and conditional interactions. Test whether rankings add information beyond established value, quality and momentum.

**Alpha construction**  Define next-month residual return with exposures estimated at rebalance. Compute filing-age-aware value, operating profitability, accrual and revision features. Compare elastic net, group LASSO, gradient boosting and date-grouped rank loss. Use sector ranks and missingness flags.

**Data**  Start with public derived characteristics for a benchmark. For raw-data version use SEC as-filed filings and separately sourced security prices, delistings, corporate actions and borrow; use timestamped availability for each feature. [D04](https://www.openassetpricing.com/), [D06](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.HTML), [D07](https://www.sec.gov/search-filings/edgar-application-programming-interfaces), [D17](https://www.dropbox.com/scl/fo/lpeylen17m6war7t85vx3/h?dl=0&rlkey=s15hapv42v99c9ty7pwpnljbb), [D18](https://www.dropbox.com/scl/fo/z5r2qm0lsi1rnc3sop6mx/h?dl=0&rlkey=zis71edhnmygr3a4ftqzeupco)

**Portfolio**  Optimise forecast ranks with beta, sector and style exposure bounds plus turnover and shorting constraints. Compare residual labels, feature neutralisation and optimiser constraints in separate ablations.

**Validation**  Use expanding outer folds and forward-only tuning. Purge overlapping labels when testing overlapping horizons. Report rank IC, net risk-adjusted return, exposure drift, turnover and block-bootstrap intervals.

**Original extension**  Perform a release-time sensitivity test and compare incremental information across eras and market-cap bands. Use regional comparators as shape checks with local disclosure rules.

**Source-to-stage map**  Data and missingness R10/R44. Model tournament R15/R41/R42. Conditional selection R12/R16 and ranking R18. Latent risk R19. Individual holdings and simulated costs R21.

**Research and implementation references**  [R10](https://doi.org/10.1561/104.00000112), [R12](https://onlinelibrary.wiley.com/doi/full/10.1111/jofi.12883), [R15](https://academic.oup.com/rfs/article/33/5/2223/5758276), [R16](https://doi.org/10.1093/rfs/hhz123), [R18](https://arxiv.org/abs/2012.07149), [R19](https://doi.org/10.1016/j.jfineco.2019.05.001), [R21](https://stanford.edu/~boyd/papers/cvx_portfolio.html), [R41](https://link.springer.com/article/10.1057/s41260-021-00237-x), [R42](https://www.sciencedirect.com/science/article/pii/S0304405X21003743), [R44](https://academic.oup.com/rfs/article-abstract/38/3/803/7703273), [R45](https://onlinelibrary.wiley.com/doi/10.1111/jofi.13477)

## 4. Multi-alpha allocation under costs and selection bias

**Hypothesis**  Related candidate signals create redundant exposures and trades. Test whether selecting and allocating sleeves adds reliable incremental net returns.

**Alpha construction**  Estimate shrunk mean and covariance of sleeve returns. Solve net utility with turnover and exposure constraints. Compare equal risk, theme shrinkage, direct characteristic portfolio weights and candidate additions after double-selection tests.

**Data**  Use public derived factor series for allocator research. Move to stock-level scores and equity/futures transaction proxies to test cross-sleeve trade netting. [D04](https://www.openassetpricing.com/), [D05](https://jkpfactors.com/data), [D06](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.HTML)

**Portfolio**  Optimise positions from combined alpha signals under a shared risk and cost budget. Keep signal correlation, P&L correlation and trade overlap as separate measured quantities.

**Validation**  Use a registry covering all tried variants, untouched final block, SPA on benchmark-relative losses, deflated Sharpe as selection diagnostic, and region/regime holdouts. Report drift and turnover by sleeve.

**Original extension**  Compare sleeve-level allocation with instrument-level netting at the same risk. Attribute differences to netting, risk offsets and shifts in directional exposure.

**Source-to-stage map**  Candidate factor series R10/R11. Alpha weighting R01/R20 and reference allocator R22. Risk and trading costs R21. Selection-aware evaluation R12/R24/R25/R26/R27/R28/R36.

**Research and implementation references**  [R01](https://doi.org/10.1093/rfs/hhz085), [R10](https://doi.org/10.1561/104.00000112), [R11](https://onlinelibrary.wiley.com/doi/10.1111/jofi.13249), [R12](https://onlinelibrary.wiley.com/doi/full/10.1111/jofi.12883), [R20](https://doi.org/10.1093/rfs/hhp003), [R21](https://stanford.edu/~boyd/papers/cvx_portfolio.html), [R22](https://academic.oup.com/rfs/article-abstract/22/5/1915/1592901), [R24](https://onlinelibrary.wiley.com/doi/abs/10.1111/1468-0262.00152), [R25](https://www.tandfonline.com/doi/abs/10.1198/073500105000000063), [R26](https://academic.oup.com/rfs/article-abstract/29/1/5/1843824), [R27](https://scholarworks.wmich.edu/math_pubs/42/), [R28](https://onlinelibrary.wiley.com/doi/full/10.1111/jofi.12365), [R36](https://doi.org/10.3905/jpm.2014.40.5.094)

## 5. Cross-asset futures carry, trend and positioning

**Hypothesis**  Convenience yield and term premia may create carry. Trends and lagged investor positioning may explain when carry earns a premium.

**Alpha construction**  Estimate maturity-normalised calendar basis, lagged return sign and lagged COT z-score. Standardise within asset groups. Test incremental prediction and conditional interactions after predefining sign by contract convention.

**Data**  Validated daily individual maturities, contract metadata and dated COT releases. Public commodity archives can support a limited prototype. Full rates/FX contract chains require source verification. Use AQR factor returns for aggregate sanity benchmarks. [D08](https://alfred.stlouisfed.org/), [D09](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm), [D10](https://www.aqr.com/Insights/Datasets/Time-Series-Momentum-Factors-Monthly), [D12](https://ncdex.com/index.php/markets/bhavcopy), [D13](https://www.quantconnect.com/docs/v2/cloud-platform/datasets/quantconnect/futures)

**Portfolio**  Build long–short futures books with volatility targets, bucket caps and gross limits. Neutralise known currency or duration exposure when applicable. Charge liquidity-based roll and rebalance costs.

**Validation**  Freeze point-in-time rolls and release alignment. Walk forward by regime and leave-one-market-out. Stress roll slippage and split performance into signal return, roll, FX translation and costs.

**Original extension**  Compare realised calendar-spread P&L with continuous-series proxy and measure where the proxy changes model ranking.

**Source-to-stage map**  Carry and storage R29/R32. Trend R30/R31 and momentum–reversal interaction R38. Partial trade adjustment R02. Contract exposure limits and portfolio workflow R21/R34.

**Research and implementation references**  [R02](https://onlinelibrary.wiley.com/doi/10.1111/jofi.12080), [R21](https://stanford.edu/~boyd/papers/cvx_portfolio.html), [R29](https://www.aqr.com/Insights/Research/Journal-Article/Carry), [R30](https://doi.org/10.1016/j.jfineco.2011.11.003), [R31](https://spiral.imperial.ac.uk/entities/publication/358e362e-3968-492b-9a24-cb579828e358), [R32](https://doi.org/10.1093/rof/rfs019), [R34](https://www.harriman-house.com/authors/robert-carver/systematic-trading/9780857195005), [R38](https://www.sciencedirect.com/science/article/pii/S0378426615002009)

## 6. LLM news signal with time and model-vintage controls

**Hypothesis**  Delayed price response may depend on whether a text model identifies the issuer-specific news implication.

**Alpha construction**  Map a fixed prompt to a directional label and uncertainty. Compare with a dictionary baseline and a small supervised classifier. Test next-session residual returns and use first-seen timestamps, issuer mapping and novelty groups.

**Data**  Use author deposit first. Independent extension can use permitted SEC filings and public event metadata. Archive the prompt, weights/API version and model outputs. [D07](https://www.sec.gov/search-filings/edgar-application-programming-interfaces), [D11](https://gdeltproject.org/data.html), [D15](https://data.mendeley.com/datasets/f39x226htv/2)

**Portfolio**  Rank averaged nonduplicate scores, neutralise common exposures and cap event-day position size. Use next feasible execution.

**Validation**  Use forward-only live-like scoring, a predeclared training-cutoff integrity check, timestamp sensitivity, SPA versus lexical and market baselines, and event overlap diagnostics.

**Original extension**  Evaluate only disclosures after the model snapshot or train cutoff for clean prospective inference. Compare whether prior filing context adds incremental net value after latency.

**Source-to-stage map**  Headline signal and author deposit R09. Feature diversity benchmark R08. Independent validation and multiple testing R25/R26. Portfolio constraints and simulation R21.

**Research and implementation references**  [R08](https://onlinelibrary.wiley.com/doi/10.1002/wilm.10525), [R09](https://www.sciencedirect.com/science/article/pii/S0304405X26001066), [R10](https://doi.org/10.1561/104.00000112), [R21](https://stanford.edu/~boyd/papers/cvx_portfolio.html), [R25](https://www.tandfonline.com/doi/abs/10.1198/073500105000000063), [R26](https://academic.oup.com/rfs/article-abstract/29/1/5/1843824)
