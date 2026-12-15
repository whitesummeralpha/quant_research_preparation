"""Compare three null hypotheses for Chan's futures momentum strategy."""

import argparse
import csv
from pathlib import Path

import numpy as np
from scipy.stats import norm


def momentum_entries(prices, lookback):
    entries = np.zeros(len(prices))
    entries[lookback:] = np.sign(prices[lookback:] - prices[:-lookback])
    return entries


def strategy_returns(entries, market_returns, holding, cost_bps=0):
    # Each signal contributes 1/holding for the next holding return intervals.
    window = np.ones(holding) / holding
    closing_exposure = np.convolve(entries, window, mode="full")[: len(entries)]
    returns = np.zeros(len(entries))
    returns[1:] = closing_exposure[:-1] * market_returns[1:]
    turnover = np.abs(np.diff(closing_exposure, prepend=0.0))
    return returns - turnover * (cost_bps / 10_000)


def hypothesis_tests(prices, lookback, holding, trials, rng, cost_bps=0):
    if prices.ndim != 1 or not np.all(np.isfinite(prices) & (prices > 0)):
        raise ValueError("Close prices must be a one-dimensional, finite, positive series.")
    if not 1 <= lookback < len(prices) - 1:
        raise ValueError("The lookback must leave at least two bars for signals and P&L.")
    if not 1 <= holding <= len(prices) or trials < 1:
        raise ValueError("Use a holding period within the sample and at least one trial.")
    if not np.isfinite(cost_bps) or cost_bps < 0:
        raise ValueError("Transaction costs must be finite and nonnegative.")

    market_returns = np.r_[0.0, prices[1:] / prices[:-1] - 1]
    entries = momentum_entries(prices, lookback)
    gross = strategy_returns(entries, market_returns, holding)
    observed = strategy_returns(entries, market_returns, holding, cost_bps)
    observed_mean = observed.mean()
    observed_std = observed.std(ddof=1)
    z_score = observed_mean / (observed_std / np.sqrt(len(observed))) if observed_std else np.nan

    iid_hits = 0
    timing_hits = 0
    for _ in range(trials):
        sampled = rng.choice(market_returns[1:], size=len(prices) - 1, replace=True)
        simulated_prices = np.r_[1.0, np.cumprod(1 + sampled)]
        simulated_entries = momentum_entries(simulated_prices, lookback)
        simulated = strategy_returns(simulated_entries, np.r_[0.0, sampled], holding, cost_bps)
        iid_hits += simulated.mean() >= observed_mean

        # Permute the signed entries together to preserve both counts.
        timed = strategy_returns(rng.permutation(entries), market_returns, holding, cost_bps)
        timing_hits += timed.mean() >= observed_mean

    # Include the observed draw in each Monte Carlo tail estimate.
    return {
        "Mean daily gross return": gross.mean(),
        "Mean daily net return": observed_mean,
        "Gaussian z statistic": z_score,
        "Gaussian one-sided p-value": norm.sf(z_score),
        "IID resampling p-value": (int(iid_hits) + 1) / (trials + 1),
        "Entry permutation p-value": (int(timing_hits) + 1) / (trials + 1),
    }


def synthetic_prices():
    rng = np.random.default_rng(42)
    shocks = rng.normal(0, 0.002, size=1_800)
    returns = shocks.copy()
    for i in range(1, len(returns)):
        returns[i] += 0.65 * returns[i - 1]
    return 100 * np.r_[1.0, np.cumprod(1 + returns)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices", type=Path, help="CSV with a close column in chronological order")
    parser.add_argument("--lookback", type=int, default=250)
    parser.add_argument("--holding", type=int, default=25)
    parser.add_argument("--trials", type=int, default=1_000)
    parser.add_argument("--cost-bps", type=float, default=0, help="One-way cost on net exposure changes")
    args = parser.parse_args()

    if args.prices is None:
        prices = synthetic_prices()
        source = "Seeded synthetic closes"
    else:
        with args.prices.open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            if "close" not in (reader.fieldnames or ()):
                parser.error("Price CSV must have a close column.")
            prices = np.array([float(row["close"]) for row in reader])
        source = str(args.prices)

    try:
        results = hypothesis_tests(
            prices, args.lookback, args.holding, args.trials, np.random.default_rng(7), args.cost_bps
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(source)
    for label, value in results.items():
        print(f"{label}: {value:.6g}")


if __name__ == "__main__":
    main()
