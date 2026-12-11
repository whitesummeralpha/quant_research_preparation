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
    "observed_at": pl.Datetime("us", "UTC"),
}


def connect(root: Path) -> sqlite3.Connection:
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "metadata.db", timeout=30)
    db.execute("PRAGMA journal_mode = WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS partitions (
            region TEXT, year INTEGER, path TEXT NOT NULL,
            PRIMARY KEY (region, year)
        );
        CREATE TABLE IF NOT EXISTS partition_versions (
            id INTEGER PRIMARY KEY, region TEXT NOT NULL, year INTEGER NOT NULL,
            observed_at TEXT NOT NULL, path TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS partition_versions_lookup
            ON partition_versions(region, year, observed_at, id);
        CREATE TABLE IF NOT EXISTS watermarks (
            symbol TEXT PRIMARY KEY, timestamp TEXT NOT NULL, source TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, started_at TEXT NOT NULL, ended_at TEXT, status TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
            run_id TEXT, symbol TEXT, status TEXT, detail TEXT
        );
    """)
    return db
