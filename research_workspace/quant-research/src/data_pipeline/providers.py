"""Daily vendor adapters. Dates passed to providers use an exclusive end."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from io import StringIO
import math
import os
import random
import time
from typing import TypeVar

import requests
import yfinance as yf

T = TypeVar("T")


@dataclass(frozen=True)
class Instrument:
    symbol: str
    yahoo: str
    region: str
    calendar: str
    stooq: str | None = None
    tiingo: str | None = None


@dataclass(frozen=True)
class Quote:
    session: date
    raw_close: float | None
    adj_close: float
    volume: float | None
    dividend: float = 0.0
    split: float = 0.0


@dataclass(frozen=True)
class Download:
    source: str
    quotes: list[Quote]
    payload: str
    extension: str


class ProviderError(RuntimeError):
    pass


def retry(operation: Callable[[], T], attempts: int = 3) -> T:
    for attempt in range(attempts):
        time.sleep(random.uniform(0.2, 0.6))
        try:
            return operation()
        except Exception as exc:
            if attempt == attempts - 1:
                # Vendor errors may embed credentials in URLs.
                raise ProviderError("Vendor request failed") from None
            time.sleep(2 ** attempt + random.random())
    raise AssertionError("Retry requires at least one attempt")


class BaseDataProvider(ABC):
    name: str

    @abstractmethod
    def fetch(self, instruments: list[Instrument], start: date, end: date) -> dict[str, Download]:
        """Return available symbols for [start, end)."""


class YFinanceProvider(BaseDataProvider):
    name = "yfinance"

    def fetch(self, instruments: list[Instrument], start: date, end: date) -> dict[str, Download]:
        tickers = [asset.yahoo for asset in instruments]
        frame = retry(lambda: yf.download(
            tickers, start=start.isoformat(), end=end.isoformat(), interval="1d",
            auto_adjust=False, actions=True, group_by="ticker", threads=False, ignore_tz=True,
            progress=False, multi_level_index=True, timeout=20,
        ))
        results = {}
        for asset in instruments:
            if frame is None or frame.empty or asset.yahoo not in frame.columns.get_level_values(0):
                continue
            prices = frame[asset.yahoo]
            if not {"Close", "Adj Close", "Volume"}.issubset(prices.columns):
                continue
            quotes = [
                Quote(index.date(), float(row["Close"]), float(row["Adj Close"]),
                      float(row["Volume"]), float(row.get("Dividends", 0) or 0),
                      float(row.get("Stock Splits", 0) or 0))
                for index, row in prices.iterrows()
                if math.isfinite(row["Close"]) and math.isfinite(row["Adj Close"])
            ]
            if quotes:
                results[asset.symbol] = Download(self.name, quotes, prices.to_csv(), "csv")
        return results


class StooqFallbackProvider(BaseDataProvider):
    name = "stooq"

    def fetch(self, instruments: list[Instrument], start: date, end: date) -> dict[str, Download]:
        import csv

        results = {}
        for asset in instruments:
            if not asset.stooq:
                continue
            response = retry(lambda: _get("https://stooq.com/q/d/l/", params={
                "s": asset.stooq, "d1": start.strftime("%Y%m%d"),
                "d2": end.strftime("%Y%m%d"), "i": "d",
            }))
            quotes = [
                Quote(day, None, float(row["Close"]), None)
                for row in csv.DictReader(StringIO(response.text))
                if row.get("Date") and row.get("Close")
                and start <= (day := date.fromisoformat(row["Date"])) < end
            ]
            if quotes:
                results[asset.symbol] = Download(self.name, quotes, response.text, "csv")
        return results


def _get(url: str, **kwargs) -> requests.Response:
    response = requests.get(url, timeout=30, **kwargs)
    response.raise_for_status()
    return response


class TiingoProvider(BaseDataProvider):
    name = "tiingo"

    def fetch(self, instruments: list[Instrument], start: date, end: date) -> dict[str, Download]:
        token = os.environ.get("TIINGO_TOKEN")
        if not token:
            return {}
        results = {}
        for asset in instruments:
            if not asset.tiingo:
                continue
            response = retry(lambda: _get(
                f"https://api.tiingo.com/tiingo/daily/{asset.tiingo}/prices",
                headers={"Authorization": f"Token {token}"},
                params={"startDate": start.isoformat(), "endDate": end.isoformat()},
            ))
            quotes = [
                Quote(day, float(row["close"]), float(row["adjClose"]),
                      float(row["volume"]), float(row["divCash"]),
                      float(row["splitFactor"]) if row["splitFactor"] != 1 else 0)
                for row in response.json()
                if start <= (day := date.fromisoformat(row["date"][:10])) < end
            ]
            if quotes:
                results[asset.symbol] = Download(self.name, quotes, response.text, "json")
        return results
