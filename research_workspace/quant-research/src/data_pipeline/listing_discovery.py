"""Refresh official listing inventories and backfill a bounded batch of candidates."""
from __future__ import annotations

import argparse
from contextlib import closing
import csv
from datetime import UTC, datetime, timedelta
from io import StringIO
from pathlib import Path
import re

import requests
import yaml

from .ingest import settings, update
from .providers import ProviderRouter
from .storage import connect
from .universe_sync import instruments

NSE_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
NASDAQ_DIRECTORY = "https://www.nasdaqtrader.com/dynamic/SymDir/"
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


def discover(region: str) -> dict[str, str]:
    def download(url: str) -> str:
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=25)
        response.raise_for_status()
        return response.text

    if region == "IN":
        listings = parse_nse(download(NSE_URL))
    elif region == "US":
        listings = (parse_us(download(NASDAQ_DIRECTORY + "nasdaqlisted.txt"), "Symbol")
                    | parse_us(download(NASDAQ_DIRECTORY + "otherlisted.txt"), "NASDAQ Symbol"))
    else:
        raise ValueError(f"No official listing adapter for {region}")
    if len(listings) < 100:
        raise ValueError(f"{region}: listing source returned only {len(listings)} valid entries")
    return listings


def sync(root: Path, config_path: Path, limit: int) -> None:
    start, seed = settings(config_path)
    seed_symbols = {asset.symbol for asset in seed}
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    now = datetime.now(UTC)
    router = ProviderRouter()
    with closing(connect(root)) as db:
        for region in config.get("discover_regions", []):
            try:
                listings = discover(region)
            except (requests.RequestException, ValueError) as exc:
                print(f"{region}: inventory refresh failed ({exc}); keeping the previous inventory")
                continue
            with db:
                db.executemany(
                    "INSERT INTO listing_inventory(region,symbol,yahoo,last_seen) VALUES (?,?,?,?) "
                    "ON CONFLICT(region,symbol) DO UPDATE SET last_seen=excluded.last_seen, "
                    "status=CASE WHEN listing_inventory.status='inactive' THEN 'admitted' "
                    "ELSE listing_inventory.status END",
                    [(region, symbol, yahoo, now.isoformat())
                     for symbol, yahoo in listings.items() if symbol not in seed_symbols],
                )
                db.execute(
                    "UPDATE listing_inventory SET status='inactive' WHERE region=? "
                    "AND last_seen<>? AND status='admitted'", (region, now.isoformat()),
                )
            rows = db.execute(
                "SELECT symbol,yahoo FROM listing_inventory WHERE region=? AND last_seen=? "
                "AND (status='pending' OR (status IN ('failed','pruned') AND checked_at<=?)) "
                "ORDER BY checked_at IS NOT NULL, checked_at, symbol LIMIT ?",
                (region, now.isoformat(), (now - timedelta(days=7)).isoformat(), limit),
            ).fetchall()
            if rows:
                candidates = instruments({"markets": config["markets"], "symbols": [
                    {"symbol": symbol, "yahoo": yahoo, "region": region} for symbol, yahoo in rows
                ]}, config_path.parent)
                failures = update(root, candidates, start, "full", [router], now)
                with db:
                    for asset in candidates:
                        screened = db.execute("SELECT status FROM liquidity_screen WHERE symbol=?",
                                              (asset.symbol,)).fetchone()
                        status = ("failed" if asset.symbol in failures or not screened
                                  else "admitted" if screened[0] == "retained" else "pruned")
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
    parser.add_argument("--limit", type=int, default=12, help="New or retry candidates per market per run")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    sync(args.data_root, args.config, args.limit)


if __name__ == "__main__":
    main()
