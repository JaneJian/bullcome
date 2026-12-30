"""bullcome — 股票回测与策略研究。"""

from bullcome.backtest import Backtest_run, Result
from bullcome.strategy import BaseStrategy, MAStrategy

__all__ = ["Backtest_run", "Result", "BaseStrategy", "MAStrategy"]