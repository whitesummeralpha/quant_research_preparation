"""Cross-sectional factor diagnostics and portfolio summary."""
from math import sqrt
from statistics import mean, stdev

import polars as pl


def factor_diagnostics(rows: pl.DataFrame, horizons: list[int],
                       quantiles: int = 5) -> tuple[pl.DataFrame, pl.DataFrame]:
    if quantiles < 2:
        raise ValueError("Require at least two quantiles")
    data = rows.filter(pl.col("in_universe") & pl.col("factor").is_not_null())
    cohort = ["region", "timestamp"]
    daily = []
    for horizon in horizons:
        label = f"forward_{horizon}"
        ranked = data.filter(pl.col(label).is_not_null()).with_columns(
            pl.col("factor").rank("average").over(cohort).alias("score_rank"),
            pl.len().over(cohort).alias("count"),
        ).with_columns(
            ((pl.col("score_rank") - 1) * quantiles / pl.col("count"))
            .floor().cast(pl.Int64).alias("bucket"),
        )
        daily.append(ranked.filter(pl.col("count") >= 2).group_by(cohort).agg(
            pl.when(pl.len() >= 2).then(pl.corr("factor", label, method="spearman")).alias("rank_ic"),
            (pl.col(label).filter(pl.col("bucket") == quantiles - 1).mean()
             - pl.col(label).filter(pl.col("bucket") == 0).mean()).alias("top_bottom_spread"),
        ).with_columns(pl.lit(horizon).alias("horizon"))
            .with_columns(pl.col("rank_ic").fill_nan(None)))
    by_day = pl.concat(daily).sort("region", "timestamp", "horizon")
    decay = by_day.group_by("region", "horizon").agg(
        pl.col("rank_ic").mean().alias("mean_rank_ic"),
        pl.col("rank_ic").std().alias("rank_ic_std"),
        pl.col("rank_ic").count().alias("valid_ic_sessions"),
        pl.col("top_bottom_spread").mean().alias("mean_quantile_spread"),
    ).with_columns(pl.when(pl.col("rank_ic_std") > 0)
                   .then(pl.col("mean_rank_ic") / pl.col("rank_ic_std")).alias("icir"))
    decay = decay.sort("region", "horizon")
    return by_day, decay


def portfolio_summary(daily: pl.DataFrame) -> dict[str, float | int | None]:
    returns = daily["net_return"].to_list()
    if any(value <= -1 for value in returns):
        raise ValueError("Net portfolio depleted")
    sd = stdev(returns) if len(returns) > 1 else 0
    downside = sqrt(mean(min(value, 0) ** 2 for value in returns)) if returns else 0
    peak = 1.0
    drawdown = duration = longest = 0
    for value in daily["equity"]:
        peak = max(peak, value)
        drawdown = min(drawdown, value / peak - 1)
        duration = duration + 1 if value < peak else 0
        longest = max(longest, duration)
    years = (daily["timestamp"][-1] - daily["timestamp"][0]).total_seconds() / (365.25 * 86400)
    cagr = daily["equity"][-1] ** (1 / years) - 1 if years > 0 else None
    return {
        "net_return": daily["equity"][-1] - 1,
        "sharpe": sqrt(252) * mean(returns) / sd if sd else None,
        "sortino": sqrt(252) * mean(returns) / downside if downside else None,
        "max_drawdown": drawdown,
        "cagr": cagr,
        "calmar": cagr / abs(drawdown) if cagr is not None and drawdown else None,
        "longest_drawdown_sessions": longest,
        "turnover": daily["turnover"].sum(),
        "mean_daily_turnover": mean(daily["turnover"].to_list()) if returns else 0,
        "annual_turnover": daily["turnover"].sum() * 252 / len(daily),
        "modeled_cost": daily["cost"].sum(),
    }


def benchmark_exposure(strategy: pl.DataFrame, benchmark: pl.DataFrame) -> dict:
    aligned = strategy.select("date", "net_return").join(
        benchmark.select("date", pl.col("net_return").alias("benchmark")), on="date",
        how="inner", validate="1:1",
    )
    x, y = aligned["benchmark"].to_list(), aligned["net_return"].to_list()
    beta = alpha = r_squared = None
    if len(x) >= 2:
        mx, my = mean(x), mean(y)
        xx = sum((value - mx) ** 2 for value in x)
        yy = sum((value - my) ** 2 for value in y)
        xy = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True))
        if xx:
            beta = xy / xx
            alpha = (my - beta * mx) * 252
            if yy:
                r_squared = min(1.0, xy ** 2 / (xx * yy))
    return dict(observations=len(x), beta=beta, annualized_alpha=alpha, r_squared=r_squared)
