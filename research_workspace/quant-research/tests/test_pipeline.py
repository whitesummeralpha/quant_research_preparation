from datetime import UTC, date, datetime, timedelta
from pathlib import Path
import sqlite3

import exchange_calendars as xcals
import polars as pl
import pytest

from backtest.vectorized_engine import build_weights, simulate
from data_pipeline.ingest import update
from data_pipeline.loader import load_bars
from data_pipeline.providers import BaseDataProvider, Download, Instrument, Quote
from features.alpha_engine import factors, forward_returns

ASSET = Instrument("AAPL", "AAPL", "US", "XNYS")
CALENDAR = xcals.get_calendar("XNYS")
SESSIONS = [day.date() for day in CALENDAR.sessions_in_range("2025-01-02", "2025-02-28")]
NOW = datetime(2025, 3, 1, 12, tzinfo=UTC)


class FixtureProvider(BaseDataProvider):
    name = "fixture"

    def __init__(self, multiplier: float = 1):
        self.multiplier = multiplier
        self.starts: list[date] = []

    def fetch(self, instruments: list[Instrument], start: date, end: date) -> dict[str, Download]:
        self.starts.append(start)
        quotes = [Quote(day, 100 + i, (100 + i) * self.multiplier, 10_000)
                  for i, day in enumerate(SESSIONS) if start <= day < end]
        return {asset.symbol: Download(self.name, quotes, "fixture", "csv") for asset in instruments}


def test_incremental_replay_and_adjustment_repair(tmp_path: Path):
    provider = FixtureProvider()
    start = SESSIONS[0]
    assert update(tmp_path, [ASSET], start, "full", [provider], NOW) == {}
    original = load_bars(tmp_path)
    assert update(tmp_path, [ASSET], start, "incremental", [provider], NOW) == {}
    assert provider.starts[-1] == SESSIONS[-1] - timedelta(days=5)
    assert original.equals(load_bars(tmp_path))
    assert original.select("symbol", "timestamp").unique().height == len(SESSIONS)

    provider.multiplier = .5
    repair_time = NOW + timedelta(hours=1)
    assert update(tmp_path, [ASSET], start, "incremental", [provider], repair_time) == {}
    assert provider.starts[-1] == start
    repaired = load_bars(tmp_path)
    assert repaired.height == original.height
    assert load_bars(tmp_path, as_of=NOW).equals(original)
    assert load_bars(tmp_path, as_of=repair_time).equals(repaired)
    assert repaired["adj_close"][0] == original["adj_close"][0] / 2
    with sqlite3.connect(tmp_path / "metadata.db") as db:
        assert db.execute("SELECT count(*) FROM events WHERE status='repair'").fetchone()[0] == 1


def test_future_price_cannot_change_earlier_features_weights_or_pnl(tmp_path: Path):
    assert update(tmp_path, [ASSET], SESSIONS[0], "full", [FixtureProvider()], NOW) == {}
    original = load_bars(tmp_path)
    cutoff = original["timestamp"][-2]
    changed = original.with_columns(
        pl.when(pl.col("timestamp") > cutoff).then(pl.col("adj_close") * 2)
        .otherwise(pl.col("adj_close")).alias("adj_close")
    )
    early = pl.col("timestamp") <= cutoff
    first = factors(original, lookback=5)
    second = factors(changed, lookback=5)
    assert first.filter(early).equals(second.filter(early))
    weights = build_weights(first, 1, "long_only")
    changed_weights = build_weights(second, 1, "long_only")
    assert weights.filter(early).equals(changed_weights.filter(early))
    one = simulate(original, weights, 10)
    two = simulate(changed, changed_weights, 10)
    assert one.filter(early).equals(two.filter(early))
    assert two["gross_return"][-1] != one["gross_return"][-1]
    labels = forward_returns(original, [1])
    assert labels["forward_1"][-2] == pytest.approx(
        original["adj_close"][-1] / original["adj_close"][-2] - 1
    )


def test_india_and_japan_historical_sessions_and_unchanged_partition(tmp_path: Path):
    india = Instrument("INFY.NS", "INFY.NS", "IN", "XBOM")
    japan = Instrument("7203.T", "7203.T", "JP", "XTKS")
    vendor_days = {"IN": date(2015, 1, 26), "JP": date(2015, 1, 12)}

    class HistoricalProvider(BaseDataProvider):
        name = "historical"

        def fetch(self, instruments, start, end):
            results = {}
            for asset in instruments:
                calendar = xcals.get_calendar(asset.calendar)
                days = {day.date() for day in calendar.sessions_in_range(
                    "2015-12-20", (end - timedelta(days=1)).isoformat()
                )}
                days.add(vendor_days[asset.region])
                quotes = [Quote(day, 100, 100, 1000) for day in sorted(days) if start <= day < end]
                results[asset.symbol] = Download(self.name, quotes, "fixture", "csv")
            return results

    assets = [india, japan]
    provider = HistoricalProvider()
    start = date(2015, 1, 1)
    first = datetime(2016, 1, 4, 23, tzinfo=UTC)
    later = first + timedelta(days=1)
    assert update(tmp_path, assets, start, "full", [provider], first) == {}
    before = {}
    for region in vendor_days:
        path = tmp_path / "processed" / "1d" / region / "year=2015" / "month=12" / "data.parquet"
        before[path] = (path.stat().st_mtime_ns, path.read_bytes())
    assert update(tmp_path, assets, start, "incremental", [provider], later) == {}
    assert update(tmp_path, assets, start, "incremental", [provider], later) == {}
    for path, expected in before.items():
        assert (path.stat().st_mtime_ns, path.read_bytes()) == expected
    bars = load_bars(tmp_path)
    assert not bars.select("symbol", "timestamp").is_duplicated().any()
    for region, day in vendor_days.items():
        row, = bars.filter((pl.col("region") == region) & (pl.col("session") == day)).to_dicts()
        assert row["exchange_tz"] in {"Asia/Kolkata", "Asia/Calcutta", "Asia/Tokyo"}
        close = (10, 0) if region == "IN" else (6, 0)
        assert (row["timestamp"].hour, row["timestamp"].minute) == close


def test_liquidity_uses_only_prior_price_and_volume(tmp_path):
    from data_pipeline.universe_sync import liquidity_columns
    from data_pipeline.providers import Instrument

    assert update(tmp_path, [ASSET], SESSIONS[0], "full", [FixtureProvider()], NOW) == {}
    bars = load_bars(tmp_path)
    asset = Instrument("AAPL", "AAPL", "US", "XNYS", min_price=2,
                       min_tradable_adv_20d=1000)
    t = bars["timestamp"][20]
    forward = bars.with_columns(
        pl.when(pl.col("timestamp") >= t).then(0.01).otherwise(pl.col("raw_close")).alias("raw_close"),
        pl.when(pl.col("timestamp") >= t).then(0.0).otherwise(pl.col("volume")).alias("volume"),
    )
    original = liquidity_columns(bars, asset)
    modified = liquidity_columns(forward, asset)
    assert original.filter(pl.col("timestamp") <= t).select("adv_20d", "in_universe").equals(
        modified.filter(pl.col("timestamp") <= t).select("adv_20d", "in_universe")
    )
    assert modified["in_universe"][20]
    assert not modified["in_universe"][21]


def test_illiquid_symbols_are_retained_but_are_ineligible(tmp_path):
    from data_pipeline.storage import SCHEMA

    thin = Instrument("THIN", "THIN", "US", "XNYS",
                      min_tradable_adv_20d=6_000_000, min_price=2)
    assert update(tmp_path, [ASSET, thin], SESSIONS[0], "full", [FixtureProvider()], NOW) == {}
    bars = load_bars(tmp_path)
    assert bars.schema == SCHEMA
    assert set(bars["symbol"]) == {"AAPL", "THIN"}
    assert not bars.filter(pl.col("symbol") == "THIN")["in_universe"].any()
    assert not bars.select("symbol", "timestamp").is_duplicated().any()



def test_incremental_vendor_omission_preserves_previously_published_session(tmp_path):
    class OmittingProvider(FixtureProvider):
        def fetch(self, instruments, start, end):
            batches = super().fetch(instruments, start, end)
            return {symbol: Download(batch.source,
                                     [row for row in batch.quotes if row.session != SESSIONS[-1]],
                                     batch.payload, batch.extension)
                    for symbol, batch in batches.items()}

    start = SESSIONS[0]
    assert update(tmp_path, [ASSET], start, "full", [FixtureProvider()], NOW) == {}
    original = load_bars(tmp_path)
    assert update(tmp_path, [ASSET], start, "incremental", [OmittingProvider()],
                  NOW + timedelta(minutes=1)) == {}
    assert load_bars(tmp_path).equals(original)


def test_monthly_migration_and_shard_merge(tmp_path):
    from contextlib import closing
    from data_pipeline.regional import merge
    from data_pipeline.storage import connect
    from shutil import copyfile
    import json

    root = tmp_path / "root"
    source = tmp_path / "worker"
    shard = tmp_path / "shards" / "region-US"
    initial = [ASSET]
    assert update(root, initial, SESSIONS[0], "full", [FixtureProvider()], NOW) == {}
    original = load_bars(root)
    original.write_parquet(root / "processed/1d/US/year=2025/data.parquet")
    with closing(connect(root)) as db, db:
        db.execute("DELETE FROM partitions")
        db.execute("INSERT INTO partitions(region,year,path) VALUES ('US',2025,?)",
                   ("processed/1d/US/year=2025/data.parquet",))
    import shutil
    shutil.copytree(root, source)
    assert update(source, initial, SESSIONS[0], "incremental", [FixtureProvider()],
                  NOW + timedelta(days=1)) == {}
    shard.mkdir(parents=True)
    shutil.copytree(source / "processed", shard / "processed")
    copyfile(source / "metadata.db", shard / "metadata.db")
    (shard / "shard.json").write_text(json.dumps(
        {"region": "US", "symbols": ["AAPL"], "rows": original.height, "runs": [], "errors": {}}
    ), encoding="utf-8")
    merge(root, tmp_path / "shards", {"US"})
    assert load_bars(root).equals(original)
    assert (root / "processed/1d/US/year=2025/month=01/data.parquet").is_file()
    assert not (root / "processed/1d/US/year=2025/data.parquet").exists()
