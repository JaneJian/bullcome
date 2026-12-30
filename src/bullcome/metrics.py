"""绩效指标:年化收益、最大回撤、夏普比率等。"""

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def performance_metrics(returns: pd.Series) -> dict:
    """输入日收益率序列,输出常用绩效指标。"""
    equity = (1 + returns).cumprod()
    total_return = equity.iloc[-1] - 1

    years = len(returns) / TRADING_DAYS
    annual_return = equity.iloc[-1] ** (1 / years) - 1 if years > 0 else np.nan

    vol = returns.std() * np.sqrt(TRADING_DAYS)
    sharpe = annual_return / vol if vol > 0 else np.nan

    drawdown = equity / equity.cummax() - 1
    max_drawdown = drawdown.min()

    return {
        "total_return": round(float(total_return), 4),
        "annual_return": round(float(annual_return), 4),
        "sharpe": round(float(sharpe), 2),
        "max_drawdown": round(float(max_drawdown), 4),
        "trading_days": len(returns),
    }