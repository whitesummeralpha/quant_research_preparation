from contextlib import closing
from pathlib import Path

from data_pipeline.listing_discovery import parse_nse, parse_us
from data_pipeline.storage import connect
from data_pipeline.universe_sync import enrolled_instruments


def test_exchange_parsers_exclude_etfs_and_non_equity_series():
    assert parse_nse("SYMBOL, SERIES\nINFY, EQ\nFUND, BE\n") == {"INFY.NS": "INFY.NS"}
    raw = ("NASDAQ Symbol|Security Name|ETF|Test Issue\n"
           "BRK.B|Berkshire Class B Common Stock|N|N\n"
           "SPY|SPDR ETF|Y|N\nXW|Example Warrant|N|N\n")
    assert parse_us(raw, "NASDAQ Symbol") == {"BRK.B": "BRK-B"}


def test_only_admitted_catalogue_symbols_enter_daily_ingestion(tmp_path: Path):
    config = tmp_path / "universe.yaml"
    config.write_text("markets: {US: {currency: USD, calendar: XNYS}}", encoding="utf-8")
    with closing(connect(tmp_path)) as db, db:
        for symbol, status in (("PENDING", "pending"), ("LIVE", "admitted"), ("DEAD", "inactive")):
            db.execute("INSERT INTO listing_inventory(region,symbol,yahoo,last_seen,status,checked_at,error) VALUES (?,?,?,?,?,NULL,NULL)",
                       ("US", symbol, symbol, "2026-12-11", status))
    live, = enrolled_instruments(config, tmp_path)
    assert (live.symbol, live.currency, live.calendar) == ("LIVE", "USD", "XNYS")
