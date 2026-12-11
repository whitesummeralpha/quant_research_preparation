from datetime import UTC, date, datetime, time, timedelta

import polars as pl
import pytest

from backtest.daily_ledger_engine import Decision, prepare_decision, simulate_ledger


def test_next_open_split_cap_cost_and_pnl_to_the_penny():
    dates = [date(2026, 11, 23) + timedelta(days=offset)
             for offset in [0, 1, 2, 3, 4, 7, 8, 9, 10, 11]]
    rows = []
    for index, day in enumerate(dates):
        for symbol in ("A", "B", "C"):
            if symbol == "A":
                raw_close = 100 if index <= 5 else 52 if index < 8 else 55
                opening = 100 if index <= 5 else 54 if index == 8 else raw_close
                close = raw_close / 2 if index <= 5 else raw_close
            else:
                raw_close = opening = close = 20
            rows.append(dict(session=day, symbol=symbol, open=opening, raw_close=raw_close,
                             adj_close=close, split=2.0 if index == 6 and symbol == "A" else 0.0))
    entry = prepare_decision(["C", "A", "B"], {"A", "B"}, picks=2, max_weight=0.4)
    assert entry.weights == {"A": 0.4, "B": 0.4}
    replay = simulate_ledger(pl.DataFrame(rows), {dates[4]: entry, dates[7]: Decision({}, {})},
                             cost_bps=15, initial_cash=10_000, exchange_tz="Asia/Kolkata",
                             opening_time=time(9, 15))
    buy_a, buy_b, sell_a, sell_b = replay.trades.to_dicts()
    assert (buy_a["signal_date"], buy_a["execution_date"]) == (dates[4], dates[5])
    assert buy_a["timestamp"] == datetime(2026, 11, 30, 3, 45, tzinfo=UTC)
    assert buy_a["exec_price"] == 50 and buy_a["quantity"] == 80
    assert buy_b["exec_price"] == 20 and buy_b["quantity"] == 200
    assert buy_a["target_weight"] == buy_b["target_weight"] == 0.4
    assert buy_a["limit_applied"] and buy_b["limit_applied"]
    assert buy_a["transaction_cost"] == buy_b["transaction_cost"] == 6.0
    assert set(replay.limits.select("symbol", "reason").iter_rows()) == {
        ("A", "weight_cap"), ("B", "weight_cap"), ("C", "liquidity"),
    }
    assert replay.daily["cash"][5] == pytest.approx(1988.00, abs=0.005)
    assert replay.daily["daily_pnl_net"][5] == pytest.approx(-12.00, abs=0.005)
    assert replay.daily["daily_pnl_net"][6] == pytest.approx(160.00, abs=0.005)
    assert sell_a["exec_price"] == 54 and sell_a["quantity"] == 80
    assert sell_a["transaction_cost"] == pytest.approx(6.48, abs=0.005)
    assert sell_b["transaction_cost"] == 6.0
    assert replay.daily["net_asset_value"][-1] == pytest.approx(10_295.52, abs=0.005)
    grouped = replay.holdings.group_by("date").agg(pl.col("daily_pnl_net").sum().alias("check"))
    checked = replay.daily.join(grouped, on="date", how="left")
    assert checked["check"].fill_null(0).to_list() == pytest.approx(
        checked["daily_pnl_net"].to_list(), abs=0.005,
    )


@pytest.mark.parametrize(("haircut","proceeds"), [(0,500),(.5,250),(1,0)])
def test_terminal_exit_does_not_credit_cash_before_fifth_missing_session(haircut, proceeds):
    dates = [date(2025, 1, 6) + timedelta(days=i) for i in (0,1,2,3,4,7,8,9,10)]
    rows = [dict(session=day, symbol=symbol, open=10, raw_close=10, adj_close=10)
            for i, day in enumerate(dates) for symbol in ("A", "B")
            if symbol == "B" or i < 3]
    result = simulate_ledger(pl.DataFrame(rows), {dates[0]: Decision({"A": .5}, {})},
                             cost_bps=15, initial_cash=1000, exchange_tz="Asia/Kolkata",
                             opening_time=time(9,15), terminal_missing_sessions=5,
                             delisting_haircut=haircut)
    trade, = result.trades.filter(pl.col("event")=="DELIST_OR_MERGER").to_dicts()
    assert trade["execution_date"] == dates[7]
    assert trade["reference_price_date"] == dates[2]
    assert trade["last_close"] == 10
    assert trade["traded_notional"] == proceeds
    assert trade["transaction_cost"] == pytest.approx(proceeds * .0015)
    assert result.daily["cash"][6] == pytest.approx(499.25)
    assert result.daily["net_asset_value"][-1] == pytest.approx(499.25+proceeds*.9985)


def test_integer_starting_cash_keeps_precision_after_long_warmup():
    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(128)]
    bars = pl.DataFrame([dict(session=day, symbol="A", open=10, raw_close=10, adj_close=10)
                         for day in days])
    replay = simulate_ledger(bars, {days[-2]: Decision({"A": 0.5}, {})}, cost_bps=15,
                             initial_cash=1000, exchange_tz="Asia/Kolkata", opening_time=time(9, 15))
    assert replay.daily["net_asset_value"][-1] == pytest.approx(999.25)
    assert replay.daily["cash"][-1] == pytest.approx(499.25)
