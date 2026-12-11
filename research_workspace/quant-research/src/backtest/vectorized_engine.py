"""Daily target-weight research simulator with explicit next-return alignment."""
import polars as pl


def build_weights(features: pl.DataFrame, top_n: int, weighting: str) -> pl.DataFrame:
    if top_n < 1 or weighting not in {"long_only", "dollar_neutral"}:
        raise ValueError("Set positive top_n and supported weighting")
    cohort = ["region", "timestamp"]
    eligible = pl.when(pl.col("in_universe")).then(pl.col("factor"))
    ranked = features.sort("symbol").with_columns(
        eligible.rank("ordinal", descending=True).over(cohort).alias("rank_desc"),
        eligible.count().over(cohort).alias("count"),
    )
    if weighting == "dollar_neutral":
        enough = pl.col("count") >= 2 * top_n
        weight = (pl.when(enough & (pl.col("rank_desc") <= top_n)).then(0.5 / top_n)
                  .when(enough & (pl.col("rank_desc") > pl.col("count") - top_n))
                  .then(-0.5 / top_n).otherwise(0.0))
    else:
        weight = (pl.when(pl.col("rank_desc") <= top_n)
                  .then(1 / pl.min_horizontal(pl.col("count"), pl.lit(top_n)))
                  .otherwise(0.0))
    return ranked.select("symbol", "timestamp", weight.alias("weight"))


def simulate(bars: pl.DataFrame, weights: pl.DataFrame, cost_bps: float) -> pl.DataFrame:
    """Apply close-t weights to close-t to close-(t+1) returns, charged at t+1."""
    if not 0 <= cost_bps < 10_000:
        raise ValueError("Fees must be between zero and 10000 basis points")
    if bars.is_empty():
        raise ValueError("No data to simulate")
    keys = ["symbol", "timestamp"]
    if bars.select(keys).is_duplicated().any():
        raise ValueError("Bars must have unique symbol/timestamp keys")
    if weights.select(keys).is_duplicated().any() or weights.join(
        bars.select(keys), on=keys, how="anti"
    ).height:
        raise ValueError("Weights must have unique known symbol/timestamp keys")
    if weights.filter(pl.col("weight").is_null() | ~pl.col("weight").is_finite()).height:
        raise ValueError("Weights must be finite")
    clock = bars.group_by("session").agg(pl.col("timestamp").n_unique().alias("closes"),
                                        pl.col("symbol").n_unique().alias("assets"))
    if clock.filter((pl.col("closes") != 1) | (pl.col("assets") != bars["symbol"].n_unique())).height:
        raise ValueError("Simulator requires one complete synchronized daily panel")
    panel = (bars.select(*keys, "adj_close").join(weights, on=keys, how="left")
             .sort(*keys).with_columns(pl.col("weight").fill_null(0)))
    price = pl.col("adj_close")
    panel = panel.with_columns(
        (price / price.shift(1).over("symbol") - 1).fill_null(0).alias("asset_return"),
        pl.col("weight").shift(1).over("symbol").fill_null(0).alias("held_weight"),
    )
    panel = panel.with_columns((pl.col("asset_return") * pl.col("held_weight")).alias("contribution"))
    panel = panel.with_columns(pl.col("contribution").sum().over("timestamp").alias("gross_return"))
    if panel.filter(pl.col("gross_return") <= -1).height:
        raise ValueError("Portfolio depleted")
    panel = panel.with_columns(
        (pl.col("held_weight") * (1 + pl.col("asset_return")) / (1 + pl.col("gross_return")))
        .alias("drifted_weight")
    )
    panel = panel.with_columns(
        (pl.col("held_weight") - pl.col("drifted_weight").shift(1).over("symbol").fill_null(0))
        .abs().alias("traded_weight"),
    )
    return (panel.group_by("timestamp").agg(
        pl.col("gross_return").first(), pl.col("traded_weight").sum().alias("turnover"),
    ).sort("timestamp").with_columns((pl.col("turnover") * cost_bps / 10_000).alias("cost"))
        .with_columns((pl.col("gross_return") - pl.col("cost")).alias("net_return"))
        .with_columns((1 + pl.col("net_return")).cum_prod().alias("equity")))
