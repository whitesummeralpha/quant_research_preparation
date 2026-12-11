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
