"""示例:双均线策略回测 AAPL。"""

from bullcome import Backtest_run, MAStrategy
from bullcome.data import cache_or_download


def main():
    df = cache_or_download("AAPL", start="2022-01-01")
    print(f"行情数据:{len(df)} 条,{df.index[0].date()} → {df.index[-1].date()}")

    result = Backtest_run(MAStrategy(fast=5, slow=20), df)

    print("\n=== 绩效指标 ===")
    for k, v in result.metrics.items():
        print(f"{k:>14}: {v}")

    print("\n=== 交易记录(前 10 笔)===")
    print(result.trades.head(10).to_string(index=False))

    # 画净值曲线
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(result.equity.index, result.equity, label="Strategy")
    ax.plot(df.index, df["close"] / df["close"].iloc[0], label="Buy & Hold", alpha=0.6)
    ax.legend()
    ax.set_title("bullcome backtest")
    fig.savefig("examples/quickstart.png", dpi=120, bbox_inches="tight")
    print("\n净值图已保存: examples/quickstart.png")


if __name__ == "__main__":
    main()