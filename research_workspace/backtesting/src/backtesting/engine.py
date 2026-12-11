"""Long-only daily cash-equity target-weight simulator."""
from dataclasses import asdict, dataclass
from itertools import pairwise
from math import sqrt
from statistics import mean, stdev

from .data import Bar, number, session_date


@dataclass(frozen=True)
class Config:
    initial_cash: float = 100_000
    cost_bps: float = 0
    position_limit: float = 1
    gross_limit: float = 1
    min_close_notional: float | None = None
    slippage_bps: float = 0

    def __post_init__(self):
        for label in ("initial_cash", "cost_bps", "position_limit", "gross_limit",
                      "min_close_notional", "slippage_bps"):
            value = getattr(self, label)
            if value is not None or label != "min_close_notional":
                object.__setattr__(self, label, number(value, label))
        if not (self.initial_cash > 0 and self.cost_bps < 10_000
                and self.slippage_bps < 10_000 and self.position_limit <= 1 and self.gross_limit <= 1):
            raise ValueError("Require positive cash, fees and slippage below 10000 bps, and limits in [0, 1]")


def _validate(bars, targets, sessions):
    sessions = tuple(map(session_date, sessions))
    if not sessions or any(a >= b for a, b in pairwise(sessions)):
        raise ValueError("Sessions must be nonempty, unique and strictly increasing")
    symbols = sorted({symbol for _, symbol in bars})
    if not symbols or any(not symbol or symbol.strip() != symbol for symbol in symbols):
        raise ValueError("Require nonblank symbols without leading or trailing whitespace")
    expected = {(session, symbol) for session in sessions for symbol in symbols}
    missing = expected - bars.keys()
    if missing:
        raise ValueError(f"Missing {len(missing)} bars, including {min(missing)}")
    if bars.keys() != expected or any(not isinstance(bar, Bar) for bar in bars.values()):
        raise ValueError("Bars must contain exactly the supplied sessions with Bar values")
    decisions = {}
    for key, weight in targets.items():
        if key not in expected:
            raise ValueError(f"Unknown target session or symbol: {key}")
        session, symbol = key
        decisions.setdefault(session, {})[symbol] = number(weight, "weight")
    return sessions, symbols, decisions


def _weights(proposed, bars, session, symbols, config, adjustments):
    approved = {}
    for symbol in symbols:
        weight = proposed.get(symbol, 0.0)
        bar = bars[session, symbol]
        if config.min_close_notional is not None and weight > 0:
            if bar.volume is None:
                raise ValueError(f"Missing volume for liquidity check: {session} {symbol}")
            if bar.close * bar.volume < config.min_close_notional:
                weight = 0.0
        approved[symbol] = min(weight, config.position_limit)
    total = sum(approved.values())
    scale = min(1.0, config.gross_limit / total) if total else 1.0
    for symbol in symbols:
        requested = proposed.get(symbol, 0.0)
        final = approved[symbol] * scale
        if requested != final:
            adjustments.append(dict(decision_session=session, symbol=symbol,
                                    proposed_weight=requested, approved_weight=final))
        approved[symbol] = final
    return approved


def _execute(bars, session, decision, weights, shares, cash, rate, slippage, trades):
    prices = {symbol: bars[session, symbol].open for symbol in shares
              if shares[symbol] or weights[symbol]}
    if any(price is None for price in prices.values()):
        return None
    equity = cash + sum(shares[symbol] * price for symbol, price in prices.items())
    orders = {symbol: equity * weights[symbol] / price - shares[symbol]
              for symbol, price in prices.items()}
    sales = sum(-qty * prices[symbol] for symbol, qty in orders.items() if qty < 0)
    buys = sum(qty * prices[symbol] for symbol, qty in orders.items() if qty > 0)
    available = cash + sales * (1 - slippage) * (1 - rate)
    buy_cost = buys * (1 + slippage) * (1 + rate)
    scale = min(1.0, available / buy_cost) if buys else 1.0
    for symbol, ordered in sorted(orders.items(), key=lambda item: item[1]):
        quantity = ordered * scale if ordered > 0 else ordered
        if not ordered:
            continue
        reference_price = prices[symbol]
        price = reference_price * (1 + slippage if quantity > 0 else 1 - slippage)
        notional = abs(quantity) * price
        cost = notional * rate
        shares[symbol] += quantity
        cash -= quantity * price + cost
        if abs(cash) <= equity * 1e-14:
            cash = 0.0
        trades.append(dict(decision_session=decision, session=session, symbol=symbol,
                           ordered_quantity=ordered, filled_quantity=quantity, price=price,
                           notional=notional, cost=cost, cash_after=cash,
                           reference_open=reference_price,
                           slippage_cost=abs(quantity) * abs(price - reference_price)))
    return cash, equity


def _simulate(bars, sessions, symbols, decisions, config, rate, slippage):
    cash = previous = config.initial_cash
    shares = dict.fromkeys(symbols, 0.0)
    daily, trades, adjustments, orders, holdings = [], [], [], [], []
    pending = None
    for session in sessions:
        first_trade = len(trades)
        opening_equity = None
        if pending:
            decision, weights = pending
            execution = _execute(bars, session, decision, weights, shares, cash, rate, slippage, trades)
            status = "deferred"
            if execution is not None:
                cash, opening_equity = execution
                pending = None
                status = "executed"
            orders.append(dict(decision_session=decision, session=session, status=status))
        value = sum(shares[symbol] * bars[session, symbol].close for symbol in symbols)
        equity = cash + value
        session_trades = trades[first_trade:]
        daily.append(dict(session=session, cash=cash, equity=equity,
                          daily_return=equity / previous - 1,
                          exposure=value / equity,
                          turnover=(sum(row["notional"] for row in session_trades)
                                    / opening_equity if opening_equity else 0.0),
                          cost=sum(row["cost"] for row in session_trades),
                          slippage_cost=sum(row["slippage_cost"] for row in session_trades)))
        holdings.extend(dict(session=session, symbol=symbol, quantity=shares[symbol],
                             close=bars[session, symbol].close) for symbol in symbols)
        previous = equity
        if session in decisions:
            if pending:
                orders.append(dict(decision_session=pending[0], session=session,
                                   status="superseded"))
            pending = session, _weights(decisions[session], bars, session, symbols,
                                        config, adjustments)
    if pending:
        orders.append(dict(decision_session=pending[0], session=sessions[-1],
                           status="unfilled_at_end"))
    return daily, trades, adjustments, orders, holdings


def run(bars, targets, sessions, config=Config(), *, benchmark=None):
    """Run net and zero-cost books; benchmark maps each session to a positive level."""
    sessions, symbols, decisions = _validate(bars, targets, sessions)
    daily, trades, adjustments, orders, holdings = _simulate(
        bars, sessions, symbols, decisions, config, config.cost_bps / 10_000,
        config.slippage_bps / 10_000)
    gross, *_ = _simulate(bars, sessions, symbols, decisions, config, 0.0, 0.0)
    if benchmark is not None and set(benchmark) != set(sessions):
        raise ValueError("Benchmark must cover exactly the supplied sessions")
    peak = config.initial_cash
    first_level = previous_level = None
    for row, gross_row in zip(daily, gross, strict=True):
        equity = row["equity"]
        peak = max(peak, equity)
        row.update(net_return=row.pop("daily_return"), gross_return=gross_row["daily_return"],
                   net_cumulative=equity / config.initial_cash - 1,
                   gross_cumulative=gross_row["equity"] / config.initial_cash - 1,
                   gross_equity=gross_row["equity"], drawdown=equity / peak - 1,
                   benchmark_return=None, benchmark_cumulative=None)
        if benchmark is not None:
            level = number(benchmark[row["session"]], "benchmark level")
            if not level:
                raise ValueError("Benchmark levels must be positive")
            first_level = first_level or level
            row.update(benchmark_return=level / (previous_level or level) - 1,
                       benchmark_cumulative=level / first_level - 1)
            previous_level = level
    summary = dict(net_return=daily[-1]["net_cumulative"],
                   gross_return=daily[-1]["gross_cumulative"],
                   benchmark_return=daily[-1]["benchmark_cumulative"],
                   turnover=sum(row["turnover"] for row in daily),
                   total_cost=sum(row["cost"] for row in daily),
                   total_slippage_cost=sum(row["slippage_cost"] for row in daily),
                   total_execution_cost=sum(row["cost"] + row["slippage_cost"] for row in daily),
                   max_drawdown=min(row["drawdown"] for row in daily),
                   average_exposure=sum(row["exposure"] for row in daily) / len(daily))
    net_returns = [row["net_return"] for row in daily[1:]]
    summary["annualized_volatility"] = None
    summary["annualized_tracking_error"] = None
    summary["annualized_information_ratio"] = None
    if len(net_returns) >= 2:
        summary["annualized_volatility"] = stdev(net_returns) * sqrt(252)
        if benchmark is not None:
            active = [row["net_return"] - row["benchmark_return"] for row in daily[1:]]
            tracking_error = stdev(active)
            summary["annualized_tracking_error"] = tracking_error * sqrt(252)
            if tracking_error:
                summary["annualized_information_ratio"] = mean(active) / tracking_error * sqrt(252)
    return dict(config=asdict(config), summary=summary, daily=daily, trades=trades,
                adjustments=adjustments, orders=orders, holdings=holdings)
