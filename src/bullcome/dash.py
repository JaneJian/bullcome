"""动态看板:全指标堆叠 + 破位/死叉标记 + 自动刷新。

用法:
    uv run python -m bullcome.dash              # 起服务,浏览器开 http://localhost:8080
    uv run python -m bullcome.dash --html out.html   # 导出静态看板文件
"""

import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd

from bullcome.watch import (
    WATCHLIST,
    alert_lines,
    action_lines,
    events,
    etf_state,
    forward_prob,
    sizing_lines,
)

STATIC = Path(__file__).resolve().parents[2] / "static"
ECHARTS_JS = STATIC / "echarts.min.js"
TTL = 900  # 快照缓存秒数,避免行情接口限流
CACHE: dict[str, tuple[float, str]] = {}


def _r(s: pd.Series, nd: int = 4) -> list:
    return [None if pd.isna(x) else round(float(x), nd) for x in s]


def snapshot(symbol: str) -> dict:
    """一次取齐看板所需的全部序列 + 事件 + 摘要。"""
    st, df = etf_state(symbol)
    prob = forward_prob(df, st["mode"])
    p5, p10 = prob["p5"], prob["p10"]
    fmt = lambda p, n: f"{p * 100:.0f}% (N={n})" if p is not None else "—"
    return {
        "symbol": symbol,
        "name": WATCHLIST[symbol],
        "dates": [str(d.date()) for d in df.index],
        "candles": [
            [round(float(r.open), 4), round(float(r.close), 4),
             round(float(r.low), 4), round(float(r.high), 4)]
            for r in df.itertuples()
        ],
        "vol": [int(v) for v in df["volume"]],
        "ma5": _r(df["ma5"]), "ma10": _r(df["ma10"]), "ma20": _r(df["ma20"]),
        "ma30": _r(df["ma30"]), "ma60": _r(df["ma60"]),
        "boll_up": _r(df["boll_up"]), "boll_mid": _r(df["boll_mid"]),
        "boll_low": _r(df["boll_low"]),
        "dif": _r(df["dif"]), "dea": _r(df["dea"]), "macd": _r(df["macd"]),
        "k": _r(df["k"], 2), "d": _r(df["d"], 2), "j": _r(df["j"], 2),
        "rsi6": _r(df["rsi6"], 2), "rsi12": _r(df["rsi12"], 2), "rsi24": _r(df["rsi24"], 2),
        "bias6": _r(df["bias6"], 2), "bias12": _r(df["bias12"], 2), "bias24": _r(df["bias24"], 2),
        "obv": _r(df["obv"], 0),
        "events": events(df),
        "summary": {
            "mode": st["mode"],
            "close": st["close"],
            "chg": round(st["chg"], 2),
            "prob": f"5日上涨 {fmt(p5, prob['n5'])} | 10日上涨 {fmt(p10, prob['n10'])}",
            "alerts": alert_lines(st),
            "sizing": sizing_lines(st, prob),
            "actions": action_lines(st, symbol),
        },
    }


_ECHARTS_CACHE: str | None = None


def render_html(data_json: str) -> str:
    """把 ECharts 与数据内联进 HTML,产物单文件可离线打开。"""
    global _ECHARTS_CACHE
    if _ECHARTS_CACHE is None:
        _ECHARTS_CACHE = ECHARTS_JS.read_text(encoding="utf-8")
    return (
        HTML_TEMPLATE
        .replace("/*__ECHARTS__*/", _ECHARTS_CACHE)
        .replace("__DATA__", data_json)
    )


HTML_TEMPLATE = """<!doctype html>
<html lang="zh">
<head>
<meta charset="utf-8">
<title>bullcome 看板</title>
<style>
 body{margin:0;background:#14161a;color:#ddd;font:13px/1.6 system-ui,"PingFang SC","Microsoft YaHei",sans-serif;
      display:flex;flex-direction:column;height:100vh;overflow:hidden}
 header{flex:0 0 auto;display:flex;gap:10px;align-items:center;padding:8px 12px;background:#1c1f26;flex-wrap:wrap}
 header a{color:#6cf;text-decoration:none}
 header a:hover{text-decoration:underline}
 .badge{padding:2px 10px;border-radius:10px;background:#2d3340;color:#ffd479}
 button{background:#2d3340;color:#ddd;border:0;border-radius:6px;padding:4px 12px;cursor:pointer}
 #sum{flex:0 0 auto;padding:6px 14px;background:#181b21;color:#aab;white-space:pre-wrap;border-top:1px solid #262a33}
 #chart{flex:1 1 auto;min-height:420px;width:100%}
</style>
</head>
<body>
<header>
 <strong>bullcome 看板</strong>
 <a href="?s=159995">芯片 159995</a>
 <a href="?s=159545">红利低波 159545</a>
 <span class="badge" id="mode"></span>
 <button onclick="refresh()">刷新</button>
</header>
<div id="sum"></div>
<div id="chart"></div>
<script>/*__ECHARTS__*/</script>
<script>
let DATA = __DATA__;
const chart = echarts.init(document.getElementById('chart'), null, {renderer:'canvas'});
const UP = '#e05555', DOWN = '#3aa76d';

function summary(d){
  const s = d.summary;
  document.getElementById('mode').textContent =
    d.symbol + ' ' + d.summary.mode + ' 收盘 ' + s.close + ' (' + s.chg + '%)';
  document.getElementById('sum').textContent =
    '概率(历史同态): ' + s.prob + '\\n' +
    s.alerts.map(a => '  ' + a).join('\\n') + '\\n' +
    s.sizing.map(a => '  ' + a).join('\\n') + '\\n' +
    s.actions.map(a => '  ' + a).join('\\n');
}

function option(d){
  const startPct = Math.max(0, (1 - 120 / d.dates.length) * 100);  // 默认只看最近 120 个交易日
  const grids = [
    {left:64, right:16, top:'3%',  height:'32%'},
    {left:64, right:16, top:'38%', height:'9%'},
    {left:64, right:16, top:'49%', height:'9%'},
    {left:64, right:16, top:'60%', height:'9%'},
    {left:64, right:16, top:'71%', height:'8%'},
    {left:64, right:16, top:'80%', height:'8%'},
    {left:64, right:16, top:'89%', height:'7%'},
  ];
  const xAxis = grids.map((g, i) => ({
    type:'category', gridIndex:i, data:d.dates, boundaryGap:false,
    axisLabel:{show:i === 6, color:'#889'}, axisLine:{show:i === 6}, splitLine:{show:false},
  }));
  const yAxis = [
    {gridIndex:0, scale:true},
    {gridIndex:1, axisLabel:{formatter:v => v >= 1e8 ? (v / 1e8) + '亿' : v >= 1e4 ? Math.round(v / 1e4) + '万' : v}},
    {gridIndex:2, scale:true},
    {gridIndex:3, scale:true},
    {gridIndex:4, min:0, max:100},
    {gridIndex:5, scale:true},
    {gridIndex:6, scale:true, axisLabel:{formatter:v => {
      const a = Math.abs(v), s = v < 0 ? '-' : '';
      return a >= 1e8 ? s + (a / 1e8).toFixed(1) + '亿' : Math.round(a / 1e4) + '万';
    }}},
  ];
  const series = [
    {name:'K', type:'candlestick', xAxisIndex:0, yAxisIndex:0, data:d.candles,
     itemStyle:{color:UP, color0:DOWN, borderColor:UP, borderColor0:DOWN}},
    {name:'MA5',  type:'line', xAxisIndex:0, yAxisIndex:0, data:d.ma5,  showSymbol:false, lineStyle:{width:1, color:'#f7d774'}},
    {name:'MA10', type:'line', xAxisIndex:0, yAxisIndex:0, data:d.ma10, showSymbol:false, lineStyle:{width:1, color:'#7ec8ff'}},
    {name:'MA20', type:'line', xAxisIndex:0, yAxisIndex:0, data:d.ma20, showSymbol:false, lineStyle:{width:1.5, color:'#ff7eb6'}},
    {name:'MA30', type:'line', xAxisIndex:0, yAxisIndex:0, data:d.ma30, showSymbol:false, lineStyle:{width:1, color:'#b48cff'}},
    {name:'MA60', type:'line', xAxisIndex:0, yAxisIndex:0, data:d.ma60, showSymbol:false, lineStyle:{width:1, color:'#9aa0a6'}},
    {name:'BOLL上', type:'line', xAxisIndex:0, yAxisIndex:0, data:d.boll_up,  showSymbol:false, lineStyle:{width:0.8, color:'#667', type:'dashed'}},
    {name:'BOLL下', type:'line', xAxisIndex:0, yAxisIndex:0, data:d.boll_low, showSymbol:false, lineStyle:{width:0.8, color:'#667', type:'dashed'}},
    {name:'成交量', type:'bar', xAxisIndex:1, yAxisIndex:1,
     data:d.vol.map((v, i) => ({value:v, itemStyle:{color:d.candles[i][1] >= d.candles[i][0] ? UP : DOWN}}))},
    {name:'DIF', type:'line', xAxisIndex:2, yAxisIndex:2, data:d.dif,  showSymbol:false, lineStyle:{width:1, color:'#f7d774'}},
    {name:'DEA', type:'line', xAxisIndex:2, yAxisIndex:2, data:d.dea,  showSymbol:false, lineStyle:{width:1, color:'#7ec8ff'}},
    {name:'MACD', type:'bar', xAxisIndex:2, yAxisIndex:2,
     data:d.macd.map(v => ({value:v, itemStyle:{color:v >= 0 ? UP : DOWN}}))},
    {name:'K', type:'line', xAxisIndex:3, yAxisIndex:3, data:d.k, showSymbol:false, lineStyle:{width:1, color:'#f7d774'}},
    {name:'D', type:'line', xAxisIndex:3, yAxisIndex:3, data:d.d, showSymbol:false, lineStyle:{width:1, color:'#7ec8ff'}},
    {name:'J', type:'line', xAxisIndex:3, yAxisIndex:3, data:d.j, showSymbol:false, lineStyle:{width:1, color:'#ff7eb6'}},
    {name:'RSI6',  type:'line', xAxisIndex:4, yAxisIndex:4, data:d.rsi6,  showSymbol:false, lineStyle:{width:1, color:'#f7d774'},
     markLine:{silent:true, symbol:'none', lineStyle:{color:'#556', type:'dashed'}, label:{show:false}, data:[{yAxis:20}, {yAxis:80}]}},
    {name:'RSI12', type:'line', xAxisIndex:4, yAxisIndex:4, data:d.rsi12, showSymbol:false, lineStyle:{width:1, color:'#7ec8ff'}},
    {name:'RSI24', type:'line', xAxisIndex:4, yAxisIndex:4, data:d.rsi24, showSymbol:false, lineStyle:{width:1, color:'#b48cff'}},
    {name:'BIAS6',  type:'line', xAxisIndex:5, yAxisIndex:5, data:d.bias6,  showSymbol:false, lineStyle:{width:1, color:'#f7d774'},
     markLine:{silent:true, symbol:'none', lineStyle:{color:'#556'}, label:{show:false}, data:[{yAxis:0}]}},
    {name:'BIAS12', type:'line', xAxisIndex:5, yAxisIndex:5, data:d.bias12, showSymbol:false, lineStyle:{width:1, color:'#7ec8ff'}},
    {name:'BIAS24', type:'line', xAxisIndex:5, yAxisIndex:5, data:d.bias24, showSymbol:false, lineStyle:{width:1, color:'#b48cff'}},
    {name:'OBV', type:'line', xAxisIndex:6, yAxisIndex:6, data:d.obv, showSymbol:false, lineStyle:{width:1, color:'#3aa76d'}},
  ];
  // 事件标记:破位/站回 钉在主图,KDJ/MACD 叉打在各自面板
  const idx = {};
  d.dates.forEach((dt, i) => idx[dt] = i);
  const pin = (panel, yOf, sym, color, label, off) => {
    const pts = d.events.filter(e => e.panel === panel).map(e => {
      const i = idx[e.date];
      return {value:[e.date, yOf(i, e)], symbol:sym, itemStyle:{color}};
    });
    return {type:'scatter', xAxisIndex:panel === 'price' ? 0 : panel === 'kdj' ? 3 : 2,
            yAxisIndex:panel === 'price' ? 0 : panel === 'kdj' ? 3 : 2,
            data:pts, symbolSize:panel === 'price' ? 16 : 9, symbolOffset:off || [0, 0],
            label:{show:panel === 'price', fontSize:9, color:'#fff', position:'inside',
                   formatter:p => p.data.symbol === 'pin' ? '破' : '站'}};
  };
  series.push(pin('price', i => d.candles[i][2] * 0.985, 'pin', '#ff4d4f', '破位'));
  series.push(pin('price', i => d.candles[i][3] * 1.015, 'triangle', '#2ecc71', '站回'));
  series.push(pin('kdj',  i => d.k[i], 'triangle', '#2ecc71', 'KDJ金叉', [0, -9]));
  series.push(pin('kdj',  i => d.d[i], 'triangle', '#ff9f43', 'KDJ死叉', [0, 9]));
  series.push(pin('macd', i => d.dif[i], 'triangle', '#2ecc71', 'MACD金叉', [0, -9]));
  series.push(pin('macd', i => d.dif[i], 'triangle', '#ff9f43', 'MACD死叉', [0, 9]));

  return {
    animation:false,
    tooltip:{trigger:'axis', axisPointer:{type:'cross'}, backgroundColor:'#1c1f26',
             borderColor:'#333', textStyle:{color:'#ddd', fontSize:11}},
    axisPointer:{link:[{xAxisIndex:[0,1,2,3,4,5,6]}]},
    dataZoom:[
      {type:'inside', xAxisIndex:[0,1,2,3,4,5,6], start:startPct},
      {type:'slider', xAxisIndex:[0,1,2,3,4,5,6], bottom:2, height:12, borderColor:'#333', start:startPct},
    ],
    grid:grids, xAxis, yAxis, series,
  };
}

function render(){ chart.setOption(option(DATA), true); summary(DATA); }
async function refresh(){
  try{
    const r = await fetch('/data.json?s=' + DATA.symbol);
    if(r.ok){ DATA = await r.json(); render(); }
  }catch(e){}
}
render();
setInterval(refresh, 60000);
window.addEventListener('resize', () => chart.resize());
</script>
</body>
</html>
"""


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        sym = parse_qs(u.query).get("s", [None])[0]
        if sym not in WATCHLIST:
            sym = next(iter(WATCHLIST))
        ent = CACHE.get(sym)
        if ent is None or time.time() - ent[0] > TTL:
            ent = (time.time(), json.dumps(snapshot(sym), ensure_ascii=False))
            CACHE[sym] = ent
        if u.path == "/data.json":
            body, ctype = ent[1].encode("utf-8"), "application/json; charset=utf-8"
        else:
            body, ctype = render_html(ent[1]).encode("utf-8"), "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser(description="bullcome 动态看板")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--html", metavar="OUT", help="导出静态看板文件后退出")
    ap.add_argument("--symbol", default=None)
    args = ap.parse_args()

    if args.html:
        sym = args.symbol or next(iter(WATCHLIST))
        Path(args.html).write_text(
            render_html(json.dumps(snapshot(sym), ensure_ascii=False)), encoding="utf-8"
        )
        print(f"已导出 {args.html}")
        return

    srv = ThreadingHTTPServer(("0.0.0.0", args.port), _Handler)
    print(f"bullcome 看板: http://localhost:{args.port} (Ctrl-C 停止)")
    srv.serve_forever()


if __name__ == "__main__":
    main()