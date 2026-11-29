# Indian tender-buyback research

How much of a buyback premium survives when the company accepts only part of your position and you have to sell the rest in the market?

## Run the first historical replay

Requires Python 3.10 or newer. From this folder:

```sh
python3 replay.py
python3 replay.py --rates 0.2 0.4 0.6 --exit-prices 255 270 285 --costs 50
python3 -m unittest -v
```

The first command replays Genus Power's November 2026 offer using two public daily closing prices and hypothetical share acceptance rates. The second varies both the exit price and acceptance and includes ₹50 of illustrative costs. The final results are printed as a separate retrospective category benchmark. The reservation divided by valid tenders is an aggregate proxy. Actual individual acceptance can differ because the allocation uses entitlement and additional-share rules.

## Data and assumptions

- Use the original NSE or SEBI public announcement for the terms known before entry. Use post-buyback filings for outcome labels only. The included JSON records the specific sources.
- Genus Power's record date was October 30, 2026. The October 29 close is a modeled eligible-entry proxy, subject to settlement and broker eligibility. The November 18 close is an exit proxy after the November 17 settlement. Both prices are from a public daily price table.
- For a broader sample, use NSE cash-market bhavcopies where available and reconcile against public historical tables. Exchange archives, corporate actions, historical costs, taxes and individual eligibility still need deal-level verification.
- The default run is a mechanical replay with hindsight exit pricing and user-defined acceptance scenarios. A future forecast will require a training sample with publication dates and separate out-of-sample deals. The CLI never uses the category outcome to generate its scenarios. The user supplies total costs and is responsible for any investor-specific tax treatment.

## Paper-trade watch

Sukhjit Starch (SUKHJITS) [rescheduled a board meeting](https://nsearchives.nseindia.com/corporate/SUKHJIT1944_18112026184315_CTW_18112026.pdf) to December 2, 2026 to consider a buyback. Wait for approved terms, route, an official record date, and a verified last eligible buy session before recording any entry. Archive the forecast assumptions and decision timestamp before the outcome. FDC and Global Education already passed their November record dates and can be used to observe results.

## Research milestones

1. Audit a consecutive sample of offers and report missing announcement, price and result coverage.
2. Estimate acceptance using older offers and compare with a category-level median baseline. Estimate residual-price risk separately. Validate with chronological holdouts.
3. Compare deal ranking by expected net payoff against ranking by offer premium. Show realized scenario P&L, downside and sensitivity to costs.
