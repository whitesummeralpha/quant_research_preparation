"""Run weekly NSE examples or an external target CSV."""
import argparse
import csv
import hashlib
import json
from datetime import date, timedelta
from pathlib import Path

import backtesting
import polars as pl
from backtesting import Bar, Config, load_bars, load_nse, load_targets, run


def weekly_targets(bars, sessions, symbols, strategy, picks):
    """Use the final scheduled session of each ISO week after 20-session warm-up."""
    targets = {}
    for index in range(20, len(sessions)):
        session = sessions[index]
        if index + 1 < len(sessions) and session.isocalendar()[:2] == sessions[index + 1].isocalendar()[:2]:
            continue
        selected = symbols
        if strategy == "momentum":
            start = sessions[index - 20]
            selected = sorted(symbols, key=lambda symbol: (
                -(bars[session, symbol].close / bars[start, symbol].close - 1), symbol
            ))[:picks]
        targets.update({(session, symbol): 1 / len(selected) for symbol in selected})
    return targets


def synthetic_bars(sessions, symbols):
    """Deterministic example input when the archive is unavailable."""
    return {(session, symbol): Bar(100 + i * (j + 1), 101 + i * (j + 1), 100_000)
            for i, session in enumerate(sessions) for j, symbol in enumerate(symbols)}


def save(output, result, bars, targets, benchmark, metadata):
    output.mkdir(parents=True, exist_ok=False)
    # Parquet preserves the exact normalized engine input for replay and analytical queries.
    pl.DataFrame([dict(session=session, symbol=symbol, open=bar.open,
                       close=bar.close, volume=bar.volume)
                  for (session, symbol), bar in sorted(bars.items())]).write_parquet(output / "bars.parquet")
    tables = {
        "daily": tuple(result["daily"][0]),
        "trades": ("decision_session", "session", "symbol", "ordered_quantity",
                   "filled_quantity", "price", "notional", "cost", "cash_after",
                   "reference_open", "slippage_cost"),
        "orders": ("decision_session", "session", "status"),
        "holdings": ("session", "symbol", "quantity", "close"),
        "adjustments": ("decision_session", "symbol", "proposed_weight", "approved_weight"),
        "targets": ("decision_session", "symbol", "weight"),
        "benchmark": ("session", "level"),
    }
    result["targets"] = [dict(decision_session=session, symbol=symbol, weight=weight)
                         for (session, symbol), weight in sorted(targets.items())]
    result["benchmark"] = [dict(session=session, level=level) for session, level in benchmark.items()]
    for table, fields in tables.items():
        with (output / f"{table}.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fields)
            writer.writeheader()
            writer.writerows(result[table])
    (output / "run.json").write_text(json.dumps(
        dict(metadata, config=result["config"], summary=result["summary"]), indent=2) + "\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    parser.add_argument("--strategy", choices=("momentum", "equal"), default="momentum")
    parser.add_argument("--targets", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--bars", type=Path)
    source.add_argument("--synthetic", action="store_true")
    parser.add_argument("--cache", type=Path, default=Path(".backtest-cache"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cost-bps", type=float, nargs="+")
    parser.add_argument("--slippage-bps", type=float, nargs="+")
    args = parser.parse_args()
    settings = json.loads(args.config.read_text(encoding="utf-8"))
    symbols = settings["symbols"]
    start, end = map(date.fromisoformat, (settings["start"], settings["end"]))
    holidays = set(settings["closed_sessions"])
    extra = set(settings["extra_sessions"])
    sessions = [session for offset in range((end - start).days + 1)
                if ((session := start + timedelta(days=offset)).weekday() < 5
                    or session.isoformat() in extra) and session.isoformat() not in holidays]
    if args.bars:
        if args.bars.suffix.lower() == ".parquet":
            frame = pl.read_parquet(args.bars)
            bars = {(row["session"], row["symbol"]): Bar(row["open"], row["close"], row["volume"])
                    for row in frame.iter_rows(named=True)}
            if len(bars) != frame.height:
                raise ValueError("Duplicate Parquet bar")
        else:
            bars = load_bars(args.bars)
    elif args.synthetic:
        bars = synthetic_bars(sessions, symbols)
    else:
        bars = load_nse(sessions, symbols, args.cache)
    if set(symbols) != {symbol for _, symbol in bars}:
        raise ValueError("Bar symbols must match the configuration universe")

    picks = settings["momentum_picks"]
    if not sessions or not symbols or len(set(symbols)) != len(symbols) or not 1 <= picks <= len(symbols):
        raise ValueError("Require a nonempty calendar and unique universe with valid momentum_picks")
    equal = weekly_targets(bars, sessions, symbols, "equal", picks)
    if not equal and args.targets is None:
        raise ValueError("Weekly examples require at least 21 sessions")
    first = min((session for session, _ in equal), default=sessions[0])
    benchmark_targets = {(first, symbol): 1 / len(symbols) for symbol in symbols}
    benchmark = {row["session"]: row["equity"] for row in
                 run(bars, benchmark_targets, sessions)["daily"]}
    targets = (load_targets(args.targets) if args.targets else
               weekly_targets(bars, sessions, symbols, args.strategy, picks))
    source_files = [Path(__file__), *sorted(Path(backtesting.__file__).parent.glob("*.py"))]
    metadata = dict(settings=settings, strategy="csv" if args.targets else args.strategy,
                    source=str(args.bars) if args.bars else "synthetic" if args.synthetic else "NSE UDiFF CM EQ",
                    code_sha256={file.name: hashlib.sha256(file.read_bytes()).hexdigest()
                                 for file in source_files})
    engine_settings = settings["engine"].copy()
    default_slippage = engine_settings.pop("slippage_bps", 0)
    for rate in args.cost_bps or settings["cost_bps"]:
        for slippage in args.slippage_bps or [default_slippage]:
            config = Config(**engine_settings, cost_bps=rate, slippage_bps=slippage)
            result = run(bars, targets, sessions, config, benchmark=benchmark)
            scenario = f"{rate:g}bps"
            if slippage or args.slippage_bps:
                scenario += f"-{slippage:g}bps-slippage"
            save(args.output / scenario, result, bars, targets, benchmark, metadata)
            print(f"{scenario} {json.dumps(result['summary'])}")


if __name__ == "__main__":
    main()
