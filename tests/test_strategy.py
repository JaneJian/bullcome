"""策略与回测引擎的基本测试。"""

import numpy as np
import pandas as pd

from bullcome import MAStrategy
from bullcome.backtest import Backtest_run
from bullcome.metrics import performance_metrics


def _fake_prices(n=300):
    """构造一段先涨后跌的合成行情。"""
    idx = pd.bdate_range("2024-01-01", periods=n)
    trend = np.concatenate([np.linspace(100, 150, n // 2), np.linspace(150, 110, n - n // 2)])
    close = pd.Series(trend, index=idx, name="close")
    return pd.DataFrame({"close": close})


def test_ma_strategy_signals():
    df = _fake_prices()
    signals = MAStrategy(fast=5, slow=20).generate_signals(df)
    assert set(signals.unique()) <= {0, 1}
    assert signals.iloc[:19].sum() == 0  # 慢均线形成前(前 19 根)不持仓


def test_backtest_runs():
    df = _fake_prices()
    result = Backtest_run(MAStrategy(fast=5, slow=20), df)
    assert len(result.equity) == len(df)
    assert result.metrics["trading_days"] == len(df)
    assert -1 < result.metrics["max_drawdown"] <= 0


def test_metrics_shape():
    returns = pd.Series([0.01, -0.005, 0.02] * 50)
    m = performance_metrics(returns)
    assert "sharpe" in m and "max_drawdown" in m