"""Next-open long-only execution on a consistently adjusted price basis."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from math import isfinite
from zoneinfo import ZoneInfo

import polars as pl


@dataclass(frozen=True)
class Decision:
    weights: dict[str, float]
    limits: dict[str, str]
    eligible: frozenset[str] | None = None


@dataclass(frozen=True)
class Ledger:
    daily: pl.DataFrame
    trades: pl.DataFrame
    holdings: pl.DataFrame
    limits: pl.DataFrame


def prepare_decision(ranking: list[str], eligible: set[str], picks: int | None,
                     max_weight: float) -> Decision:
    if not 0 < max_weight <= 1 or (picks is not None and picks < 1):
        raise ValueError("Invalid sizing limits")
    limits = {symbol: "liquidity" for symbol in ranking[:picks] if symbol not in eligible}
    selected = [symbol for symbol in ranking if symbol in eligible][:picks]
    if not selected:
        return Decision({}, limits, frozenset(eligible))
    desired = 1 / len(selected)
    if desired > max_weight:
        limits.update({symbol: "weight_cap" for symbol in selected})
    return Decision(dict.fromkeys(selected, min(desired, max_weight)), limits, frozenset(eligible))


def _price(value) -> bool:
    return value is not None and isfinite(value) and value > 0


def simulate_ledger(bars: pl.DataFrame, decisions: dict[date, Decision], *,
                    cost_bps: float, initial_cash: float,
                    exchange_tz: str, opening_time: time,
                    opening_overrides: dict[date, time] | None = None,
                    delisting_haircut: float = 0.0,
                    terminal_missing_sessions: int | None = None) -> Ledger:
    if not isfinite(initial_cash) or initial_cash <= 0 or not 0 <= cost_bps < 10_000:
        raise ValueError("Invalid cash or costs")
    if bars.is_empty() or bars.select("session", "symbol").is_duplicated().any():
        raise ValueError("Require a nonempty panel with unique session/symbol keys")
    if not 0 <= delisting_haircut <= 1 or (
        terminal_missing_sessions is not None and terminal_missing_sessions < 1
    ):
        raise ValueError("Invalid terminal exit settings")
    sessions = sorted(set(bars["session"]))
    if set(decisions) - set(sessions):
        raise ValueError("Decisions must use known sessions")
    if any(sum(item.weights.values()) > 1 + 1e-10 or
           any(not isfinite(w) or w < 0 for w in item.weights.values())
           for item in decisions.values()):
        raise ValueError("Decisions must be nonnegative and unlevered")
    cash = previous = float(initial_cash)
    rate = cost_bps / 10_000
    positions: dict[str, float] = {}
    marks: dict[str, float] = {}
    mark_dates: dict[str, date] = {}
    last_seen: dict[str, int] = {}
    identities: dict[str, tuple[str, str | None]] = {}
    pending = None
    daily, trades, holdings, audits = [], [], [], []
    identity_columns = [column for column in ("display_symbol", "isin") if column in bars.columns]
    orderable = {symbol for decision in decisions.values() for symbol in decision.weights}
    bar_groups = bars.filter(pl.col("symbol").is_in(sorted(orderable))).select(
        "session", "symbol", "open", "raw_close", "adj_close", *identity_columns).sort(
        "session", "symbol").partition_by("session", as_dict=True)
    tz = ZoneInfo(exchange_tz)
    overrides = opening_overrides or {}
    for session_number, day in enumerate(sessions):
        group = bar_groups.get((day,))
        day_bars = {row["symbol"]: row for row in group.iter_rows(named=True)} if group is not None else {}
        opening = {symbol: row["open"] * row["adj_close"] / row["raw_close"]
                   for symbol, row in day_bars.items()
                   if all(_price(row[key]) for key in ("open", "raw_close", "adj_close"))}
        old = positions.copy()
        for symbol in day_bars:
            last_seen[symbol] = session_number
            row = day_bars[symbol]
            identities[symbol] = row.get("display_symbol", symbol), row.get("isin")
        fills: dict[str, float] = {}
        terminal_pnl: dict[str, float] = {}
        fees: dict[str, float] = defaultdict(float)
        traded = 0.0
        opening_equity = cash + sum(qty * opening.get(symbol, marks[symbol])
                                    for symbol, qty in positions.items())
        if pending is not None:
            signal_session, decision = pending
            timestamp = datetime.combine(day, overrides.get(day, opening_time), tzinfo=tz).astimezone(UTC)
            limits = decision.limits.copy()
            if decision.eligible is not None:
                for symbol in set(positions) - decision.eligible:
                    limits[symbol] = "liquidity"
            for symbol in sorted(set(positions) | set(decision.weights) | set(limits)):
                if symbol in limits:
                    audits.append(dict(signal_date=signal_session, execution_date=day, symbol=symbol,
                                       reason=limits[symbol]))
                if symbol not in opening and (symbol in positions or decision.weights.get(symbol, 0)):
                    audits.append(dict(signal_date=signal_session, execution_date=day, symbol=symbol,
                                       reason="missing_adjusted_open"))
            orders = {}
            for symbol in sorted(set(positions) | set(decision.weights)):
                if symbol in opening:
                    orders[symbol] = (decision.weights.get(symbol, 0.0) * opening_equity
                                      / opening[symbol] - positions.get(symbol, 0.0))
            sales = sum(-qty * opening[symbol] for symbol, qty in orders.items() if qty < 0)
            buys = sum(qty * opening[symbol] for symbol, qty in orders.items() if qty > 0)
            scale = min(1.0, max(0.0, cash + sales * (1 - rate)) / (buys * (1 + rate))) if buys else 1.0
            for symbol, requested in sorted(orders.items(), key=lambda row: (row[1] > 0, row[0])):
                quantity = requested * scale if requested > 0 else requested
                cash_limited = requested > 0 and scale < 1 - 1e-12
                if cash_limited:
                    audits.append(dict(signal_date=signal_session, execution_date=day, symbol=symbol,
                                       reason="cash_limit"))
                if abs(quantity) < 1e-12:
                    continue
                price = opening[symbol]
                notional = abs(quantity) * price
                fee = notional * rate
                cash -= quantity * price + fee
                positions[symbol] = positions.get(symbol, 0.0) + quantity
                if abs(positions[symbol]) < 1e-12:
                    positions.pop(symbol)
                traded += notional
                fills[symbol] = quantity
                fees[symbol] = fee
                trades.append(dict(timestamp=timestamp, signal_date=signal_session,
                                   execution_date=day, symbol=identities[symbol][0],
                                   security_id=symbol, isin=identities[symbol][1],
                                   side="BUY" if quantity > 0 else "SELL",
                                   target_weight=decision.weights.get(symbol, 0.0), exec_price=price,
                                   quantity=abs(quantity), traded_notional=notional, transaction_cost=fee,
                                   limit_applied=symbol in limits or cash_limited, cash_after=cash))
        if cash < -1e-7:
            raise ValueError(f"{day}: negative cash")
        if terminal_missing_sessions is not None:
            for symbol in sorted(list(positions)):
                if session_number - last_seen[symbol] < terminal_missing_sessions:
                    continue
                quantity = positions.pop(symbol)
                mark = marks[symbol]
                price = mark * (1 - delisting_haircut)
                notional = price * quantity
                fee = notional * rate
                cash += notional - fee
                traded += notional
                fees[symbol] += fee
                terminal_pnl[symbol] = (price - mark) * quantity
                trades.append(dict(
                    timestamp=datetime.combine(day, time(15, 30), tzinfo=tz).astimezone(UTC),
                    signal_date=None, execution_date=day, symbol=identities[symbol][0],
                    security_id=symbol, isin=identities[symbol][1], side="SELL", target_weight=0.0,
                    exec_price=price, quantity=quantity, traded_notional=notional,
                    transaction_cost=fee, limit_applied=False, cash_after=cash, event="DELIST_OR_MERGER",
                    reference_price_date=mark_dates[symbol], last_close=mark,
                ))
        gross_pnl = 0.0
        for symbol in sorted(set(old) | set(positions) | set(fills)):
            row = day_bars.get(symbol)
            close = row["adj_close"] if row and _price(row["adj_close"]) else marks.get(symbol)
            if close is None:
                raise ValueError(f"{day}: no mark for {symbol}")
            gross = old.get(symbol, 0.0) * (close - marks.get(symbol, close))
            if symbol in fills:
                gross += fills[symbol] * (close - opening[symbol])
            gross += terminal_pnl.get(symbol, 0.0)
            gross_pnl += gross
            marks[symbol] = close
            if row and _price(row["adj_close"]):
                mark_dates[symbol] = day
            holdings.append(dict(date=day, symbol=identities[symbol][0], security_id=symbol,
                                 isin=identities[symbol][1], shares=positions.get(symbol, 0.0),
                                 mark_price=close, market_value=positions.get(symbol, 0.0) * close,
                                 daily_pnl_gross=gross, daily_pnl_net=gross - fees[symbol],
                                 stale_mark=row is None or not _price(row["adj_close"])))
        equity = cash + sum(qty * marks[symbol] for symbol, qty in positions.items())
        costs = sum(fees.values())
        if equity <= 0 or abs(equity - previous - gross_pnl + costs) > max(1e-7, equity * 1e-10):
            raise ValueError(f"{day}: ledger does not reconcile")
        close_weights = [value * marks[symbol] / equity for symbol, value in positions.items()]
        invested = sum(close_weights)
        daily.append(dict(date=day, timestamp=datetime.combine(day, time(), tzinfo=UTC),
                          equity=equity / initial_cash, net_asset_value=equity, cash=cash,
                          gross_return=gross_pnl / previous, net_return=(equity - previous) / previous,
                          daily_pnl_gross=gross_pnl, daily_pnl_net=gross_pnl - costs,
                          turnover=traded / opening_equity, cost=costs / previous, costs_inr=costs,
                          max_weight=max(close_weights, default=0.0),
                          effective_bets=(invested ** 2 / sum(w ** 2 for w in close_weights)
                                          if invested else 0.0)))
        previous = equity
        pending = (day, decisions[day]) if day in decisions else None
    daily_frame = pl.DataFrame(daily)
    h = pl.DataFrame(holdings, schema={
        "date":pl.Date, "symbol":pl.String, "shares":pl.Float64, "mark_price":pl.Float64,
        "security_id":pl.String, "isin":pl.String,
        "market_value":pl.Float64, "daily_pnl_gross":pl.Float64, "daily_pnl_net":pl.Float64,
        "stale_mark":pl.Boolean,
    })
    h = h.join(daily_frame.select("date", "net_asset_value"), on="date").with_columns(
        (pl.col("market_value") / pl.col("net_asset_value")).alias("weight")
    ).drop("net_asset_value").sort("date", "symbol")
    trade_schema = {"timestamp":pl.Datetime("us","UTC"), "signal_date":pl.Date, "execution_date":pl.Date,
                    "symbol":pl.String, "side":pl.String, "target_weight":pl.Float64, "exec_price":pl.Float64,
                    "security_id":pl.String, "isin":pl.String,
                    "quantity":pl.Float64, "traded_notional":pl.Float64, "transaction_cost":pl.Float64,
                    "limit_applied":pl.Boolean, "cash_after":pl.Float64, "event":pl.String,
                    "reference_price_date":pl.Date, "last_close":pl.Float64}
    audit_schema = {"signal_date":pl.Date,"execution_date":pl.Date,"symbol":pl.String,"reason":pl.String}
    return Ledger(daily_frame, pl.DataFrame(trades,schema=trade_schema), h, pl.DataFrame(audits,schema=audit_schema))
