from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from zipfile import ZipFile

import pytest
import requests

from data_pipeline.ingest import _normalized
from data_pipeline.providers import (
    BaseDataProvider, Download, Instrument, NSEBhavcopyProvider, ProviderRouter, Quote,
)
from data_pipeline.storage import SCHEMA

DAY = date(2025, 2, 3)


class MockProvider(BaseDataProvider):
    def __init__(self, name, quotes, *, fail=False):
        self.name = name
        self.quotes = quotes
        self.fail = fail
        self.calls = []

    def fetch(self, instruments, start, end):
        self.calls.append([asset.symbol for asset in instruments])
        if self.fail:
            raise requests.HTTPError("503")
        return {asset.symbol: Download(self.name, self.quotes[asset.symbol], "", "csv")
                for asset in instruments if asset.symbol in self.quotes}


@pytest.mark.parametrize(("region", "expected"), [
    ("IN", ("nse", "yfinance")), ("US", ("tiingo", "stooq", "yfinance")),
    ("JP", ("stooq", "yfinance")), ("UK", ("stooq", "yfinance")),
    ("CH", ("stooq", "yfinance")), ("AU", ("yfinance",)),
])
def test_market_routes(region, expected):
    assert ProviderRouter([]).route(region) == expected


def test_fallback_handles_http_error_and_missing_symbol():
    assets = [Instrument(ticker, ticker, "US", "XNYS") for ticker in ("A", "B")]
    quote = Quote(DAY, 100, 99, 1000, open=98, high=101, low=96)
    first = MockProvider("tiingo", {}, fail=True)
    second = MockProvider("stooq", {"A": [Quote(DAY, None, 99, None)]})
    third = MockProvider("yfinance", {"A": [quote]})
    result = ProviderRouter([first, second, third]).fetch(assets, DAY, DAY + timedelta(days=1))
    assert first.calls == second.calls == third.calls == [["A", "B"]]
    assert set(result) == {"A"}
    assert result["A"].source == "yfinance"


def test_nse_bulk_archive_and_normalized_schema(monkeypatch):
    archive = BytesIO()
    with ZipFile(archive, "w") as file:
        file.writestr("data.csv", "TckrSymb,SctySrs,ClsPric,OpnPric,HghPric,LwPric,TtlTradgVol\n"
                      "INFY,EQ,101,98,105,97,5000\nTCS,EQ,201,198,205,197,9000\n")
    assets = [Instrument(symbol + ".NS", symbol + ".NS", "IN", "XBOM", currency="INR")
              for symbol in ("INFY", "TCS")]
    calls = []

    def get(url, **kwargs):
        calls.append(url)
        response = requests.Response()
        response.status_code = 200
        response._content = archive.getvalue()
        return response

    nse = NSEBhavcopyProvider()
    monkeypatch.setattr(nse.session, "get", get)
    secondary = MockProvider("yfinance", {asset.symbol: [Quote(DAY, 100, 90, 100)]
                                          for asset in assets})
    out = ProviderRouter([nse, secondary]).fetch(assets, DAY, DAY + timedelta(days=1))
    assert len(calls) == 1
    now = datetime(2025, 2, 4, tzinfo=UTC)
    nse_row = _normalized(assets[0], out["INFY.NS"], now)
    assert nse_row.schema == SCHEMA
    assert nse_row["provider_source"][0] == "nse+yfinance"
    assert nse_row["open"][0] == 98
    assert nse_row["adj_close"][0] == pytest.approx(90.9)
    for source, quote in (
        ("tiingo", Quote(DAY, 100, 90, 100, open=98)),
        ("yfinance", Quote(DAY, 100, 90, 100, open=98)),
        ("stooq", Quote(DAY, None, 90, None)),
    ):
        frame = _normalized(assets[0], Download(source, [quote], "", "csv"), now)
        assert frame.schema == SCHEMA
        assert frame["currency"][0] == "INR"
        assert frame["provider_source"][0] == source
