"""Refresh official listing inventories and backfill a bounded batch of candidates."""
from __future__ import annotations

import argparse
from contextlib import closing
import csv
from datetime import UTC, datetime, timedelta
from io import BytesIO, StringIO
from pathlib import Path
import re
from uuid import uuid4
from zipfile import ZipFile

import requests
import yaml

from .ingest import settings, update
from .providers import NSEBhavcopyProvider, ProviderRouter, TiingoProvider
from .storage import connect
from .universe_sync import instruments

NSE_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
NASDAQ_DIRECTORY = "https://www.nasdaqtrader.com/dynamic/SymDir/"
JPX_URL = "https://www.jpx.co.jp/english/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_e.xlsx"
TIINGO_DIRECTORY = "https://apimedia.tiingo.com/docs/tiingo/daily/supported_tickers.zip"
US_LISTED_EXCHANGES = {"NASDAQ", "NYSE", "AMEX", "NYSE MKT", "NYSE ARCA", "BATS", "NYSE NAT", "IEX"}
MARKET_SUFFIXES = {
    "CA": (".TO", ".V", ".CN"), "BR": (".SA",), "GB": (".L",), "DE": (".DE",),
    "FR": (".PA",), "NL": (".AS",), "CH": (".SW",), "HK": (".HK",),
    "CN": (".SS", ".SZ"), "KR": (".KS", ".KQ"), "TW": (".TW", ".TWO"),
    "AU": (".AX",), "SG": (".SI",),
}
NON_EQUITY = re.compile(r"\b(warrants?|rights?|units?|preferred|notes?|debentures?|test)\b", re.I)


def parse_nse(text: str) -> dict[str, str]:
    symbols = {}
    for row in csv.DictReader(StringIO(text.lstrip("\ufeff"))):
        row = {key.strip(): (value or "").strip() for key, value in row.items() if key}
        symbol = row.get("SYMBOL", "")
        if symbol and row.get("SERIES") == "EQ":
            symbols[f"{symbol}.NS"] = f"{symbol}.NS"
    return symbols


def parse_us(text: str, symbol_key: str) -> dict[str, str]:
    symbols = {}
    for row in csv.DictReader(StringIO(text.lstrip("\ufeff")), delimiter="|"):
        symbol = (row.get(symbol_key) or "").strip()
        name = row.get("Security Name") or ""
        if (not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", symbol)
                or row.get("Test Issue") != "N" or row.get("ETF") != "N"
                or NON_EQUITY.search(name)):
            continue
        symbols[symbol] = symbol.replace(".", "-")
    return symbols


def download(url: str) -> requests.Response:
    response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=45)
    response.raise_for_status()
    return response


def discover(region: str) -> dict[str, str]:

    if region == "IN":
        listings = parse_nse(download(NSE_URL).text)
    elif region == "US":
        listings = (parse_us(download(NASDAQ_DIRECTORY + "nasdaqlisted.txt").text, "Symbol")
                    | parse_us(download(NASDAQ_DIRECTORY + "otherlisted.txt").text, "NASDAQ Symbol"))
    elif region == "JP":
        import pandas as pd

        frame = pd.read_excel(BytesIO(download(JPX_URL).content), dtype=str)
        listings = {}
        for row in frame.itertuples(index=False, name=None):
            if len(row) >= 4 and re.fullmatch(r"[0-9][0-9A-Z]{3}", str(row[1])) and any(
                value in str(row[3]).lower() for value in ("prime", "standard", "growth")
            ):
                listings[f"{row[1]}.T"] = f"{row[1]}.T"
    elif region in MARKET_SUFFIXES:
        import financedatabase as fd

        frame = fd.Equities().select()
        candidates = frame["symbol"].tolist() if "symbol" in frame.columns else frame.index
        listings = {str(symbol): str(symbol) for symbol in candidates
                    if str(symbol).endswith(MARKET_SUFFIXES[region])}
    else:
        raise ValueError(f"No official listing adapter for {region}")
    if len(listings) < 10:
        raise ValueError(f"{region}: listing source returned only {len(listings)} valid entries")
    return listings


def delisted_us(start, current: dict[str, str], now: datetime) -> dict[str, str]:
    with ZipFile(BytesIO(download(TIINGO_DIRECTORY).content)) as archive:
        member, = [name for name in archive.namelist() if name.endswith(".csv")]
        text = archive.read(member).decode("utf-8-sig")
    return {row["ticker"]: row["endDate"][:10] for row in csv.DictReader(StringIO(text))
            if row.get("priceCurrency") == "USD" and row.get("assetType") == "Stock"
            and row.get("exchange") in US_LISTED_EXCHANGES
            and row["ticker"] not in current and row.get("endDate")
            and start.isoformat() <= row["endDate"][:10] < (now - timedelta(days=14)).date().isoformat()}


def sync(root: Path, config_path: Path, limit: int, selected: str | None = None,
         historical: bool = False) -> None:
    start, seed = settings(config_path)
    seed_symbols = {asset.symbol for asset in seed}
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    now = datetime.now(UTC)
    router = ProviderRouter()
    with closing(connect(root)) as db:
        for region in config.get("discover_regions", []):
            if selected and selected != region:
                continue
            try:
                listings = discover(region)
            except (requests.RequestException, ValueError, OSError) as exc:
                print(f"{region}: inventory refresh failed ({exc}); keeping the previous inventory")
                with db:
                    run_id = uuid4().hex
                    db.execute("INSERT INTO runs VALUES (?,?,?,?)",
                               (run_id, now.isoformat(), now.isoformat(), "failed"))
                    db.execute("INSERT INTO events VALUES (?,?,?,?)",
                               (run_id, region, "failed", "Listing directory unavailable"))
                continue
            with db:
                db.executemany(
                    "INSERT INTO listing_inventory(region,symbol,yahoo,last_seen) VALUES (?,?,?,?) "
                    "ON CONFLICT(region,symbol) DO UPDATE SET last_seen=excluded.last_seen, "
                    "status=CASE WHEN listing_inventory.status='inactive' THEN 'admitted' "
                    "ELSE listing_inventory.status END,end_date=NULL",
                    [(region, symbol, yahoo, now.isoformat())
                     for symbol, yahoo in listings.items() if symbol not in seed_symbols],
                )
                db.execute(
                    "UPDATE listing_inventory SET status='inactive' WHERE region=? "
                    "AND last_seen<>? AND status IN ('admitted','bulk') AND end_date IS NULL",
                    (region, now.isoformat()),
                )
            if region == "US" and historical:
                try:
                    archive = delisted_us(start, listings, now)
                except (requests.RequestException, ValueError, OSError) as exc:
                    print(f"US historical directory unavailable: {exc}")
                else:
                    with db:
                        db.executemany("INSERT OR IGNORE INTO listing_inventory"
                                       "(region,symbol,yahoo,last_seen,end_date) VALUES (?,?,?,?,?)",
                                       [(region, symbol, symbol, now.isoformat(), last)
                                        for symbol, last in archive.items() if symbol not in seed_symbols])
            if region == "IN" and not historical:
                # One Bhavcopy per date serves every equity, with no per-symbol cap.
                candidates = [asset for asset in seed if asset.region == region]
                candidates += instruments({"markets": config["markets"], "symbols": [
                    {"symbol": symbol, "yahoo": yahoo, "region": region}
                    for symbol, yahoo in listings.items() if symbol not in seed_symbols
                ]}, config_path.parent)
                failures = update(root, candidates, now.date() - timedelta(days=7),
                                  "full", [NSEBhavcopyProvider()], now)
                with db:
                    db.executemany("UPDATE listing_inventory SET status='bulk',checked_at=?,error=NULL "
                                   "WHERE region=? AND symbol=? AND status NOT IN ('admitted','historical')",
                                   [(now.isoformat(), region, asset.symbol) for asset in candidates
                                    if asset.symbol not in failures])
                print(f"IN bulk: {len(candidates) - len(failures)}/{len(candidates)} with official bars")
                return
            rows = db.execute(
                "SELECT symbol,yahoo,end_date FROM listing_inventory WHERE region=? "
                "AND (last_seen=? OR (? AND end_date IS NOT NULL)) "
                "AND (status IN ('pending','pruned') OR (? AND status='bulk') "
                "OR (status='failed' AND checked_at<=?)) "
                "ORDER BY checked_at IS NOT NULL, checked_at, symbol LIMIT ?",
                (region, now.isoformat(), historical, historical, (now - timedelta(days=1)).isoformat(), limit),
            ).fetchall()
            if rows:
                candidates = instruments({"markets": config["markets"], "symbols": [
                    {"symbol": symbol, "yahoo": yahoo, "region": region,
                     "allow_sparse": True,
                     **({"tiingo": symbol, "end_date": last} if last else {})}
                    for symbol, yahoo, last in rows
                ]}, config_path.parent)
                failures = {}
                for archived in (False, True):
                    batch = [asset for asset in candidates if bool(asset.end_date) == archived]
                    if batch:
                        failures.update(update(root, batch, start, "full",
                                               [TiingoProvider()] if archived else [router], now))
                with db:
                    for asset in candidates:
                        status = ("failed" if asset.symbol in failures else
                                  "historical" if asset.end_date else "admitted")
                        db.execute(
                            "UPDATE listing_inventory SET status=?,checked_at=?,error=? "
                            "WHERE region=? AND symbol=?",
                            (status, now.isoformat(), failures.get(asset.symbol), region, asset.symbol),
                        )
            counts = db.execute("SELECT status,count(*) FROM listing_inventory WHERE region=? "
                                "GROUP BY status ORDER BY status", (region,)).fetchall()
            print(f"{region}: {len(listings)} listed candidates, tried {len(rows)}; {dict(counts)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/universe.yaml"))
    parser.add_argument("--data-root", type=Path, default=Path("data"))
    parser.add_argument("--limit", type=int, default=250, help="History requests per market per run")
    parser.add_argument("--region")
    parser.add_argument("--historical", action="store_true")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    sync(args.data_root, args.config, args.limit, args.region, args.historical)


if __name__ == "__main__":
    main()
