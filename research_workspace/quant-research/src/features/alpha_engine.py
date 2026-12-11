"""Causal daily factors and separate forward labels."""
import polars as pl


def factors(bars: pl.DataFrame, *, lookback: int = 20,
            min_median_dollar_volume: float = 0, factor: str = "momentum") -> pl.DataFrame:
    if lookback < 1 or min_median_dollar_volume < 0:
        raise ValueError("Require positive lookback and nonnegative liquidity threshold")
    if factor not in {"momentum", "reversal", "volatility"}:
        raise ValueError(f"Unknown factor: {factor}")
    rows = bars.sort("symbol", "timestamp")
    price = pl.col("adj_close")
    one_day = price / price.shift(1).over("symbol") - 1
    momentum = price / price.shift(lookback).over("symbol") - 1
    rows = rows.with_columns(one_day.alias("one_day_return"))
    value = {
        "momentum": momentum,
        "reversal": -momentum,
        "volatility": pl.col("one_day_return").rolling_std(lookback).over("symbol"),
    }[factor]
    liquidity = (pl.col("raw_close") * pl.col("volume")).rolling_median(20).shift(1).over("symbol")
    if "adv_20d" in rows.columns:
        liquidity = pl.col("adv_20d")
    rows = rows.with_columns(value.alias("factor"), liquidity.alias("median_dollar_volume"))
    mask = pl.col("median_dollar_volume") >= min_median_dollar_volume
    if "in_universe" in rows.columns:
        mask &= pl.col("in_universe")
    rows = rows.with_columns(mask.fill_null(False).alias("in_universe"))
    eligible = pl.when(pl.col("in_universe")).then(pl.col("factor"))
    cohort = ["region", "timestamp"]
    sd = eligible.std().over(cohort)
    return rows.with_columns(
        pl.when(sd > 0).then((eligible - eligible.mean().over(cohort)) / sd).alias("zscore"),
        (eligible.rank("average").over(cohort) / eligible.count().over(cohort)).alias("rank"),
    )


def forward_returns(bars: pl.DataFrame, horizons: list[int]) -> pl.DataFrame:
    if not horizons or len(set(horizons)) != len(horizons) or min(horizons) < 1:
        raise ValueError("Horizons must be unique positive session counts")
    price = pl.col("adj_close")
    return bars.sort("symbol", "timestamp").with_columns([
        (price.shift(-horizon).over("symbol") / price - 1).alias(f"forward_{horizon}")
        for horizon in horizons
    ])
