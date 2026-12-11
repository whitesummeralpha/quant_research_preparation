from datetime import date, timedelta

import pytest

from backtesting import Bar, Config, load_bars, load_targets, run

SESSIONS = [date(2025, 1, 6) + timedelta(days=i) for i in range(4)]
D0, D1, D2, D3 = SESSIONS


def market():
    prices = {"A": [(9, 10), (20, 22), (30, 33), (33, 34)],
              "B": [(4, 5), (5, 5), (10, 11), (12, 12)]}
    return {(session, symbol): Bar(*pair, 100)
            for symbol, series in prices.items() for session, pair in zip(SESSIONS, series)}


def test_next_open_and_no_new_targets():
    result = run(market(), {(D0, "A"): .5}, SESSIONS, Config(initial_cash=1000))
    trade, = result["trades"]
    assert (trade["decision_session"], trade["session"], trade["price"]) == (D0, D1, 20)
    assert trade["filled_quantity"] == 25
    assert [row["equity"] for row in result["daily"]] == [1000, 1050, 1325, 1350]


def test_omitted_and_zero_liquidate():
    targets = {(D0, "A"): .5, (D1, "B"): .5, (D2, "B"): 0}
    result = run(market(), targets, SESSIONS, Config(initial_cash=1000))
    assert [(t["symbol"], t["filled_quantity"]) for t in result["trades"]] == [
        ("A", 25), ("A", -25), ("B", 62.5), ("B", -62.5)]
    assert result["daily"][-1]["cash"] == 1375


def test_cost_accounting_and_gross_counterfactual():
    targets = {(D0, "A"): 1}
    levels = dict(zip(SESSIONS, [100, 101, 105, 110]))
    result = run(market(), targets, SESSIONS, Config(initial_cash=1000, cost_bps=100),
                 benchmark=levels)
    trade, = result["trades"]
    assert trade["ordered_quantity"] == 50
    assert trade["notional"] == pytest.approx(1000 / 1.01)
    assert trade["cost"] == pytest.approx(trade["notional"] * .01)
    assert result["summary"]["total_cost"] == trade["cost"]
    assert result["summary"]["benchmark_return"] == pytest.approx(.1)
    day = result["daily"][1]
    assert day["equity"] == pytest.approx(1100 / 1.01)
    assert day["gross_equity"] == 1100
    assert day["cash"] == pytest.approx(0)


def test_missing_open_defers_basket_and_risk_logs_approved_weights():
    bars = market()
    bars[D1, "B"] = Bar(None, 5, 100)
    result = run(bars, {(D0, "A"): .8, (D0, "B"): .8}, SESSIONS,
                 Config(position_limit=.5, gross_limit=.8))
    assert [row["status"] for row in result["orders"]] == ["deferred", "executed"]
    assert {row["session"] for row in result["trades"]} == {D2}
    assert [row["approved_weight"] for row in result["adjustments"]] == [.4, .4]


def test_liquidity_uses_decision_close_and_volume():
    result = run(market(), {(D0, "B"): .5}, SESSIONS, Config(min_close_notional=501))
    assert result["trades"] == []
    assert result["adjustments"][0]["approved_weight"] == 0


def test_missing_bars_and_csv_duplicates(tmp_path):
    bars = market()
    del bars[D1, "A"]
    with pytest.raises(ValueError, match="Missing 1 bars"):
        run(bars, {}, SESSIONS)
    file = tmp_path / "targets.csv"
    file.write_text("decision_session,symbol,weight\n2025-01-06,A,0\n", encoding="utf-8")
    assert load_targets(file) == {(D0, "A"): 0}
    file.write_text("decision_session,symbol,weight\n2025-01-06,A,0\n2025-01-06,A,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate target"):
        load_targets(file)
    file.write_text("session,symbol,open,close\n2025-01-06,A,,10\n", encoding="utf-8")
    assert load_bars(file) == {(D0, "A"): Bar(None, 10)}


def test_slippage_is_adverse_on_both_sides_and_gross_excludes_it():
    targets = {(D0, "A"): 1, (D1, "A"): 0}
    config = Config(initial_cash=1000, cost_bps=100, slippage_bps=100)
    result = run(market(), targets, SESSIONS, config)
    buy, sell = result["trades"]
    assert buy["price"] == pytest.approx(20.2)
    assert sell["price"] == pytest.approx(29.7)
    assert buy["cash_after"] == pytest.approx(0)
    assert buy["slippage_cost"] == pytest.approx(buy["filled_quantity"] * .2)
    assert sell["slippage_cost"] == pytest.approx(-sell["filled_quantity"] * .3)
    assert result["daily"][-1]["gross_equity"] == pytest.approx(1500)
    assert result["summary"]["total_execution_cost"] == pytest.approx(
        sum(trade["cost"] + trade["slippage_cost"] for trade in (buy, sell)))


def test_benchmark_relative_risk_on_matching_returns():
    benchmark = dict(zip(SESSIONS, [1000, 1050, 1325, 1350]))
    result = run(market(), {(D0, "A"): .5}, SESSIONS, Config(initial_cash=1000),
                 benchmark=benchmark)
    summary = result["summary"]
    assert summary["annualized_volatility"] > 0
    assert summary["annualized_tracking_error"] == 0
    assert summary["annualized_information_ratio"] is None
