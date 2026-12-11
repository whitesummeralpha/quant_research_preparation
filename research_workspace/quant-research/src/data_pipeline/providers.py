"""Daily vendor adapters. Dates passed to providers use an exclusive end."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
import csv
from datetime import date, timedelta
from io import BytesIO, StringIO
import json
import math
import os
import random
import time
from typing import TypeVar
from zipfile import BadZipFile, ZipFile

import requests
import yfinance as yf
from curl_cffi import requests as curl_requests

T = TypeVar("T")


@dataclass(frozen=True)
class Instrument:
    symbol: str
    yahoo: str
    region: str
    calendar: str
    stooq: str | None = None
    tiingo: str | None = None
    min_tradable_adv_20d: float = 0
    min_price: float = 0
    quote_multiplier: float = 1
    currency: str | None = None
    end_date: str | None = None
    allow_sparse: bool = False


@dataclass(frozen=True)
class Quote:
    session: date
    raw_close: float | None
    adj_close: float | None
    volume: float | None
    dividend: float = 0.0
    split: float = 0.0
    open: float | None = None
    high: float | None = None
    low: float | None = None
    provider_source: str | None = None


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

    def __init__(self) -> None:
        self.session = curl_requests.Session(impersonate="chrome")

    def fetch(self, instruments: list[Instrument], start: date, end: date) -> dict[str, Download]:
        tickers = [asset.yahoo for asset in instruments]
        frame = retry(lambda: yf.download(
            tickers, start=start.isoformat(), end=end.isoformat(), interval="1d",
            auto_adjust=False, actions=True, group_by="ticker", threads=True, ignore_tz=True,
            session=self.session,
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
                      float(row.get("Stock Splits", 0) or 0),
                      _finite(row.get("Open")), _finite(row.get("High")), _finite(row.get("Low")))
                for index, row in prices.iterrows()
                if math.isfinite(row["Close"]) and math.isfinite(row["Adj Close"])
            ]
            if quotes:
                results[asset.symbol] = Download(self.name, quotes, prices.to_csv(), "csv")
        return results


def _finite(value) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


class StooqProvider(BaseDataProvider):
    name = "stooq"

    def fetch(self, instruments: list[Instrument], start: date, end: date) -> dict[str, Download]:
        results = {}
        for asset in instruments:
            if not asset.stooq:
                continue
            try:
                response = retry(lambda: _get("https://stooq.com/q/d/l/", params={
                    "s": asset.stooq, "d1": start.strftime("%Y%m%d"),
                    "d2": end.strftime("%Y%m%d"), "i": "d",
                }))
            except ProviderError:
                continue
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
        token = os.environ.get("TIINGO_API_KEY") or os.environ.get("TIINGO_TOKEN")
        if not token:
            return {}
        results = {}
        for asset in instruments:
            if not asset.tiingo:
                continue
            try:
                response = retry(lambda: _get(
                    f"https://api.tiingo.com/tiingo/daily/{asset.tiingo}/prices",
                    headers={"Authorization": f"Token {token}"},
                    params={"startDate": start.isoformat(), "endDate": end.isoformat()},
                ))
            except ProviderError:
                continue
            quotes = [
                Quote(day, float(row["close"]), float(row["adjClose"]),
                      float(row["volume"]), float(row["divCash"]),
                      float(row["splitFactor"]) if row["splitFactor"] != 1 else 0,
                      _finite(row.get("open")), _finite(row.get("high")), _finite(row.get("low")))
                for row in response.json()
                if start <= (day := date.fromisoformat(row["date"][:10])) < end
            ]
            if quotes:
                results[asset.symbol] = Download(self.name, quotes, response.text, "json")
        return results


class NSEBhavcopyProvider(BaseDataProvider):
    """Fetch one UDiFF cash-equity archive per date, shared across symbols."""

    name = "nse"

    def __init__(self) -> None:
        self.session = requests.Session()

    def fetch(self, instruments: list[Instrument], start: date, end: date) -> dict[str, Download]:
        if (end - start).days > 14 or start < date(2024, 7, 8):
            return {}
        symbols = {asset.yahoo.removesuffix(".NS"): asset.symbol for asset in instruments}
        quotes: dict[str, list[Quote]] = {symbol: [] for symbol in symbols.values()}
        payloads: dict[str, list[dict]] = {symbol: [] for symbol in symbols.values()}
        for offset in range((end - start).days):
            day = start + timedelta(days=offset)
            filename = f"BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"
            try:
                reply = self.session.get(
                    "https://nsearchives.nseindia.com/content/cm/" + filename,
                    headers={"User-Agent": "Mozilla/5.0"}, timeout=8,
                )
                reply.raise_for_status()
                with ZipFile(BytesIO(reply.content)) as archive:
                    member, = [name for name in archive.namelist() if name.lower().endswith(".csv")]
                    text = archive.read(member).decode("utf-8-sig")
            except (requests.RequestException, BadZipFile, ValueError):
                continue
            for row in csv.DictReader(StringIO(text)):
                symbol = symbols.get(row.get("TckrSymb"))
                close = _finite(row.get("ClsPric"))
                if not symbol or row.get("SctySrs") != "EQ" or close is None or close <= 0:
                    continue
                quotes[symbol].append(Quote(
                    day, close, None, _finite(row.get("TtlTradgVol")),
                    open=_finite(row.get("OpnPric")), high=_finite(row.get("HghPric")),
                    low=_finite(row.get("LwPric")),
                ))
                payloads[symbol].append(row)
        return {symbol: Download(self.name, rows, json.dumps(payloads[symbol]), "json")
                for symbol, rows in quotes.items() if rows}


class ProviderRouter(BaseDataProvider):
    """Route by market and preserve the distinction between raw and adjusted prices."""

    name = "router"
    EUROPE_AND_JAPAN = {"GB", "UK", "DE", "FR", "NL", "CH", "EU", "JP"}

    def __init__(self, providers: list[BaseDataProvider] | None = None) -> None:
        candidates = providers if providers is not None else [
            NSEBhavcopyProvider(), TiingoProvider(), StooqProvider(), YFinanceProvider(),
        ]
        self.providers = {provider.name: provider for provider in candidates}

    def route(self, region: str) -> tuple[str, ...]:
        if region == "IN":
            return "nse", "yfinance"
        if region == "US":
            return "tiingo", "stooq", "yfinance"
        if region in self.EUROPE_AND_JAPAN:
            return "stooq", "yfinance"
        return ("yfinance",)

    def fetch(self, instruments: list[Instrument], start: date, end: date) -> dict[str, Download]:
        result = {}
        for region in sorted({asset.region for asset in instruments}):
            remaining = {asset.symbol: asset for asset in instruments if asset.region == region}
            exchange: dict[str, Download] = {}
            adjusted_only: dict[str, Download] = {}
            for name in self.route(region):
                provider = self.providers.get(name)
                if not provider or not remaining:
                    continue
                candidates = list(remaining.values())
                size = 20 if name == "yfinance" else len(candidates)
                for offset in range(0, len(candidates), size):
                    try:
                        batches = provider.fetch(candidates[offset:offset + size], start, end)
                    except (ProviderError, requests.RequestException):
                        continue
                    for symbol, batch in batches.items():
                        if symbol not in remaining or not batch.quotes:
                            continue
                        if name == "nse":
                            exchange[symbol] = batch
                        elif not any(q.raw_close is not None and q.adj_close is not None
                                     for q in batch.quotes):
                            adjusted_only[symbol] = batch
                        else:
                            raw = exchange.get(symbol)
                            result[symbol] = _overlay_nse(batch, raw) if raw else batch
                            remaining.pop(symbol)
            result.update({symbol: adjusted_only[symbol] for symbol in remaining if symbol in adjusted_only})
        return result


def _overlay_nse(adjusted: Download, raw: Download) -> Download:
    from dataclasses import replace

    exchange = {quote.session: quote for quote in raw.quotes}
    rows = []
    for quote in adjusted.quotes:
        official = exchange.get(quote.session)
        if not official or official.raw_close is None or not quote.raw_close or quote.adj_close is None:
            rows.append(quote)
            continue
        rows.append(replace(
            official,
            adj_close=official.raw_close * quote.adj_close / quote.raw_close,
            dividend=quote.dividend, split=quote.split,
            provider_source=f"nse+{adjusted.source}",
        ))
    return Download(adjusted.source, rows, json.dumps({"adjusted": adjusted.payload, "nse": raw.payload}), "json")
