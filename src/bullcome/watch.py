"""每日盯盘:ETF 行情 + 趋势/动能指标 + 宏观资金信号。

用法: uv run python -m bullcome.watch
"""

import datetime as dt

import numpy as np
import pandas as pd

WATCHLIST = {
    "159995": "华夏国证半导体芯片ETF(联接 008887,跟踪国证半导体芯片指数)",
    "159545": "易方达恒生港股通红利低波动ETF(联接 021457,跟踪 HSHYLV)",
}

# 恒生港股通红利低波动指数股息率参考值(恒生指数公司口径,2026-12-28)
HSHYLV_DIVIDEND_YIELD = 6.17  # %


# ---------------------------------------------------------------- 行情


def fetch_etf_daily(symbol: str) -> pd.DataFrame:
    """拉 ETF 日线:东财 → 新浪 → Yahoo,链式回退(各自都会限流)。"""
    import akshare as ak

    try:
        df = ak.fund_etf_hist_em(symbol=symbol, period="daily", adjust="qfq")
        df = df.rename(
            columns={
                "日期": "date",
                "开盘": "open",
                "收盘": "close",
                "最高": "high",
                "最低": "low",
                "成交量": "volume",
            }
        )
    except Exception:
        prefix = "sz" if symbol.startswith(("15", "16")) else "sh"
        df = ak.fund_etf_hist_sina(symbol=f"{prefix}{symbol}")
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date").set_index("date")


# ---------------------------------------------------------------- 指标


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """均线 / KDJ(9,3,3) / MACD(12,26,9) / BOLL / RSI / BIAS / OBV / 5 日均量。"""
    out = df.copy()
    for n in (5, 10, 20, 30, 60):
        out[f"ma{n}"] = out["close"].rolling(n).mean()

    low_n = out["low"].rolling(9, min_periods=1).min()
    high_n = out["high"].rolling(9, min_periods=1).max()
    rng = (high_n - low_n).replace(0, np.nan)
    rsv = (out["close"] - low_n) / rng * 100
    out["k"] = rsv.ewm(alpha=1 / 3, adjust=False).mean()
    out["d"] = out["k"].ewm(alpha=1 / 3, adjust=False).mean()
    out["j"] = 3 * out["k"] - 2 * out["d"]

    ema12 = out["close"].ewm(span=12, adjust=False).mean()
    ema26 = out["close"].ewm(span=26, adjust=False).mean()
    out["dif"] = ema12 - ema26
    out["dea"] = out["dif"].ewm(span=9, adjust=False).mean()
    out["macd"] = 2 * (out["dif"] - out["dea"])

    mid = out["close"].rolling(20).mean()
    std = out["close"].rolling(20).std()
    out["boll_mid"], out["boll_up"], out["boll_low"] = mid, mid + 2 * std, mid - 2 * std

    diff = out["close"].diff()
    for n in (6, 12, 24):
        up = diff.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
        dn = (-diff.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
        out[f"rsi{n}"] = 100 * up / (up + dn).replace(0, np.nan)
        ma_n = out["close"].rolling(n).mean()
        out[f"bias{n}"] = (out["close"] - ma_n) / ma_n * 100

    out["obv"] = (np.sign(out["close"].diff()).fillna(0) * out["volume"]).cumsum()
    out["vol_ma5"] = out["volume"].rolling(5).mean().shift(1)
    return out


def next_day_forecast(df: pd.DataFrame) -> dict | None:
    """预测下一交易日:按历史同态频率给涨跌概率与幅度。

    状态键 = 站上MA20 + K>D + DIF>DEA + 量桶(缩/平/放);
    样本不足 40 时退一档(去掉量桶)再试。
    """
    volb = pd.cut(df["volume"] / df["vol_ma5"], [0, 0.7, 1.5, np.inf], labels=["s", "n", "l"])
    key = (
        df["close"].gt(df["ma20"]).astype(int).astype(str)
        + (df["k"] > df["d"]).astype(int).astype(str)
        + (df["dif"] > df["dea"]).astype(int).astype(str)
        + volb.astype(str)
    )
    fwd = (df["close"].shift(-1) / df["close"] - 1).dropna()
    kk = key.reindex(fwd.index)
    cur = key.iloc[-1]
    for target, keys in ((cur, kk), (cur[:3], kk.str[:3])):
        sub = fwd[keys == target]
        if len(sub) >= 40:
            up, dn = sub[sub > 0], sub[sub <= 0]
            return {
                "p_up": round(float((sub > 0).mean()), 3),
                "p_down": round(float((sub <= 0).mean()), 3),
                "avg_up": round(float(up.mean()), 4) if len(up) else None,
                "avg_down": round(float(dn.mean()), 4) if len(dn) else None,
                "q25": round(float(sub.quantile(0.25)), 4),
                "q75": round(float(sub.quantile(0.75)), 4),
                "n": int(len(sub)),
            }
    return None


def events(df: pd.DataFrame) -> list[dict]:
    """破位/站回 MA20、KDJ/MACD 金叉死叉 → 看板标记点。"""
    ev = []

    def mark(mask, panel, kind, text):
        for d in df.index[mask.fillna(False)]:
            ev.append({"date": str(d.date()), "panel": panel, "kind": kind, "text": text})

    mark((df["close"].shift(1) > df["ma20"].shift(1)) & (df["close"] <= df["ma20"]),
         "price", "break", "破位")
    mark((df["close"].shift(1) <= df["ma20"].shift(1)) & (df["close"] > df["ma20"]),
         "price", "back", "站回")
    mark((df["k"].shift(1) >= df["d"].shift(1)) & (df["k"] < df["d"]), "kdj", "dead", "KDJ死叉")
    mark((df["k"].shift(1) <= df["d"].shift(1)) & (df["k"] > df["d"]), "kdj", "gold", "KDJ金叉")
    mark((df["dif"].shift(1) >= df["dea"].shift(1)) & (df["dif"] < df["dea"]), "macd", "dead", "MACD死叉")
    mark((df["dif"].shift(1) <= df["dea"].shift(1)) & (df["dif"] > df["dea"]), "macd", "gold", "MACD金叉")
    return ev


def cross_state(a: pd.Series, b: pd.Series, lookback: int = 3) -> tuple[bool, bool]:
    """最近 lookback 日内 a 上穿/下穿 b 了吗?返回 (金叉, 死叉)。"""
    sign = np.sign((a - b).tail(lookback + 1).values)
    golden = dead = False
    for i in range(1, len(sign)):
        if sign[i - 1] <= 0 < sign[i]:
            golden = True
        elif sign[i - 1] >= 0 > sign[i]:
            dead = True
    return golden, dead


def state_column(df: pd.DataFrame) -> pd.Series:
    """逐日状态:buy/hold/exit/wait(向量化,供历史同态匹配)。"""
    above20 = df["close"] > df["ma20"]
    ma20_up = df["ma20"] > df["ma20"].shift(1)
    bull = above20 & ma20_up & (df["k"] > df["d"]) & (df["dif"] > df["dea"])
    hold = above20 & (df["k"] > df["d"]) & ~bull
    exit_ = (~above20) & ((df["k"] < df["d"]) | (df["dif"] < df["dea"]))
    return pd.Series(
        np.select([bull, hold, exit_], ["buy", "hold", "exit"], default="wait"),
        index=df.index,
    )


def forward_prob(df: pd.DataFrame, mode: str, horizons=(5, 10)) -> dict:
    """历史同态频率:过去处于该模式的日子,未来 h 日上涨的比例。

    注意:窗口重叠 + 序列自相关,概率是经验频率而非独立事件,仅供参考。
    """
    sub = df[df["mode"] == mode]
    res = {}
    for h in horizons:
        fwd = (sub["close"].shift(-h) / sub["close"] - 1).dropna()
        res[f"p{h}"] = float((fwd > 0).mean()) if len(fwd) else None
        res[f"n{h}"] = int(len(fwd))
    return res


# ---------------------------------------------------------------- 状态与提醒


def etf_state(symbol: str) -> tuple[dict, pd.DataFrame]:
    """拉行情并汇总成状态字典:趋势/动能/量能,供提醒与操作规则使用。"""
    df = add_indicators(fetch_etf_daily(symbol))
    last, prev = df.iloc[-1], df.iloc[-2]
    st = {
        "date": str(last.name.date()),
        "close": float(last.close),
        "chg": float(last.close / prev.close - 1) * 100,
        "ma20": float(last.ma20),
        "ma60": float(last.ma60),
        "above20": bool(last.close > last.ma20),
        "ma20_up": bool(last.ma20 > prev.ma20),
        "above60": bool(last.close > last.ma60),
        "k": float(last.k),
        "d": float(last.d),
        "j": float(last.j),
        "dif": float(last.dif),
        "dea": float(last.dea),
        "vol_ratio": float(last.volume / last.vol_ma5) if last.vol_ma5 else np.nan,
    }
    st["g_kj"], st["d_kj"] = cross_state(df["k"], df["d"])
    st["g_macd"], st["d_macd"] = cross_state(df["dif"], df["dea"])
    df["mode"] = state_column(df)
    st["mode"] = str(df["mode"].iloc[-1])
    return st, df


def alert_lines(st: dict) -> list[str]:
    """买卖提醒:按优先级输出当前触发的信号。"""
    out = []
    if st["mode"] == "buy":
        out.append("🟢 买入提醒:趋势+动能共振(站上MA20、KDJ/MACD多头排列)")
    if st["j"] > 80:
        out.append("🟡 止盈提醒:J>80 超买,可分批止盈(先卖 1/3)")
    if st["mode"] == "exit":
        out.append("🔴 卖出/止损提醒:破 MA20 + 死叉,离场或减半,不接飞刀")
    elif not st["above20"]:
        out.append("🔴 弱势提醒:收盘在 MA20 下方,先减半仓,等站回再说")
    if st["j"] < 20 and st["above20"]:
        out.append("🟡 超卖观察:J<20 但趋势未破,不恐慌卖,等 J 回到 20 上方")
    if st["vol_ratio"] > 1.5 and not st["above20"]:
        out.append("🟡 放量下跌:恐慌或出货,别急买,等缩量企稳")
    if not out:
        out.append("⚪ 无信号:观望")
    return out


ACTIONS = {
    "buy": "操作:分两笔进(现半仓,回踩 MA20 不破补另一半);止损=收盘破 MA20 或成本 -8% 先到先执行",
    "hold": "操作:MA20 上方拿着;收盘破 MA20 减半、破 MA60 清仓;超买别一次卖光,分批止盈",
    "exit": "操作:先离场或减半;重新进场条件=站回 MA20 + MACD 零轴上金叉;进场后 -8% 止损",
    "wait": "操作:别在下跌中途接(芯片那笔的教训);等'站回 MA20 + MACD 零轴上金叉'再分批进",
}

# 标的专属操作纪律
SYMBOL_NOTES = {
    "159995": "芯片是周期股:单只仓位 ≤30%,看 PE 分位(高分位不追),只在趋势确认后加",
    "159545": "红利低波是持有型:留 ≥1/2 底仓吃息,破位分批卖别清光;利差 >4pp 时持有价值高",
}


def action_lines(st: dict, symbol: str) -> list[str]:
    lines = [ACTIONS[st["mode"]]]
    note = SYMBOL_NOTES.get(symbol)
    if note:
        lines.append(f"纪律:{note}")
    return lines


def sizing_lines(st: dict, prob: dict) -> list[str]:
    """买几倍/卖几倍:1 倍 = 该基金的计划基准仓位。"""
    p5 = prob.get("p5") or 0.0
    mode = st["mode"]
    if mode == "buy":
        mult = 1.0 if p5 >= 0.65 else 0.5 if p5 >= 0.5 else 0.3
        out = [f"买 {mult:g} 倍(1倍=计划基准仓),分两笔:现进一半,回踩 MA20 不破补另一半"]
    elif mode == "hold":
        out = ["持 1 倍:收盘破 MA20 卖 0.5 倍,破 MA60 清仓"]
    elif mode == "exit":
        out = ["卖 0.5 倍(破位先减半);反抽不过 MA20 再卖 0.5 倍"]
    else:
        out = ["买 0 倍,空仓等'站回 MA20 + 零轴上金叉'"]
    if st["j"] > 80:
        out.append("超买:先卖 0.3 倍止盈,余下拿住等趋势破")
    if mode == "buy" and p5 < 0.5:
        out.append("同态历史胜率 <50%:仓位再减半或等确认")
    return out


def etf_report(symbol: str) -> str:
    st, df = etf_state(symbol)
    lines = [
        f"[{symbol}] {WATCHLIST[symbol]}",
        f"  收盘 {st['close']:.3f}({st['chg']:+.2f}%)  {st['date']}",
    ]

    if st["above20"] and st["ma20_up"]:
        trend = "价格在 MA20 上方且均线向上:趋势未破"
    elif not st["above20"] and not st["ma20_up"]:
        trend = "价格在 MA20 下方且均线向下:弱势,等企稳"
    else:
        trend = "价格与均线缠绕:方向待选择"
    if st["above60"]:
        trend += ",且在 MA60 上方"
    lines.append(f"  趋势: {trend}")

    zone = "超买区(J>80)" if st["j"] > 80 else "超卖区(J<20)" if st["j"] < 20 else "中性区"
    lines.append(
        f"  KDJ: K={st['k']:.1f} D={st['d']:.1f} J={st['j']:.1f} {zone}"
        f"{',近3日金叉' if st['g_kj'] else ''}{',近3日死叉' if st['d_kj'] else ''}"
    )
    zero = "零轴上方" if st["dif"] > 0 else "零轴下方"
    lines.append(
        f"  MACD: DIF={st['dif']:.4f} DEA={st['dea']:.4f} {zero}"
        f"{',近3日金叉' if st['g_macd'] else ''}{',近3日死叉' if st['d_macd'] else ''}"
    )
    vol_state = "放量" if st["vol_ratio"] > 1.5 else "缩量" if st["vol_ratio"] < 0.7 else "平量"
    lines.append(f"  量能: 今日量/5日均量 = {st['vol_ratio']:.2f}({vol_state})")

    prob = forward_prob(df, st["mode"])

    def _fmt(p, n):
        return f"{p * 100:.0f}% (N={n})" if p is not None else "—(样本不足)"

    lines.append(
        f"  概率(历史同态): 5日上涨 {_fmt(prob['p5'], prob['n5'])}"
        f" | 10日上涨 {_fmt(prob['p10'], prob['n10'])}(窗口重叠,仅参考)"
    )
    lines.append("  仓位:")
    lines += [f"    {s}" for s in sizing_lines(st, prob)]

    lines.append("  提醒:")
    lines += [f"    {a}" for a in alert_lines(st)]
    lines.append("  操作:")
    lines += [f"    {a}" for a in action_lines(st, symbol)]
    return "\n".join(lines)


def macro_report() -> str:
    """南向资金 + 中债 10Y + 红利利差。"""
    import akshare as ak

    lines = ["[宏观资金]"]
    try:
        s = ak.stock_hsgt_fund_flow_summary_em()
        south = s[s["资金方向"] == "南向"]
        total = south["成交净买额"].sum()
        detail = ", ".join(f"{r['板块']} {r['成交净买额']:+.1f}亿" for _, r in south.iterrows())
        note = "南向净流入:红利配置资金仍在进场" if total > 0 else "南向净流出:留意风格切换"
        lines.append(f"  南向净买额: {total:+.1f}亿元({detail}) → {note}")
    except Exception as e:
        lines.append(f"  南向净买额: 获取失败({type(e).__name__})")

    try:
        b = ak.bond_zh_us_yield_em(
            start_date=(dt.date.today() - dt.timedelta(days=10)).strftime("%Y%m%d")
        )
        y10 = float(b["中国国债收益率10年"].iloc[-1])
        spread = HSHYLV_DIVIDEND_YIELD - y10
        note = "利差高位:红利配置价值凸显" if spread > 4 else "利差收窄:红利吸引力下降"
        lines.append(
            f"  中国10Y国债: {y10:.3f}% | 红利利差 ≈ {spread:.2f}pp"
            f"(指数股息率 {HSHYLV_DIVIDEND_YIELD}%,参考值 12-28) → {note}"
        )
    except Exception as e:
        lines.append(f"  中债10Y: 获取失败({type(e).__name__})")
    return "\n".join(lines)


def build_report() -> str:
    parts = [f"=== bullcome 每日盯盘 {dt.date.today()} ==="]
    for symbol in WATCHLIST:
        try:
            parts.append(etf_report(symbol))
        except Exception as e:
            parts.append(f"[{symbol}] 行情获取失败:{type(e).__name__}: {e}")
    parts.append(macro_report())
    return "\n".join(parts)


if __name__ == "__main__":
    print(build_report())