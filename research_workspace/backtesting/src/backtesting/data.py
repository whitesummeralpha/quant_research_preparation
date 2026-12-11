"""Daily CSV inputs and NSE cash-market bhavcopy archive adapter."""
import csv
import io
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen
from zipfile import ZipFile

NSE_ARCHIVE = "https://nsearchives.nseindia.com/content/cm/"


def session_date(value):
    if isinstance(value, date) and type(value) is date:
        return value
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError(f"Expected YYYY-MM-DD, got {value!r}")
    return date.fromisoformat(value)


def number(value, label, minimum=0):
    value = float(value)
    if not math.isfinite(value) or value < minimum:
        raise ValueError(f"Invalid {label}: {value}")
    return value


@dataclass(frozen=True)
class Bar:
    open: float | None
    close: float
    volume: float | None = None

    def __post_init__(self):
        for label in ("open", "close", "volume"):
            value = getattr(self, label)
            if value is None and label != "close":
                continue
            value = number(value, label)
            if label != "volume" and value == 0:
                raise ValueError(f"Zero {label} price")
            object.__setattr__(self, label, value)


def read_csv(path, fields):
    with open(path, newline="", encoding="utf-8-sig") as file:
        rows = csv.DictReader(file)
        if not set(fields).issubset(rows.fieldnames or ()):
            raise ValueError(f"{path} requires columns {', '.join(fields)}")
        return list(rows)


def load_bars(path):
    bars = {}
    for row in read_csv(path, ("session", "symbol", "open", "close")):
        key = session_date(row["session"]), row["symbol"]
        if key in bars:
            raise ValueError(f"Duplicate bar: {key}")
        bars[key] = Bar(row["open"] or None, row["close"], row.get("volume") or None)
    return bars


def load_targets(path):
    targets = {}
    for row in read_csv(path, ("decision_session", "symbol", "weight")):
        key = session_date(row["decision_session"]), row["symbol"]
        if key in targets:
            raise ValueError(f"Duplicate target: {key}")
        targets[key] = number(row["weight"], "weight")
    return targets


def load_nse(sessions, symbols, cache):
    """Load EQ bars for explicit NSE sessions, caching original ZIP responses."""
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    bars = {}
    symbols = set(symbols)
    for session in map(session_date, sessions):
        name = f"BhavCopy_NSE_CM_0_0_0_{session:%Y%m%d}_F_0000.csv.zip"
        path = cache / name
        cached = path.exists()
        if cached:
            payload = path.read_bytes()
        else:
            request = Request(NSE_ARCHIVE + name, headers={"User-Agent": "quant-research/0.1"})
            with urlopen(request, timeout=15) as response:
                payload = response.read()
        found = set()
        with ZipFile(io.BytesIO(payload)) as archive:
            with archive.open(name.removesuffix(".zip")) as raw:
                for row in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig")):
                    if session_date(row["TradDt"]) != session:
                        raise ValueError(f"Archive session mismatch: {name}")
                    symbol = row["TckrSymb"]
                    if row["SctySrs"] != "EQ" or symbol not in symbols:
                        continue
                    key = session, symbol
                    if key in bars:
                        raise ValueError(f"Duplicate NSE bar: {key}")
                    bars[key] = Bar(row["OpnPric"] or None, row["ClsPric"], row["TtlTradgVol"])
                    found.add(symbol)
        if found != symbols:
            raise ValueError(f"{session} missing EQ bars: {sorted(symbols - found)}")
        if not cached:
            temporary = NamedTemporaryFile(dir=cache, delete=False)
            temporary_path = Path(temporary.name)
            try:
                with temporary:
                    temporary.write(payload)
                temporary_path.replace(path)
            finally:
                temporary_path.unlink(missing_ok=True)
    return bars
