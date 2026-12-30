"""行情数据加载:本地 CSV 或 yfinance 在线下载。"""

from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def load_csv(path: str | Path) -> pd.DataFrame:
    """从 CSV 加载行情,期望列: date, open, high, low, close, volume。"""
    df = pd.read_csv(path, parse_dates=["date"])
    df.columns = [str(c).lower() for c in df.columns]
    return df.sort_values("date").set_index("date")


def download(symbol: str, start: str = "2020-01-01", end: str | None = None) -> pd.DataFrame:
    """通过 yfinance 下载日线行情,并缓存到 data/ 目录。"""
    import yfinance as yf

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    cache = DATA_DIR / f"{symbol}.csv"
    df = yf.download(symbol, start=start, end=end, auto_adjust=True, progress=False)
    df = df.droplevel(1, axis=1) if isinstance(df.columns, pd.MultiIndex) else df
    df.columns = [str(c).lower() for c in df.columns]
    df.index.name = "date"
    df.to_csv(cache)
    return df


def cache_or_download(symbol: str, start: str = "2020-01-01") -> pd.DataFrame:
    """优先读本地缓存,没有就下载。"""
    cache = DATA_DIR / f"{symbol}.csv"
    if cache.exists():
        return load_csv(cache)
    return download(symbol, start=start)