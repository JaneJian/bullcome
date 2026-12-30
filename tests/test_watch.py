"""指标计算的正确性测试(合成数据,不联网)。"""

import numpy as np
import pandas as pd

from bullcome.watch import add_indicators, cross_state, forward_prob, state_column


def _synthetic(n=80):
    idx = pd.bdate_range("2026-06-01", periods=n)
    close = pd.Series(np.linspace(10, 14, n), index=idx)
    return pd.DataFrame(
        {
            "open": close - 0.05,
            "high": close + 0.2,
            "low": close - 0.2,
            "close": close,
            "volume": np.linspace(1000, 2000, n),
        }
    )


def test_indicators_values():
    df = add_indicators(_synthetic())
    # MA20 等于简单滚动均值
    assert np.isclose(df["ma20"].iloc[-1], df["close"].rolling(20).mean().iloc[-1])
    # KDJ 的 K/D 在 0~100
    assert df["k"].between(0, 100).all() and df["d"].between(0, 100).all()
    # 单边上涨 → DIF > DEA 且都在零轴上方
    assert df["dif"].iloc[-1] > 0 and df["dif"].iloc[-1] > df["dea"].iloc[-1]
    # vol_ma5 是前 5 日均量(shift 避免未来函数)
    assert np.isclose(df["vol_ma5"].iloc[-1], df["volume"].iloc[-6:-1].mean())


def test_cross_state():
    a = pd.Series([1.0, 0.0, 1.0, 1.0])  # 第2日下穿、第3日金叉
    b = pd.Series([0.5] * 4)
    golden, dead = cross_state(a, b)
    assert golden and dead
    assert cross_state(b, b) == (False, False)  # 无交叉


def test_cross_state_recent_only():
    a = pd.Series([0.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0])  # 金叉发生在 5 日前
    b = pd.Series([0.5] * 7)
    golden, _ = cross_state(a, b, lookback=3)
    assert not golden  # 只看最近 3 日


def test_state_column_and_forward_prob():
    df = add_indicators(_synthetic())
    df["mode"] = state_column(df)
    assert set(df["mode"].unique()) <= {"buy", "hold", "exit", "wait"}
    # 单边上涨行情:最后一日应处于买入/持有区
    assert df["mode"].iloc[-1] in {"buy", "hold"}
    prob = forward_prob(df, df["mode"].iloc[-1])
    assert prob["n5"] > 0
    assert prob["p5"] == 1.0  # 上涨行情里未来 5 日都为正