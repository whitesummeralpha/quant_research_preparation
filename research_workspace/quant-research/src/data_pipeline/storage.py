"""Schema and SQLite-controlled publication of immutable Parquet generations."""
from pathlib import Path
import sqlite3

import polars as pl

SCHEMA = {
    "symbol": pl.String, "region": pl.String, "session": pl.Date,
    "timestamp": pl.Datetime("us", "UTC"), "exchange_tz": pl.String,
    "is_regular_hours": pl.Boolean, "raw_close": pl.Float64,
    "adj_close": pl.Float64, "volume": pl.Float64, "dividend": pl.Float64,
    "split": pl.Float64, "source": pl.String,
    "adv_20d": pl.Float64, "in_universe": pl.Boolean,
    "currency": pl.String, "quote_multiplier": pl.Float64,
    "open": pl.Float64, "high": pl.Float64, "low": pl.Float64, "provider_source": pl.String,
    "observed_at": pl.Datetime("us", "UTC"),
}


def connect(root: Path) -> sqlite3.Connection:
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "metadata.db", timeout=30)
    db.execute("PRAGMA journal_mode = WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS partitions (
            region TEXT, year INTEGER, path TEXT NOT NULL, month INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (region, year, month)
        );
        CREATE TABLE IF NOT EXISTS partition_versions (
            id INTEGER PRIMARY KEY, region TEXT NOT NULL, year INTEGER NOT NULL,
            observed_at TEXT NOT NULL, path TEXT NOT NULL, month INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS partition_versions_lookup
            ON partition_versions(region, year, observed_at, id);
        CREATE TABLE IF NOT EXISTS watermarks (
            symbol TEXT PRIMARY KEY, timestamp TEXT NOT NULL, source TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS listing_inventory (
            region TEXT NOT NULL, symbol TEXT NOT NULL, yahoo TEXT NOT NULL,
            last_seen TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
            checked_at TEXT, error TEXT,
            PRIMARY KEY (region, symbol)
        );
        CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, started_at TEXT NOT NULL, ended_at TEXT, status TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
            run_id TEXT, symbol TEXT, status TEXT, detail TEXT
        );
    """)
    if "month" not in {row[1] for row in db.execute("PRAGMA table_info(partitions)")}:
        db.executescript("""
            BEGIN IMMEDIATE;
            ALTER TABLE partitions RENAME TO annual_partitions;
            CREATE TABLE partitions (region TEXT, year INTEGER, path TEXT NOT NULL,
                                     month INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(region, year, month));
            INSERT INTO partitions(region,year,path) SELECT region,year,path FROM annual_partitions;
            DROP TABLE annual_partitions;
            COMMIT;
        """)
    if "month" not in {row[1] for row in db.execute("PRAGMA table_info(partition_versions)")}:
        with db:
            db.execute("ALTER TABLE partition_versions ADD COLUMN month INTEGER NOT NULL DEFAULT 0")
    if "end_date" not in {row[1] for row in db.execute("PRAGMA table_info(listing_inventory)")}:
        with db:
            db.execute("ALTER TABLE listing_inventory ADD COLUMN end_date TEXT")
    return db



def align_schema(frame: pl.DataFrame) -> pl.DataFrame:
    missing = [pl.lit(None, dtype=dtype).alias(name) for name, dtype in SCHEMA.items()
               if name not in frame.columns]
    return frame.with_columns(missing).select(*SCHEMA).cast(SCHEMA)
