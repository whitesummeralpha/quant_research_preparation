from contextlib import closing
from datetime import UTC, date, datetime, timedelta

import polars as pl

from data_pipeline.report import aggregate, format_digest, snapshot
from data_pipeline.storage import SCHEMA, connect
from evaluation.diagnostics import factor_diagnostics


def _set_bars(root, assets):
    now = datetime(2025, 1, 6, 21, tzinfo=UTC)
    with closing(connect(root)) as db, db:
        for region, symbols in assets.items():
            relative = f"processed/1d/{region}/year=2025/data.parquet"
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            records = [dict(symbol=symbol, region=region, session=date(2025, 1, 6),
                            timestamp=now, source="tiingo", provider_source="tiingo",
                            adj_close=100.0, raw_close=100.0, volume=12.0)
                       for symbol in symbols]
            pl.DataFrame(records, schema=SCHEMA).write_parquet(target)
            db.execute("INSERT OR REPLACE INTO partitions(region,year,path) VALUES (?,?,?)", (region, 2025, relative))


def test_digest_counts_regions_and_listing_transitions(tmp_path):
    _set_bars(tmp_path, {"US": ["A"], "IN": ["B.NS"]})
    with closing(connect(tmp_path)) as db, db:
        db.execute("INSERT INTO listing_inventory(region,symbol,yahoo,last_seen,status,checked_at,error) VALUES ('IN','B.NS','B.NS','2025-01-06','admitted',NULL,NULL)")
    before = snapshot(tmp_path)
    _set_bars(tmp_path, {"US": ["A", "C"], "IN": ["B.NS"]})
    with closing(connect(tmp_path)) as db, db:
        db.execute("UPDATE listing_inventory SET status='inactive' WHERE symbol='B.NS'")
        db.execute("INSERT INTO listing_inventory(region,symbol,yahoo,last_seen,status,checked_at,error) VALUES ('US','C','C','2025-01-06','admitted',NULL,NULL)")
        db.execute("INSERT INTO runs VALUES ('run', ?, NULL, 'ok')", (datetime.now(UTC).isoformat(),))
        db.execute("INSERT INTO events VALUES ('run','C','replaced','')")
        db.execute("INSERT INTO events VALUES ('run','X','failed','rate limited <429>')")
    digest = aggregate(before, snapshot(tmp_path), "success")
    regions = {item["region"]: item for item in digest["regions"]}
    assert digest["rows_added"] == 1 and digest["rows"] == 3 and digest["zero_duplicates"]
    assert regions["US"]["discovered"] == regions["US"]["admitted"] == regions["US"]["updated"] == 1
    assert regions["IN"]["inactive"] == 1 and regions["IN"]["active"] == 0
    plain, html = format_digest(digest)
    assert "rate limited <429>" in plain
    assert "rate limited &lt;429&gt;" in html
    assert "tiingo" in html


def test_rank_ic_reports_positive_and_negative_rank_agreement():
    dates = [datetime(2025, 1, 6, tzinfo=UTC) + timedelta(days=i) for i in range(2)]
    data = pl.DataFrame({"region": ["US"] * 6, "timestamp": [dates[0]] * 3 + [dates[1]] * 3,
                         "in_universe": [True] * 6, "factor": [1, 2, 3] * 2,
                         "forward_1": [0.1, 0.2, 0.3, 0.3, 0.2, 0.1]})
    daily, decay = factor_diagnostics(data, [1], 2)
    assert daily["rank_ic"].round(8).to_list() == [1.0, -1.0]
    assert decay["mean_rank_ic"][0] == decay["icir"][0] == 0.0
