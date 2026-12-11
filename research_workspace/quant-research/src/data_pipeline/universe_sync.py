"""Listing inventory, storage screening and causal local-currency liquidity."""
import csv
import math
from pathlib import Path

import polars as pl

from .providers import Instrument

THRESHOLDS = ("min_tradable_adv_20d", "min_price")


def instruments(config: dict, directory: Path) -> list[Instrument]:
    markets = config.get("markets", {})
    rows = list(config.get("symbols", []))
    for region, market in markets.items():
        catalog = market.get("listings_csv")
        if catalog:
            with (directory / catalog).open(newline="", encoding="utf-8-sig") as file:
                for row in csv.DictReader(file):
                    rows.append({key: val for key, val in row.items() if val}
                                | {"region": region})
    assets = []
    for row in rows:
        market = markets.get(row["region"], {})
        values = {key: market[key] for key in (*THRESHOLDS, "quote_multiplier", "calendar", "currency")
                  if key in market}
        values.update(row)
        for key in (*THRESHOLDS, "quote_multiplier"):
            if key in values:
                values[key] = float(values[key])
                if not math.isfinite(values[key]) or values[key] < 0:
                    raise ValueError(f"{row['symbol']}: invalid {key}")
        if values.get("quote_multiplier") == 0:
            raise ValueError(f"{row['symbol']}: quote_multiplier must be positive")
        assets.append(Instrument(**values))
    return assets


def enrolled_instruments(config_path: Path, root: Path) -> list[Instrument]:
    """Load catalogue entries only after their historical data passed admission."""
    from contextlib import closing

    import yaml

    from .storage import connect

    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    existing = {asset.symbol for asset in instruments(config, config_path.parent)}
    with closing(connect(root)) as db:
        rows = db.execute(
            "SELECT region, symbol, yahoo FROM listing_inventory WHERE status IN ('admitted','bulk') ORDER BY region, symbol"
        ).fetchall()
    new = [{"region": region, "symbol": symbol, "yahoo": yahoo, "allow_sparse": True}
           for region, symbol, yahoo in rows if symbol not in existing]
    return instruments({"markets": config.get("markets", {}), "symbols": new}, config_path.parent)


def liquidity_columns(bars: pl.DataFrame, asset: Instrument) -> pl.DataFrame:
    bars = bars.sort("symbol", "timestamp")
    price = pl.col("raw_close") * asset.quote_multiplier
    turnover = price * pl.col("volume")
    adv = turnover.rolling_median(20).shift(1).over("symbol")
    last_price = price.shift(1).over("symbol")
    return bars.with_columns(adv.alias("adv_20d")).with_columns(
        ((pl.col("adv_20d") >= asset.min_tradable_adv_20d)
         & (last_price >= asset.min_price)).fill_null(False).alias("in_universe"),
    )

