"""Query a consistent snapshot of the published daily Parquet dataset."""
from datetime import UTC, date, datetime
from pathlib import Path
import sqlite3

import duckdb
import polars as pl

from .storage import SCHEMA, align_schema


def load_bars(root: Path, *, region: str | None = None, symbols: list[str] | None = None,
              start: date | None = None, end: date | None = None, as_of: datetime | None = None) -> pl.DataFrame:
    metadata = root / "metadata.db"
    if not metadata.exists() or symbols == []:
        return pl.DataFrame(schema=SCHEMA)
    from contextlib import closing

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
