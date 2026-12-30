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