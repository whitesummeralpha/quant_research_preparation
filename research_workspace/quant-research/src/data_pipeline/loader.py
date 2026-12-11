"""Query a consistent snapshot of the published daily Parquet dataset."""
from contextlib import closing
from datetime import UTC, date, datetime
from pathlib import Path
import sqlite3

import duckdb
import polars as pl

from .storage import SCHEMA, align_schema


def available_regions(root: Path) -> set[str]:
    metadata = root / "metadata.db"
    if not metadata.is_file():
        return set()
    with closing(sqlite3.connect(metadata)) as db:
        return {row[0] for row in db.execute("SELECT DISTINCT region FROM partitions")}


def coverage(root: Path, region: str | None = None) -> tuple[list[dict], int]:
    """Summarize Parquet directly in DuckDB without materializing the full universe."""
    metadata = root / "metadata.db"
    if not metadata.is_file():
        return [], 0
    with closing(sqlite3.connect(metadata)) as db:
        paths = [str(root / row[0]) for row in db.execute(
            "SELECT path FROM partitions WHERE (? IS NULL OR region=?)", (region, region),
        )]
    if not paths:
        return [], 0
    with duckdb.connect() as db:
        source = db.sql("SELECT * FROM read_parquet(?, hive_partitioning=false, union_by_name=true)",
                        params=[paths])
        source.create_view("published")
        provider = "coalesce(provider_source, source)" if "provider_source" in source.columns else "source"
        result = db.execute(f"""
            SELECT region, symbol, count(*) AS rows, min(session) AS first,
                   max(session) AS last, max(timestamp) AS latest,
                   max(observed_at) AS observed_at, arg_max({provider}, timestamp) AS provider
            FROM published GROUP BY region, symbol ORDER BY region, symbol
        """)
        columns = [item[0] for item in result.description]
        rows = [dict(zip(columns, row)) for row in result.fetchall()]
        duplicates, = db.execute("""
            SELECT coalesce(sum(n - 1),0) FROM (
                SELECT count(*) n FROM published GROUP BY symbol, timestamp HAVING count(*) > 1
            )
        """).fetchone()
    return rows, duplicates


def load_bars(root: Path, *, region: str | None = None, symbols: list[str] | None = None,
              start: date | None = None, end: date | None = None, as_of: datetime | None = None) -> pl.DataFrame:
    metadata = root / "metadata.db"
    if not metadata.exists() or symbols == []:
        return pl.DataFrame(schema=SCHEMA)
    years = (start.year if start else 1, end.year if end else 9999)
    with closing(sqlite3.connect(metadata)) as db:
        if as_of is None:
            records = db.execute(
                "SELECT path FROM partitions WHERE (? IS NULL OR region=?) "
                "AND year BETWEEN ? AND ? ORDER BY region, year",
                (region, region, *years),
            ).fetchall()
        else:
            if as_of.tzinfo is None:
                raise ValueError("as_of must be timezone-aware")
            version_fields = {row[1] for row in db.execute("PRAGMA table_info(partition_versions)")}
            month = "month" if "month" in version_fields else "0"
            records = db.execute(
                f"WITH versions AS (SELECT region, year, {month} AS month, path, observed_at, id "
                "FROM partition_versions WHERE observed_at <= ? AND (? IS NULL OR region=?) "
                "AND year BETWEEN ? AND ?), ranked AS (SELECT *, row_number() OVER "
                "(PARTITION BY region,year,month ORDER BY observed_at DESC,id DESC) AS rank, "
                "max(month) OVER (PARTITION BY region,year) AS max_month FROM versions) "
                "SELECT path FROM ranked WHERE rank=1 AND (month>0 OR max_month=0)",
                (as_of.astimezone(UTC).isoformat(), region, region, *years),
            ).fetchall()
    if not records:
        return pl.DataFrame(schema=SCHEMA)
    paths = [str(root / record[0]) for record in records]
    if as_of is not None and any(not Path(path).is_file() for path in paths):
        raise FileNotFoundError("Archived partition is unavailable in this checkout; "
                                "load the dataset from the corresponding Git commit")
    conditions, params = [], [paths]
    for clause, value in [("session >= ?", start), ("session <= ?", end),
                          ("symbol IN (SELECT unnest(?))", symbols), ("timestamp <= ?", as_of)]:
        if value is not None:
            conditions.append(clause)
            params.append(value)
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    with duckdb.connect() as db:
        query = db.sql(
            "SELECT * FROM read_parquet(?, hive_partitioning=false, union_by_name=true)" + where
            + " ORDER BY symbol, timestamp", params=params,
        )
        to_arrow = getattr(query, "to_arrow_table", None)
        data = to_arrow() if to_arrow is not None else query.fetch_arrow_table()
    return align_schema(pl.from_arrow(data))
