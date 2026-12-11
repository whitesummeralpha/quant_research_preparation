"""Fetch completed daily bars, detect vendor revisions, and publish atomically."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
import math
from pathlib import Path
import re
from shutil import copyfile
import sqlite3
from uuid import uuid4

import exchange_calendars as xcals
import polars as pl
from filelock import FileLock
import yaml

from .providers import (
    BaseDataProvider, Download, Instrument, ProviderError, ProviderRouter,
)
from .storage import SCHEMA, align_schema, connect
from .universe_sync import enrolled_instruments, instruments, liquidity_columns

OVERLAP = timedelta(days=5)
VENDOR_HISTORICAL_REGIONS = {"IN", "JP"}
RECENT_VALIDATION = timedelta(days=14)


def _vendor_close(asset: Instrument, session: date, calendar) -> datetime:
    close = time(15, 30)
    if asset.region == "JP" and session < date(2024, 11, 5):
        close = time(15)
    return datetime.combine(session, close, tzinfo=calendar.tz).astimezone(UTC)


def settings(path: Path) -> tuple[date, list[Instrument]]:
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    assets = instruments(config, path.parent)
    if not assets or len({asset.symbol for asset in assets}) != len(assets):
        raise ValueError("Supply at least one instrument with a unique symbol")
    if any(not re.fullmatch(r"[A-Z]{2,8}", asset.region) for asset in assets):
        raise ValueError("Regions must be uppercase geographic or venue codes")
    return date.fromisoformat(str(config["start"])), assets


def _normalized(asset: Instrument, batch: Download, now: datetime) -> pl.DataFrame:
    calendar = xcals.get_calendar(asset.calendar)
    rows = []
    seen: set[date] = set()
    for quote in batch.quotes:
        day = quote.session.isoformat()
        if calendar.is_session(day):
            timestamp = calendar.session_close(day).to_pydatetime().astimezone(UTC)
        elif asset.region in VENDOR_HISTORICAL_REGIONS:
            if quote.volume is None or quote.volume <= 0:
                continue
            timestamp = _vendor_close(asset, quote.session, calendar)
        else:
            raise ValueError(f"{asset.symbol}: vendor date {day} is outside {asset.calendar}")
        if timestamp >= now:
            continue
        if quote.session in seen:
            raise ValueError(f"{asset.symbol}: duplicate vendor date {day}")
        seen.add(quote.session)
        if quote.adj_close is None and (batch.source != "nse" or quote.raw_close is None):
            raise ValueError(f"{asset.symbol}: adjusted close unavailable on {day}")
        prices = [price for price in (quote.adj_close, quote.raw_close, quote.open,
                                     quote.high, quote.low) if price is not None]
        if any(not math.isfinite(price) or price <= 0 for price in prices):
            raise ValueError(f"{asset.symbol}: invalid price on {day}")
        if quote.volume is not None and (not math.isfinite(quote.volume) or quote.volume < 0):
            raise ValueError(f"{asset.symbol}: invalid volume on {day}")
        if not all(math.isfinite(value) and value >= 0 for value in (quote.dividend, quote.split)):
            raise ValueError(f"{asset.symbol}: invalid corporate action on {day}")
        rows.append(dict(symbol=asset.symbol, region=asset.region, session=quote.session,
                         timestamp=timestamp, exchange_tz=str(calendar.tz), is_regular_hours=True,
                         raw_close=quote.raw_close, adj_close=quote.adj_close, volume=quote.volume,
                         dividend=quote.dividend, split=quote.split, source=batch.source,
                         currency=asset.currency, quote_multiplier=asset.quote_multiplier,
                         open=quote.open, high=quote.high, low=quote.low,
                         provider_source=quote.provider_source or batch.source, observed_at=now))
    return pl.DataFrame(rows, schema=SCHEMA).sort("timestamp")


def _revised(old: pl.DataFrame, new: pl.DataFrame) -> bool:
    overlap = old.join(new, on="timestamp", suffix="_new")
    for row in overlap.iter_rows(named=True):
        if row["adj_close"] is None or row["adj_close_new"] is None:
            continue
        if (row["dividend"], row["split"]) != (row["dividend_new"], row["split_new"]):
            return True
        if row["raw_close"] and row["raw_close_new"]:
            previous = row["adj_close"] / row["raw_close"]
            current = row["adj_close_new"] / row["raw_close_new"]
            if not math.isclose(previous, current, rel_tol=1e-5):
                return True
        elif not math.isclose(row["adj_close"], row["adj_close_new"], rel_tol=1e-5):
            return True
    latest = old["timestamp"].max()
    return any(row["timestamp"] > latest and (row["dividend"] or row["split"])
               for row in new.iter_rows(named=True))


def _download(providers: list[BaseDataProvider], assets: list[Instrument],
              start: date, end: date) -> dict[str, Download]:
    remaining = {asset.symbol: asset for asset in assets}
    results = {}
    for provider in providers:
        if not remaining:
            break
        try:
            available = provider.fetch(list(remaining.values()), start, end)
        except ProviderError:
            continue
        for symbol, batch in available.items():
            results[symbol] = batch
            remaining.pop(symbol)
    return results


def _archive(root: Path, run_id: str, asset: Instrument, batch: Download) -> None:
    folder = root / "raw" / run_id / batch.source
    folder.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", asset.symbol)
    path = folder / f"{safe}-{uuid4().hex}.{batch.extension}"
    with path.open("x", encoding="utf-8") as file:
        file.write(batch.payload)


def _archive_partition(db, root: Path, region: str, year: int, path: str) -> None:
    archived = Path(".history") / region / str(year) / f"{uuid4().hex}.parquet"
    (root / archived).parent.mkdir(parents=True, exist_ok=True)
    copyfile(root / path, root / archived)
    db.execute("UPDATE partition_versions SET path=? WHERE path=?", (archived.as_posix(), path))


def _publish(db: sqlite3.Connection, root: Path, run_id: str,
             updates: dict[str, list[pl.DataFrame]], now: datetime) -> None:
    with db:
        for region, frames in updates.items():
            rows = pl.concat(frames).sort("symbol", "timestamp")
            symbols = rows["symbol"].unique().to_list()
            paths = {(year, month): path for year, month, path in db.execute(
                "SELECT year,month,path FROM partitions WHERE region=?", (region,)
            )}
            for year in sorted(set(rows["session"].dt.year())):
                incoming = rows.filter(pl.col("session").dt.year() == year)
                annual = paths.get((year, 0))
                annual_rows = align_schema(pl.read_parquet(root / annual)) if annual else None
                months = set(incoming["session"].dt.month())
                if annual_rows is not None:
                    months.update(annual_rows["session"].dt.month())
                    _archive_partition(db, root, region, year, annual)
                for month in sorted(months):
                    old_path = paths.get((year, month))
                    month_filter = pl.col("session").dt.month() == month
                    if annual_rows is not None:
                        previous = annual_rows.filter(month_filter)
                    elif old_path:
                        previous = align_schema(pl.read_parquet(root / old_path))
                    else:
                        previous = pl.DataFrame(schema=SCHEMA)
                    fresh = incoming.filter(month_filter)
                    fields = [column for column in SCHEMA if column != "observed_at"]
                    unchanged = previous.join(fresh.select(fields), on=fields, how="semi", nulls_equal=True)
                    fresh = fresh.join(unchanged.select("symbol", "timestamp"),
                                       on=["symbol", "timestamp"], how="anti")
                    merged = pl.concat([previous.filter(~pl.col("symbol").is_in(symbols)), unchanged, fresh])
                    merged = merged.sort("symbol", "timestamp")
                    if old_path and merged.equals(previous):
                        continue
                    if old_path:
                        _archive_partition(db, root, region, year, old_path)
                    relative = (Path("processed") / "1d" / region / f"year={year}"
                                / f"month={month:02}" / "data.parquet")
                    destination = root / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    temp = destination.with_name(f".{uuid4().hex}.tmp")
                    try:
                        merged.write_parquet(temp, compression="zstd", compression_level=9)
                        if temp.stat().st_size >= 50_000_000:
                            raise ValueError(f"Partition exceeds 50 MB: {relative}")
                        temp.replace(destination)
                    finally:
                        temp.unlink(missing_ok=True)
                    db.execute("INSERT OR REPLACE INTO partitions(region,year,path,month) VALUES (?,?,?,?)",
                               (region, year, relative.as_posix(), month))
                    db.execute("INSERT INTO partition_versions(region,year,observed_at,path,month) VALUES (?,?,?,?,?)",
                               (region, year, now.isoformat(), relative.as_posix(), month))
                if annual:
                    db.execute("DELETE FROM partitions WHERE region=? AND year=? AND month=0", (region, year))
                    (root / annual).unlink()
            for (symbol,), bars in rows.group_by("symbol"):
                db.execute("INSERT OR REPLACE INTO watermarks VALUES (?,?,?)",
                           (symbol, bars["timestamp"].max().isoformat(), bars["source"][-1]))
                db.execute("INSERT INTO events VALUES (?,?,?,?)", (run_id, symbol, "upserted", now.isoformat()))



def update(root: Path, assets: list[Instrument], start: date, mode: str,
           providers: list[BaseDataProvider], now: datetime | None = None) -> dict[str, str]:
    from .loader import load_bars

    now = now or datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError("Ingestion time must be timezone-aware")
    now = now.astimezone(UTC)
    end = now.date() + timedelta(days=1)
    root.mkdir(parents=True, exist_ok=True)
    run_id = uuid4().hex
    failures = {}
    with FileLock(str(root / ".ingest.lock"), timeout=60):
        db = connect(root)
        completed = False
        try:
            with db:
                db.execute("INSERT INTO runs VALUES (?,?,NULL,'running')", (run_id, now.isoformat()))
            groups = defaultdict(list)
            updates = defaultdict(list)
            previous = {region: load_bars(root, region=region).partition_by("symbol", as_dict=True)
                        for region in {asset.region for asset in assets}}
            for asset in assets:
                watermark = db.execute("SELECT timestamp FROM watermarks WHERE symbol=?",
                                       (asset.symbol,)).fetchone()
                begin = start
                if mode == "incremental" and watermark:
                    begin = max(start, datetime.fromisoformat(watermark[0]).date() - OVERLAP)
                last = min(end, date.fromisoformat(asset.end_date) + timedelta(days=1)) if asset.end_date else end
                groups[begin, last].append(asset)
            for (begin, last), group in groups.items():
                chunk = len(group) if providers[0].name == "nse" else 20
                for offset in range(0, len(group), chunk):
                    batch_assets = group[offset:offset + chunk]
                    downloads = _download(providers, batch_assets, begin, last)
                    for asset in batch_assets:
                        try:
                            batch = downloads.get(asset.symbol)
                            if not batch:
                                raise ValueError("No vendor bars returned")
                            _archive(root, run_id, asset, batch)
                            fresh = _normalized(asset, batch, now)
                            old = previous[asset.region].get((asset.symbol,), pl.DataFrame(schema=SCHEMA))
                            raw_bulk = batch.source == "nse"
                            replace = mode == "full" and not raw_bulk
                            if raw_bulk and not old.is_empty():
                                # A bulk price file cannot replace a verified adjustment.
                                fresh = fresh.join(old.select("symbol", "timestamp"),
                                                   on=["symbol", "timestamp"], how="anti")
                            if not old.is_empty() and not raw_bulk:
                                source_changed = old["source"][-1] != batch.source
                                revised = _revised(old, fresh)
                                schema_upgrade = old["provider_source"].null_count() == old.height
                                replace |= source_changed or revised or schema_upgrade
                                if source_changed or revised or schema_upgrade:
                                    with db:
                                        db.execute("INSERT INTO events VALUES (?,?,?,?)",
                                                   (run_id, asset.symbol, "repair",
                                                    "source changed" if source_changed else
                                                    "adjustment changed" if revised else "provider schema upgrade"))
                                    if begin != start:
                                        candidates = [p for p in providers if p.name == batch.source] or providers
                                        source = batch.source
                                        batch = _download(candidates, [asset], start, last).get(asset.symbol)
                                        if not batch:
                                            raise ValueError("Repair download returned no data")
                                        if batch.source != source:
                                            raise ValueError("Repair download changed the selected provider")
                                        _archive(root, run_id, asset, batch)
                                        fresh = _normalized(asset, batch, now)
                                if old["raw_close"].null_count() < old.height and fresh["raw_close"].null_count() == fresh.height:
                                    raise ValueError("Adjusted-only fallback cannot replace raw-price history")
                                if replace:
                                    unmatched = old.join(fresh.select("timestamp"), on="timestamp", how="anti")
                                    if unmatched["adj_close"].is_not_null().any():
                                        raise ValueError("Full refresh would discard existing adjusted sessions")
                                    fresh = pl.concat([fresh, unmatched]).sort("timestamp")
                            if fresh.is_empty() and raw_bulk and not old.is_empty():
                                updates[asset.region].append(old)
                                continue
                            if fresh.is_empty():
                                raise ValueError("No completed exchange sessions")
                            calendar = xcals.get_calendar(asset.calendar)
                            coverage_start = fresh["session"].min()
                            if asset.region in VENDOR_HISTORICAL_REGIONS:
                                coverage_start = max(coverage_start, (now - RECENT_VALIDATION).date())
                            coverage_end = min((now - timedelta(hours=8)).date(), last - timedelta(days=1))
                            expected = calendar.sessions_in_range(
                                coverage_start.isoformat(), coverage_end.isoformat(),
                            ) if coverage_start <= coverage_end else []
                            atypical = [day for day in fresh["session"]
                                        if not calendar.is_session(day.isoformat())]
                            if atypical:
                                with db:
                                    db.execute("INSERT INTO events VALUES (?,?,?,?)",
                                               (run_id, asset.symbol, "vendor_sessions_inferred_close",
                                                ",".join(day.isoformat() for day in atypical)))
                            received = set(fresh["session"])
                            if not replace:
                                received.update(old["session"])
                            missing = [session.date() for session in expected if session.date() not in received
                                       and calendar.session_close(session).to_pydatetime() <= now - timedelta(hours=8)]
                            if missing and asset.allow_sparse and not raw_bulk:
                                with db:
                                    db.execute("INSERT INTO events VALUES (?,?,?,?)",
                                               (run_id, asset.symbol, "coverage_warning",
                                                f"{len(missing)} sessions absent, first {missing[0]}"))
                            if missing and not (raw_bulk or asset.allow_sparse):
                                raise ValueError(f"Missing {len(missing)} expected sessions, first {missing[0]}")
                            history = fresh if replace else pl.concat([
                                old.join(fresh.select("symbol", "timestamp"),
                                         on=["symbol", "timestamp"], how="anti"), fresh,
                            ])
                            history = liquidity_columns(history, asset)
                            updates[asset.region].append(history)
                        except (ValueError, ProviderError) as exc:
                            failures[asset.symbol] = str(exc)
                            with db:
                                db.execute("INSERT INTO events VALUES (?,?,?,?)",
                                           (run_id, asset.symbol, "failed", str(exc)))
            _publish(db, root, run_id, updates, now)
            completed = True
        finally:
            with db:
                db.execute("UPDATE runs SET ended_at=?, status=? WHERE id=?",
                           (datetime.now(UTC).isoformat(), "ok" if completed and not failures else "failed", run_id))
            db.close()
    return failures


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["full", "incremental"], default="incremental")
    parser.add_argument("--backfill-region", help="Comma-separated regions for a full backfill")
    parser.add_argument("--start-date", type=date.fromisoformat, help="Inclusive YYYY-MM-DD start")
    parser.add_argument("--config", type=Path, default=Path("configs/universe.yaml"))
    parser.add_argument("--data-root", type=Path, default=Path("data"))
    args = parser.parse_args()
    start, assets = settings(args.config)
    assets.extend(enrolled_instruments(args.config, args.data_root))
    mode = args.mode
    if args.backfill_region:
        regions = {item.strip().upper() for item in args.backfill_region.split(",")}
        unknown = regions - {asset.region for asset in assets}
        if unknown:
            parser.error("Unknown backfill regions: " + ", ".join(sorted(unknown)))
        assets = [asset for asset in assets if asset.region in regions]
        mode = "full"
    failures = update(args.data_root, assets, args.start_date or start, mode, [ProviderRouter()])
    for symbol, reason in failures.items():
        print(f"{symbol}: {reason}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
