"""策略定义:基类 + 示例双均线策略。"""

from abc import ABC, abstractmethod

import numpy as np
import pandas as pd


class BaseStrategy(ABC):
    """策略基类:输入行情 DataFrame,输出信号列 signal(1=持仓, 0=空仓)。"""

    @abstractmethod
    def generate_signals(self, df: pd.DataFrame) -> pd.Series:
        ...


class MAStrategy(BaseStrategy):
    """双均线交叉策略:快线上穿慢线买入,下穿卖出。"""

    def __init__(self, fast: int = 5, slow: int = 20):
        if fast >= slow:
            raise ValueError("fast 必须小于 slow")
        self.fast = fast
        self.slow = slow

    def generate_signals(self, df: pd.DataFrame) -> pd.Series:
        fast_ma = df["close"].rolling(self.fast).mean()
        slow_ma = df["close"].rolling(self.slow).mean()
        signal = (fast_ma > slow_ma).astype(int)
        signal[slow_ma.isna()] = 0  # 均线未形成前不持仓
        return signal.rename("signal")