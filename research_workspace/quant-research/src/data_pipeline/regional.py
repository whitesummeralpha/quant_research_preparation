"""Run a regional shard and merge its output through one SQLite writer."""
import argparse
from contextlib import closing
from datetime import UTC, datetime
from filecmp import cmp
import json
from pathlib import Path
from shutil import copyfile
from uuid import uuid4

from .ingest import settings, update
from .listing_discovery import sync
from .loader import load_bars
from .providers import ProviderRouter
from .storage import connect
from .universe_sync import enrolled_instruments


def worker(root: Path, config: Path, region: str, artifact: Path, historical: bool) -> None:
    start, seed = settings(config)
    assets = [item for item in seed + enrolled_instruments(config, root) if item.region == region]
    with closing(connect(root)) as db:
        before = {row[0] for row in db.execute("SELECT id FROM runs")}
    errors = {}
    if assets and region != "IN":
        errors = update(root, assets, start, "incremental", [ProviderRouter()])
    sync(root, config, 250, selected=region, historical=historical)
    if region == "IN" and not historical:
        # Raw bulk admission runs first. Adjusted histories progress separately.
        sync(root, config, 250, selected=region, historical=True)
    bars = load_bars(root, region=region)
    if bars.select("symbol", "timestamp").is_duplicated().any():
        raise ValueError(f"{region}: duplicate keys in worker output")
    artifact.mkdir(parents=True, exist_ok=True)
    symbols = bars["symbol"].unique().to_list()
    with closing(connect(root)) as db:
        paths = [row[0] for row in db.execute("SELECT path FROM partitions WHERE region=?", (region,))]
        runs = [row[0] for row in db.execute("SELECT id FROM runs") if row[0] not in before]
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        for path in paths:
            dest = artifact / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            copyfile(root / path, dest)
        copyfile(root / "metadata.db", artifact / "metadata.db")
    (artifact / "shard.json").write_text(json.dumps(dict(
        region=region, symbols=symbols, runs=runs, errors=errors, rows=bars.height,
    )), encoding="utf-8")
    print(f"{region}: {len(symbols)} published symbols, {bars.height} rows, {len(errors)} recurring failures")


def merge(root: Path, artifacts: Path, expected: set[str]) -> None:
    now = datetime.now(UTC).isoformat()
    seen = set()
    with closing(connect(root)) as db:
        for manifest in sorted(artifacts.glob("*/shard.json")):
            shard = json.loads(manifest.read_text(encoding="utf-8"))
            region = shard["region"]
            if region not in expected or region in seen:
                raise ValueError(f"Unexpected or repeated shard {region}")
            seen.add(region)
            origin = manifest.parent
            with closing(connect(origin)) as source, db:
                paths = source.execute("SELECT region,year,path,month FROM partitions WHERE region=?",
                                       (region,)).fetchall()
                new_paths = {row[2] for row in paths}
                old_paths = {row[0] for row in db.execute("SELECT path FROM partitions WHERE region=?", (region,))}
                if not new_paths and old_paths:
                    raise ValueError(f"{region}: shard would remove the published region")
                changed = set()
                for path in sorted(new_paths):
                    dest = root / path
                    if dest.exists() and cmp(origin / path, dest, shallow=False):
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if dest.exists():
                        archive = Path(".history") / region / f"{uuid4().hex}.parquet"
                        (root / archive).parent.mkdir(parents=True, exist_ok=True)
                        copyfile(dest, root / archive)
                        db.execute("UPDATE partition_versions SET path=? WHERE path=?",
                                   (archive.as_posix(), path))
                    copyfile(origin / path, dest)
                    changed.add(path)
                    if dest.stat().st_size >= 50_000_000:
                        raise ValueError(f"Parquet partition exceeds 50 MB: {path}")
                for path in old_paths - new_paths:
                    archive = Path(".history") / region / f"{uuid4().hex}.parquet"
                    (root / archive).parent.mkdir(parents=True, exist_ok=True)
                    (root / path).replace(root / archive)
                    db.execute("UPDATE partition_versions SET path=? WHERE path=?",
                               (archive.as_posix(), path))
                db.execute("DELETE FROM partitions WHERE region=?", (region,))
                db.executemany("INSERT INTO partitions(region,year,path,month) VALUES (?,?,?,?)", paths)
                db.execute("DELETE FROM listing_inventory WHERE region=?", (region,))
                db.executemany(
                    "INSERT INTO listing_inventory(region,symbol,yahoo,last_seen,status,checked_at,error,end_date) "
                    "VALUES (?,?,?,?,?,?,?,?)", source.execute(
                        "SELECT region,symbol,yahoo,last_seen,status,checked_at,error,end_date "
                        "FROM listing_inventory WHERE region=?", (region,)))
                for symbol in shard["symbols"]:
                    row = source.execute("SELECT * FROM watermarks WHERE symbol=?", (symbol,)).fetchone()
                    if row:
                        db.execute("INSERT OR REPLACE INTO watermarks VALUES (?,?,?)", row)
                for run_id in shard["runs"]:
                    db.execute("INSERT OR IGNORE INTO runs VALUES (?,?,?,?)",
                               source.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone())
                    db.executemany("INSERT INTO events VALUES (?,?,?,?)",
                                   source.execute("SELECT * FROM events WHERE run_id=?", (run_id,)))
                for row_region, year, path, month in paths:
                    if path in changed:
                        db.execute("INSERT INTO partition_versions(region,year,observed_at,path,month) "
                                   "VALUES (?,?,?,?,?)", (row_region, year, now, path, month))
                print(f"Merged {region}: {shard['rows']} rows, {len(shard['errors'])} recurring failures")
        with db:
            run_id = uuid4().hex
            db.execute("INSERT INTO runs VALUES (?,?,?,?)", (run_id, now, now, "ok"))
            for region in sorted(expected - seen):
                db.execute("INSERT INTO events VALUES (?,?,?,?)",
                           (run_id, region, "failed", "Regional artifact missing; existing data retained"))
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    bars = load_bars(root)
    if not seen or bars.is_empty() or bars.select("symbol", "timestamp").is_duplicated().any():
        raise ValueError("Global dataset is empty or has duplicate keys")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["worker", "merge"])
    parser.add_argument("--config", type=Path, default=Path("configs/universe.yaml"))
    parser.add_argument("--data-root", type=Path, default=Path("data"))
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--region")
    parser.add_argument("--regions")
    parser.add_argument("--historical", action="store_true")
    args = parser.parse_args()
    if args.action == "worker":
        if not args.region:
            parser.error("--region is required")
        worker(args.data_root, args.config, args.region, args.artifacts, args.historical)
    else:
        if not args.regions:
            parser.error("--regions is required")
        merge(args.data_root, args.artifacts, set(args.regions.split(",")))


if __name__ == "__main__":
    main()
