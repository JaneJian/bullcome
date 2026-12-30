# bullcome 🐂

股票回测与策略研究项目。

## 快速开始

```bash
# 安装依赖(自动创建 .venv)
uv sync --extra dev

# 运行示例回测
uv run python examples/quickstart.py

# 跑测试
uv run pytest
```

## 项目结构

```
src/bullcome/     核心代码
  data.py         行情数据加载(CSV / yfinance)
  strategy.py     策略基类 + 双均线示例策略
  backtest.py     回测引擎
  metrics.py      绩效指标
strategies/       自己写的策略放这里
notebooks/        研究用 Jupyter notebook
data/             行情缓存(git 不追踪)
tests/            测试
```

## 用法示例

```python
from bullcome import Backtest_run, MAStrategy
from bullcome.data import cache_or_download

df = cache_or_download("AAPL")
strategy = MAStrategy(fast=5, slow=20)
result = Backtest_run(strategy, df)
print(result.metrics)
```

## 每日盯盘

```bash
uv run python -m bullcome.watch
```

对每只 watched ETF(159995 芯片 / 159545 红利低波)输出:

- **趋势 / KDJ / MACD / 量能**:当前状态与近 3 日金叉死叉
- **概率(历史同态)**:过去处于同一状态的日子,未来 5/10 日上涨的比例
  (窗口重叠的经验频率,仅供参考,不是独立事件概率)
- **仓位**:买几倍 / 卖几倍,**1 倍 = 该基金的计划基准仓位**;
  倍数由状态 + 历史同态胜率决定(胜率 ≥65% 买 1 倍,50~65% 买 0.5 倍,<50% 买 0.3 倍)
- **提醒**:🟢 买入 / 🟡 止盈・超卖・放量下跌 / 🔴 卖出・止损 / ⚪ 观望
- **操作**:分批进场、止损线、重新进场条件 + 标的专属纪律

宏观段:南向资金净买额、中国 10Y 国债收益率与红利利差(指数股息率 - 10Y)。

数据源链:东财 → 新浪 → Yahoo(自动回退,各自限流时不致命);
南向资金与中债收益率来自东财(akshare)。