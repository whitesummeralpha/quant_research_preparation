# Systematic alpha research catalogue

Research date 29 November 2026.

The catalogue contains 45 research and implementation resources, 18 data sources, 12 affiliation records, and 6 ranked project ideas. The workbook stores each publication once, and the pipeline, code, data, affiliation and project sheets reference stable IDs. The CSV contains the publication register as a single table.

## Best starting project

Build the daily NSE single-stock futures portfolio if the goal is to demonstrate research through execution. The central question is whether cost-aware signal combination survives lot rounding and both legs of contract rolls. Establish actual contract coverage and effective lots before committing to a sample. Treat market impact and spreads as sensitivity parameters until there is defensible local calibration. [R01](https://doi.org/10.1093/rfs/hhz085), [R02](https://onlinelibrary.wiley.com/doi/10.1111/jofi.12080), [R03](https://www.aqr.com/insights/research/working-paper/trading-costs-of-asset-pricing-anomalies), [R04](https://www.nseindia.in/static/products-services/equity-derivatives-contract-specifications), [R05](https://www.nseclearing.in/clearing-settlement/equity-derivatives/securities-transaction-tax), [R21](https://stanford.edu/~boyd/papers/cvx_portfolio.html) [D01](https://www.nse.in/all-reports-derivatives), [D02](https://www.nseclearing.in/clearing-settlement/equity-derivatives/corporate-actions-adjustment), [D03](https://www.nseindia.com/static/invest/first-time-investor-sebi-turnover-fees-stt-other-levies)

For a public-data milestone, start with multi-alpha selection on Chen–Zimmermann and JKP releases. Use the security-level panel or a documented substitute only when testing order netting and capacity. [R10](https://doi.org/10.1561/104.00000112), [R11](https://onlinelibrary.wiley.com/doi/10.1111/jofi.13249), [R12](https://onlinelibrary.wiley.com/doi/full/10.1111/jofi.12883), [R24](https://onlinelibrary.wiley.com/doi/abs/10.1111/1468-0262.00152), [R25](https://www.tandfonline.com/doi/abs/10.1198/073500105000000063)

## Research routes

| Workflow | Source chain | Vocabulary |
|---|---|---|
| Daily equity futures | [R01](https://doi.org/10.1093/rfs/hhz085), [R02](https://onlinelibrary.wiley.com/doi/10.1111/jofi.12080), [R03](https://www.aqr.com/insights/research/working-paper/trading-costs-of-asset-pricing-anomalies), [R04](https://www.nseindia.in/static/products-services/equity-derivatives-contract-specifications), [R05](https://www.nseclearing.in/clearing-settlement/equity-derivatives/securities-transaction-tax), [R21](https://stanford.edu/~boyd/papers/cvx_portfolio.html) | Aim portfolio, partial adjustment, implementation shortfall, effective market lot, turnover netting, physical settlement |
| Residual equity stat arb | [R06](https://www.tandfonline.com/doi/abs/10.1080/14697680903124632), [R07](https://pubsonline.informs.org/doi/10.1287/mnsc.2022.03132), [R39](https://www.tandfonline.com/doi/full/10.1080/14697688.2010.481634), [R40](https://www.tandfonline.com/doi/full/10.1080/14697688.2017.1370122) | Eigenportfolio, residual portfolio, s-score, half-life, sparse basket, partial cointegration |
| Fundamental and ML alpha | [R10](https://doi.org/10.1561/104.00000112), [R15](https://academic.oup.com/rfs/article/33/5/2223/5758276), [R16](https://doi.org/10.1093/rfs/hhz123), [R18](https://arxiv.org/abs/2012.07149), [R19](https://doi.org/10.1016/j.jfineco.2019.05.001), [R41](https://link.springer.com/article/10.1057/s41260-021-00237-x), [R42](https://www.sciencedirect.com/science/article/pii/S0304405X21003743) | Conditional expected return, cross-sectional rank, adaptive group LASSO, IPCA, residualisation, rank IC |
| Portfolio choice | [R20](https://doi.org/10.1093/rfs/hhp003), [R21](https://stanford.edu/~boyd/papers/cvx_portfolio.html), [R22](https://academic.oup.com/rfs/article-abstract/22/5/1915/1592901), [R43](https://pubsonline.informs.org/doi/10.1287/opre.2017.1699) | Parametric portfolio policy, receding horizon, gross leverage, covariance shrinkage, turnover regularisation |
| Validation | [R24](https://onlinelibrary.wiley.com/doi/abs/10.1111/1468-0262.00152), [R25](https://www.tandfonline.com/doi/abs/10.1198/073500105000000063), [R26](https://academic.oup.com/rfs/article-abstract/29/1/5/1843824), [R27](https://scholarworks.wmich.edu/math_pubs/42/), [R28](https://onlinelibrary.wiley.com/doi/full/10.1111/jofi.12365), [R36](https://doi.org/10.3905/jpm.2014.40.5.094) | Reality Check, SPA, stationary bootstrap, false discovery, deflated Sharpe, publication decay |
| Cross-asset futures | [R29](https://www.aqr.com/Insights/Research/Journal-Article/Carry), [R30](https://doi.org/10.1016/j.jfineco.2011.11.003), [R31](https://spiral.imperial.ac.uk/entities/publication/358e362e-3968-492b-9a24-cb579828e358), [R32](https://doi.org/10.1093/rof/rfs019), [R38](https://www.sciencedirect.com/science/article/pii/S0378426615002009) | Ex ante carry, basis, storage, convenience yield, roll schedule, correlation-aware sizing |
| Text and alternative signals | [R08](https://onlinelibrary.wiley.com/doi/10.1002/wilm.10525), [R09](https://www.sciencedirect.com/science/article/pii/S0304405X26001066) | Headline polarity, event-time alignment, model vintage, incremental alpha |

## Evidence and reproducibility

Grades refer to the reproducible scope in the row. A includes substantial runnable pathways with accessible derived or example data. B includes detailed research plus code/deposit and obtainable inputs with the scope stated. C supports independent methods with a credible proxy or own experiment. D needs material access or methodological assumptions. E provides conceptual context. Grades are desk assessments. Code, datasets and historical strategies were not executed in this discovery task.

Some publisher endpoints blocked direct retrieval. The workbook distinguishes primary results accessible in the index from direct opens and unresolved checks. Working-paper PDFs can differ from journal versions. Figure-level metrics are omitted where the exact extract or version was unclear. Some sample dates and repository manifests require follow-up. See the search log for access constraints.

The firm and researcher records distinguish public activity descriptions, career history and direct research affiliations. The Valiance profile remains unresolved. The Millennium record is confined to public role context and the generic research families.

## Pipeline stages

1. Economic hypothesis and prediction target
2. Data sourcing
3. Point-in-time preparation and quality control
4. Feature engineering
5. Alpha construction
6. Statistical and ML modelling
7. Signal evaluation and selection
8. Multi-alpha combination
9. Risk modelling and exposure neutralisation
10. Portfolio construction and optimisation
11. Backtesting
12. Transaction costs and market impact
13. Out-of-sample validation and robustness
14. Performance and alpha attribution
