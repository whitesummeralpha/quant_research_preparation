import numpy as np

from src.ch01_backtesting.example_01_01 import momentum_entries, strategy_returns


def test_positions_start_earning_on_the_next_bar():
    prices = np.array([100, 103, 102, 106, 105])
    market_returns = np.r_[0.0, prices[1:] / prices[:-1] - 1]
    entries = momentum_entries(prices, lookback=2)

    np.testing.assert_array_equal(entries, [0, 0, 1, 1, 1])
    returns = strategy_returns(entries, market_returns, holding=2)
    np.testing.assert_allclose(returns, [0, 0, 0, 0.5 * (106 / 102 - 1), 105 / 106 - 1])


def test_short_exposure_expires_and_can_offset_long_exposure():
    entries = np.array([0, -1, 0, 1, 0, 0])
    market_returns = np.array([0, 0.1, 0.1, 0.1, 0.1, 0.1])

    returns = strategy_returns(entries, market_returns, holding=3)

    np.testing.assert_allclose(returns, [0, 0, -0.1 / 3, -0.1 / 3, 0, 0.1 / 3])


def test_costs_apply_at_the_close_when_net_exposure_changes():
    entries = np.array([0, 1, 0, 0, 0])
    market_returns = np.zeros(5)

    returns = strategy_returns(entries, market_returns, holding=2, cost_bps=10)

    np.testing.assert_allclose(returns, [0, -0.0005, 0, -0.0005, 0])
