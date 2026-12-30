"""简易回测引擎:按日收盘执行,计算净值与绩效指标。"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from bullcome.metrics import performance_metrics


@dataclass
class Result:
    equity: pd.Series   # 净值曲线(初始 1.0)
    metrics: dict       # 绩效指标
    trades: pd.DataFrame  # 交易记录(买入/卖出日期与价格)


def Backtest_run(strategy, df: pd.DataFrame, fee: float = 0.0005) -> Result:
    """运行回测:strategy 生成信号,次日收盘价成交,计入手续费。"""
    signals = strategy.generate_signals(df)
    # 信号在收盘产生,次日收盘成交 → 信号右移一天避免未来函数
    position = signals.shift(1).fillna(0).astype(float)
    returns = df["close"].pct_change().fillna(0)

    # 换手时收手续费
    turnover = position.diff().abs().fillna(position.abs())
    cost = turnover * fee
    strat_returns = position * returns - cost
    equity = (1 + strat_returns).cumprod()

    trades = _extract_trades(signals.shift(1).fillna(0), df["close"])
    metrics = performance_metrics(strat_returns)
    return Result(equity=equity.rename("equity"), metrics=metrics, trades=trades)


def _extract_trades(position: pd.Series, close: pd.Series) -> pd.DataFrame:
    """从持仓序列提取买卖点。"""
    changes = position.diff()
    buys = changes[changes > 0]
    sells = changes[changes < 0]
    rows = [
        {"date": d, "side": "BUY", "price": close.get(d)} for d in buys.index
    ] + [
        {"date": d, "side": "SELL", "price": close.get(d)} for d in sells.index
    ]
    return pd.DataFrame(rows).sort_values("date").reset_index(drop=True)