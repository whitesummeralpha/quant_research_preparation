"""Validate the published daily dataset and its SQLite manifest before pushing."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3

import polars as pl

from .ingest import settings
from .loader import load_bars


def verify(root: Path, config: Path) -> None:
    start, assets = settings(config)
    bars = load_bars(root)
    expected = {asset.symbol for asset in assets}
    if set(bars["symbol"]) != expected:
        raise ValueError("The published symbols do not match the configured watchlist")
    if bars.select("symbol", "timestamp").is_duplicated().any():
        raise ValueError("Duplicate symbol/timestamp keys in the published dataset")
    with closing(sqlite3.connect(root / "metadata.db")) as db:
        status = db.execute("SELECT status FROM runs ORDER BY started_at DESC LIMIT 1").fetchone()
        if status != ("ok",):
            raise ValueError(f"Latest ingestion did not complete successfully: {status}")
        watermarks = dict(db.execute("SELECT symbol, timestamp FROM watermarks"))
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    for row in bars.group_by("symbol").agg(
        pl.len().alias("rows"), pl.col("session").min().alias("first"),
        pl.col("session").max().alias("last"), pl.col("timestamp").max().alias("latest"),
    ).sort("symbol").iter_rows(named=True):
        if row["first"].year != start.year:
            raise ValueError(f"{row['symbol']} does not cover the configured start year")
        if row["latest"].isoformat() != watermarks.get(row["symbol"]):
            raise ValueError(f"{row['symbol']} watermark does not match the latest bar")
        print(f"{row['symbol']}: {row['rows']} bars, {row['first']} to {row['last']}")
    print(f"Verified {bars.height} rows, {len(expected)} symbols, and zero duplicate keys")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/universe.yaml"))
    parser.add_argument("--data-root", type=Path, default=Path("data"))
    args = parser.parse_args()
    verify(args.data_root, args.config)


if __name__ == "__main__":
    main()
