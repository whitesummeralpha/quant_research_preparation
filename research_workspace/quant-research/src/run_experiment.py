"""Optional YAML-driven demonstration of the reusable research components."""
import argparse
from datetime import date, timedelta
import json
from pathlib import Path

import polars as pl
import yaml

from backtest.vectorized_engine import build_weights, simulate
from data_pipeline.loader import load_bars
from evaluation.diagnostics import factor_diagnostics, portfolio_summary
from features.alpha_engine import factors, forward_returns


def run(config_path: Path) -> dict:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    start = date.fromisoformat(str(config["start"]))
    end = date.fromisoformat(str(config["end"]))
    lookback = int(config["lookback"])
    warmup = start - timedelta(days=3 * max(lookback, 20))
    bars = load_bars(Path(config["data_root"]), region=config["region"], start=warmup, end=end)
    if bars.is_empty():
        raise ValueError("No market data. Run the ingestion CLI first.")
    full_features = factors(bars, lookback=lookback, factor=config["factor"],
                            min_median_dollar_volume=config["min_median_dollar_volume"])
    period = full_features.filter(pl.col("session") >= start)
    if period.is_empty():
        raise ValueError("No published bars in the experiment period")
    weights = build_weights(period, config["top_n"], config["weighting"])
    daily = simulate(period, weights, config["cost_bps"])
    labeled = forward_returns(period, config["horizons"])
    ic, decay = factor_diagnostics(labeled, config["horizons"], config["quantiles"])
    summary = portfolio_summary(daily)
    output = Path(config["output"])
    output.mkdir(parents=True, exist_ok=False)
    for name, table in {"weights": weights, "daily": daily, "factor_diagnostics": ic,
                        "ic_decay": decay}.items():
        table.write_csv(output / f"{name}.csv")
    (output / "summary.json").write_text(
        json.dumps({"settings": config, "summary": summary}, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/baseline_momentum.yaml"))
    args = parser.parse_args()
    print(json.dumps(run(args.config), indent=2))


if __name__ == "__main__":
    main()
