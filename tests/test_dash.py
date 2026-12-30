"""看板模块测试:事件标记与 HTML 渲染(不联网)。"""

from bullcome.dash import render_html, snapshot  # noqa: F401
from bullcome.watch import add_indicators, events


def _synthetic(n=60):
    import numpy as np
    import pandas as pd

    idx = pd.bdate_range("2026-06-01", periods=n)
    # 先涨后跌破 MA20,制造一次"破位"
    close = pd.Series(
        np.concatenate([np.linspace(10, 13, n // 2), np.linspace(13, 11, n - n // 2)]),
        index=idx,
    )
    return pd.DataFrame(
        {"open": close - 0.05, "high": close + 0.2, "low": close - 0.2,
         "close": close, "volume": np.linspace(1000, 2000, n)}
    )


def test_events_detect_break_and_back():
    df = add_indicators(_synthetic())
    ev = events(df)
    kinds = {e["kind"] for e in ev}
    assert "break" in kinds  # 下跌段跌破 MA20
    assert any(e["panel"] == "macd" for e in ev)


def test_render_html_self_contained():
    html = render_html('{"symbol":"159995"}')
    assert 'id="chart"' in html
    assert "let DATA" in html
    assert "apache" in html.lower()  # ECharts 已内联
    assert "__DATA__" not in html and "/*__ECHARTS__*/" not in html