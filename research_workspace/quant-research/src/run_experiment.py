"""Run a YAML-configured factor backtest and write portable research reports."""
import argparse
from datetime import UTC, date, datetime, timedelta
from html import escape
import json
from pathlib import Path
import re

import polars as pl
import yaml

from backtest.vectorized_engine import build_weights, simulate_listings
from data_pipeline.loader import available_regions, load_bars
from evaluation.diagnostics import factor_diagnostics, portfolio_summary
from features.alpha_engine import factors, forward_returns

HORIZONS = [1, 2, 5, 10, 20]


def combine(regional: dict[str, pl.DataFrame]) -> pl.DataFrame:
    # Fixed equal regional allocations at each UTC date. Closed sleeves earn zero.
    return (pl.concat(list(regional.values())).with_columns(pl.col("timestamp").dt.date().alias("day"))
            .group_by("day").agg([
                (pl.col(name).sum() / len(regional)).alias(name)
                for name in ("gross_return", "net_return", "turnover", "cost")
            ]).sort("day")
            .with_columns(pl.col("day").cast(pl.Datetime("us", "UTC")).alias("timestamp"),
                          (1 + pl.col("net_return")).cum_prod().alias("equity")))


def cell(value) -> str:
    return "?" if value is None else f"{value:.4f}" if isinstance(value, float) else str(value)


def table(records: list[dict]) -> str:
    if not records:
        return "<p>No eligible observations.</p>"
    keys = list(records[0])
    head = "".join(f"<th>{escape(key)}</th>" for key in keys)
    body = "".join("<tr>" + "".join(f"<td>{escape(cell(row[key]))}</td>" for key in keys)
                   + "</tr>" for row in records)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _reports(output: Path, daily: pl.DataFrame, portfolio: dict, decay: pl.DataFrame,
             spread: pl.DataFrame, warnings: list[str], title: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    import pandas as pd
    import quantstats as qs
    from io import StringIO

    returns = pd.Series(daily["net_return"].to_list(), index=pd.DatetimeIndex(
        daily["timestamp"].to_list()).tz_localize(None), name=title)
    tear_path = output / "tearsheet.html"
    qs.reports.html(returns, output=str(tear_path), title=title, figfmt="svg")
    offline_html = re.sub(r'<link\b[^>]*rel=["\']shortcut icon["\'][^>]*>', "",
                          tear_path.read_text(encoding="utf-8"), flags=re.I)
    tear_path.write_text(offline_html, encoding="utf-8")
    rows = [dict(region=region, **summary) for region, summary in portfolio.items()]
    decay_rows = decay.to_dicts()
    svg = ""
    if not spread.is_empty():
        figure, axis = plt.subplots(figsize=(9, 3))
        for (region,), group in spread.group_by("region", maintain_order=True):
            axis.plot(group["timestamp"].to_list(), group["cumulative_spread"].to_list(), label=region)
        axis.set_title("Compounded one-session high-minus-low quantile spread")
        axis.legend()
        figure.tight_layout()
        buffer = StringIO()
        figure.savefig(buffer, format="svg")
        plt.close(figure)
        svg = buffer.getvalue().split("<svg", 1)[-1]
        svg = "<svg" + svg
    notes = "".join(f"<li>{escape(note)}</li>" for note in warnings)
    (output / "alpha_diagnostics.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Alpha diagnostics</title>'
        '<style>body{font:15px system-ui;margin:2rem}table{border-collapse:collapse}'
        'td,th{padding:.35rem;border:1px solid #ddd;text-align:right}svg{max-width:100%}</style>'
        f'<h1>{escape(title)}</h1><ul>{notes}</ul><h2>Portfolio metrics</h2>{table(rows)}'
        f'<h2>Rank IC decay</h2><p>ICIR = mean daily rank IC / sample standard deviation.</p>'
        f'{table(decay_rows)}<h2>One-session quantile spread</h2>{svg}',
        encoding="utf-8",
    )
    headings = ["region", "sharpe", "sortino", "cagr", "max_drawdown", "calmar", "mean_daily_turnover"]
    summary = [f"# {title}", "", "| " + " | ".join(headings) + " |",
               "| " + " | ".join(["---"] * len(headings)) + " |"]
    summary += ["| " + " | ".join(cell(row[key]) for key in headings) + " |" for row in rows]
    summary += ["", "## Rank IC by horizon", "", "| Region | Horizon | Mean Rank IC | ICIR |",
                "| --- | ---: | ---: | ---: |"]
    summary += [f"| {row['region']} | {row['horizon']} | {cell(row['mean_rank_ic'])} | {cell(row['icir'])} |"
                for row in decay_rows]
    summary += ["", *[f"- {note}" for note in warnings]]
    (output / "summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")


def run(config_path: Path, regions: str | None = None, output_dir: Path | None = None) -> dict:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    start = date.fromisoformat(str(config["start"]))
    end = date.fromisoformat(str(config["end"]))
    lookback = int(config["lookback"])
    warmup = start - timedelta(days=3 * max(lookback, 20))
    root = Path(config["data_root"])
    available = available_regions(root)
    selection = (regions or config.get("region", "ALL")).upper()
    requested = {r.strip() for r in selection.split(",") if r.strip()}
    if "UK" in requested and "GB" in available and "UK" not in available:
        requested.remove("UK")
        requested.add("GB")
    selected = sorted(available if selection == "ALL" else requested)
    warnings = ["Overall return is an equal-weight average of local-currency regional returns, "
                "with no FX conversion and zero return on each sleeve's closed dates.",
                "Turnover is buy-plus-sell notional divided by equity. Missing quotes are kept "
                "at the last mark until a new quote arrives; delisting proceeds are not inferred."]
    daily_by_region, weights_by_region, diagnostics, decay_tables = {}, [], [], []
    for region in selected:
        frame = load_bars(root, region=region, start=warmup, end=end).filter(
            pl.col("adj_close").is_not_null()
        )
        if frame.filter(pl.col("session") >= start)["session"].n_unique() < 2:
            warnings.append(f"{region}: fewer than two sessions in the requested dates; omitted.")
            continue
        frame = frame.with_columns(pl.col("timestamp").max().over("session").alias("timestamp"))
        features = factors(frame, lookback=lookback, factor=config["factor"],
                           min_median_dollar_volume=config["min_median_dollar_volume"])
        period = features.filter(pl.col("session") >= start)
        weights = build_weights(period, config["top_n"], config["weighting"])
        daily_by_region[region] = simulate_listings(period, weights, config["cost_bps"])
        weights_by_region.append(weights.filter(pl.col("weight") != 0)
                                 .with_columns(pl.lit(region).alias("region")))
        ic, decay = factor_diagnostics(forward_returns(period, HORIZONS), HORIZONS, config["quantiles"])
        diagnostics.append(ic)
        decay_tables.append(decay)
    if not daily_by_region:
        raise ValueError("None of the selected regions have enough published data")
    overall = combine(daily_by_region)
    portfolios = {"overall": portfolio_summary(overall)}
    portfolios.update({region: portfolio_summary(daily) for region, daily in daily_by_region.items()})
    ic = pl.concat(diagnostics)
    decay = pl.concat(decay_tables)
    spread = (ic.filter((pl.col("horizon") == 1) & pl.col("top_bottom_spread").is_not_null())
              .sort("region", "timestamp").with_columns(
                  ((1 + pl.col("top_bottom_spread")).cum_prod().over("region") - 1).alias("cumulative_spread")
              ))
    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", config["factor"])
    output = output_dir or (Path("experiments") / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}_{safe_name}")
    output.mkdir(parents=True, exist_ok=False)
    for name, frame in {"daily": overall, "weights": pl.concat(weights_by_region),
                        "factor_diagnostics": ic, "ic_decay": decay, "quantile_spread": spread,
                        "daily_by_region": pl.concat([data.with_columns(pl.lit(region).alias("region"))
                                                       for region, data in daily_by_region.items()])}.items():
        frame.write_csv(output / f"{name}.csv")
    result = dict(settings=config, regions=list(daily_by_region), portfolio=portfolios,
                  rank_ic=decay.to_dicts(), warnings=warnings,
                  output=str(output))
    (output / "metrics.json").write_text(json.dumps(result, indent=2, default=str, allow_nan=False) + "\n",
                                        encoding="utf-8")
    _reports(output, overall, portfolios, decay, spread, warnings, f"{config['factor']} backtest")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/baseline_momentum.yaml"))
    parser.add_argument("--regions")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.config, args.regions, args.output_dir), indent=2, default=str))


if __name__ == "__main__":
    main()
