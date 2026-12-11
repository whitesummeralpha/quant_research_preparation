"""Weekly NSE momentum strategy and matched investable-universe benchmark."""
from datetime import date, time, timedelta
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3

import duckdb
import polars as pl

from data_pipeline.loader import load_bars
from evaluation.diagnostics import benchmark_exposure, portfolio_summary
from .daily_ledger_engine import prepare_decision, simulate_ledger


def input_manifest(root: Path, start: date, end: date) -> list[dict]:
    with closing(sqlite3.connect(root / "metadata.db")) as db:
        paths = db.execute("SELECT path FROM partitions WHERE region='IN' "
                           "AND year BETWEEN ? AND ? ORDER BY year,path", (start.year, end.year))
        return [{"path": path, "sha256": sha256((root / path).read_bytes()).hexdigest()}
                for (path,) in paths]


def load_pit_bars(database: Path, end: date) -> pl.DataFrame:
    """Read official bars and past-only daily membership; key holdings by security ID."""
    with duckdb.connect(str(database), read_only=True) as db:
        relation = db.sql("""
            WITH ranking AS (
                SELECT security_id,date
                FROM nse_pit_liquidity
                WHERE date<=? AND eq_days_126=126 AND close>=20 AND median_turnover_126>0
                QUALIFY row_number() OVER (
                    PARTITION BY date ORDER BY median_turnover_126 DESC,security_id
                )<=500
            ), selected AS (
                SELECT date,security_id,isin,symbol,open,close,adj_close,turnover
                FROM nse_pit_daily WHERE date<=?
                QUALIFY row_number() OVER (
                    PARTITION BY security_id,date ORDER BY series='EQ' DESC, volume DESC,isin
                )=1
            )
            SELECT s.date AS session, CAST(s.date AS TIMESTAMPTZ) AS timestamp,
                   s.security_id AS symbol, s.symbol AS display_symbol,s.isin,'IN' AS region,
                   s.open,s.close AS raw_close,s.adj_close,
                   median(s.turnover) OVER (PARTITION BY s.security_id ORDER BY s.date
                       ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING) AS adv_20d,
                   r.security_id IS NOT NULL AS in_universe
            FROM selected s LEFT JOIN ranking r USING(security_id,date)
        """, params=[end, end])
        arrow = getattr(relation, "to_arrow_table", None)
        return pl.from_arrow(arrow() if arrow else relation.fetch_arrow_table())


def signals(bars: pl.DataFrame, config: dict, start: date) -> tuple:
    lookback = int(config["lookback"])
    picks = int(config["top_n"])
    cap = float(config["max_weight"])
    floor = float(config["min_adv_20d_inr"])
    if lookback < 1 or floor < 0:
        raise ValueError("Invalid lookback or liquidity floor")
    price = pl.col("adj_close")
    features = (bars.sort("symbol", "session").with_columns(
        (price / price.shift(lookback).over("symbol") - 1).alias("factor"),
        (pl.col("in_universe") & (pl.col("adv_20d") >= floor)
         & price.is_finite() & (price > 0)).fill_null(False).alias("in_universe"),
    ).filter(pl.col("session") >= start))
    days = sorted(set(features["session"]))
    if len(days) < 2:
        raise ValueError("NSE baseline requires at least two sessions")
    rebalance = {day for day, following in zip(days, days[1:])
                 if day.isocalendar()[:2] != following.isocalendar()[:2]}
    strategy, benchmark = {}, {}
    for (day,), group in features.filter(pl.col("session").is_in(rebalance)).group_by("session"):
        eligible = set(group.filter("in_universe")["symbol"])
        ranking = (group.filter(pl.col("factor").is_finite())
                   .sort(["factor", "symbol"], descending=[True, False])["symbol"].to_list())
        strategy[day] = prepare_decision(ranking, eligible, picks, cap)
        benchmark[day] = prepare_decision(sorted(eligible), eligible, None, 1.0)
    return features, strategy, benchmark


def run_nse(config: dict) -> dict:
    if config.get("region") != "IN" or config.get("weighting") != "long_only":
        raise ValueError("The NSE next-open baseline requires region IN and long_only weights")
    if config.get("rebalance") != "weekly":
        raise ValueError("The NSE next-open baseline requires weekly rebalancing")
    start, end = (date.fromisoformat(str(config[key])) for key in ("start", "end"))
    root = Path(config["data_root"])
    warmup = start - timedelta(days=max(90, 3 * int(config["lookback"])))
    database = Path(config["pit_db"]) if config.get("pit_db") else None
    bars = (load_pit_bars(database, end).filter(pl.col("session") >= warmup) if database
            else load_bars(root, region="IN", start=warmup, end=end))
    features, strategy, benchmark = signals(bars, config, start)
    if not any(decision.weights for decision in strategy.values()):
        raise ValueError("No eligible momentum targets in the requested period")
    fee = float(config["cost_bps"])
    tiers = sorted({0.0, fee, *map(float, config.get("cost_sensitivity_bps", [0, 10, 20, 35]))})
    options = {
        "initial_cash": float(config["initial_cash_inr"]),
        "exchange_tz": "Asia/Kolkata",
        "opening_time": time.fromisoformat(config["opening_time"]),
        "opening_overrides": {date.fromisoformat(str(day)): time.fromisoformat(value)
                              for day, value in config.get("opening_overrides", {}).items()},
        "terminal_missing_sessions": config.get("terminal_missing_sessions"),
        "delisting_haircut": float(config.get("delisting_haircut", 0.0)),
    }

    base = None
    summaries = {}
    for bps in tiers:
        test = simulate_ledger(features, strategy, cost_bps=bps, **options)
        summaries[bps] = portfolio_summary(test.daily)
        if bps == fee:
            base = test
    bench = simulate_ledger(features, benchmark, cost_bps=fee, **options)
    assert base is not None
    fields = ("cagr", "sharpe", "sortino", "max_drawdown", "annual_turnover")
    sensitivity = [
        dict(cost_bps=bps, **{f"gross_{key}": summaries[0.0][key] for key in fields},
             **{f"net_{key}": summary[key] for key in fields})
        for bps, summary in summaries.items()
    ]
    stability = []
    for (year,), frame in base.daily.with_columns(pl.col("date").dt.year().alias("year")).group_by(
        "year", maintain_order=True
    ):
        reg = benchmark_exposure(frame, bench.daily)
        frame = frame.with_columns((1 + pl.col("net_return")).cum_prod().alias("equity"))
        stability.append(dict(year=year, **portfolio_summary(frame), **reg))
    exposure = benchmark_exposure(base.daily, bench.daily)
    summary = dict(
        **summaries[fee], **exposure,
        max_realized_weight=base.daily["max_weight"].max(),
        mean_effective_bets=base.daily.filter(pl.col("effective_bets") > 0)["effective_bets"].mean(),
        transaction_cost_inr=base.daily["costs_inr"].sum(),
        trades=base.trades.height,
        terminal_exits=base.trades.filter(pl.col("event") == "DELIST_OR_MERGER").height,
    )
    return dict(features=features, strategy=base, benchmark=bench,
                sensitivity=sensitivity, stability=stability, summary=summary,
                inputs=([{"path": str(database), "sha256": sha256(database.read_bytes()).hexdigest()}]
                        if database else input_manifest(root, warmup, end)),
                benchmark_summary=portfolio_summary(bench.daily))
