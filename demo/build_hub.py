#!/usr/bin/env python3
"""Build the hub page (主看板 + 目录) served at the site root.

One entry point for everything:
  /                    this hub — 今日读数 + 目录
  /three-layer.html    三层总览（盈利 / 流动性 2a-2d / 仓位 / 受体）
  /water-level.html    美元水位计（宏观四站 + 历史曲线）
  /options/            期权关键价位（个股 OI 墙 / IV / PCR，CI 从 options 仓库镜像）

Reads site/snapshot.json + site/api/brief.json written by build_site.py.
Missing data never breaks the build: cards degrade to 「—」.

Usage: python demo/build_hub.py [输出路径]
"""
from __future__ import annotations

import json
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else SITE / "index.html"


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def num(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def fmt(value, digits=2, suffix="", signed=False, dash="—"):
    v = num(value)
    if v is None:
        return dash
    return f"{v:+.{digits}f}{suffix}" if signed else f"{v:.{digits}f}{suffix}"


def tone(value, good_positive=True):
    v = num(value)
    if v is None:
        return "muted"
    return "green" if (v > 0) == good_positive else "red"


ENTRIES = [
    {
        "no": "01",
        "title": "三层总览",
        "href": "three-layer.html",
        "tag": "先看这个",
        "tag_cls": "green",
        "what": "盈利 / 流动性 / 仓位 三层 + AI 巨头信用",
        "how": "顶部三行是每层一句话结论，往下按层看卡片；页面下半有判读规则和术语表。",
    },
    {
        "no": "02",
        "title": "美元水位计",
        "href": "water-level.html",
        "tag": "宏观流动性",
        "tag_cls": "blue",
        "what": "央行水位 · 隔夜价 · 信用利差 · 恐慌指标",
        "how": "四站各回答一个问题：活水在变多还是变少 / 借一晚现金贵不贵 / 真实利息重不重 / 股市慌不慌。看趋势方向，不看绝对值。",
    },
    {
        "no": "03",
        "title": "期权关键价位",
        "href": "options/",
        "tag": "个股筹码",
        "tag_cls": "amber",
        "what": "输入代码出 4 图：支撑阻力箱体 / PCR / 墙的活性 / IV 期限结构",
        "how": "固定顺序：图2 定方向和位置 → 图1 定筹码 → 图3 定墙守不守得住 → 图4 定突破概率。",
    },
]


def vitals(summary: dict) -> str:
    d30 = num(summary.get("delta_30d_T"))
    d30_b = d30 * 1000 if d30 is not None else None
    items = [
        ("净水位", fmt(summary.get("net_liquidity_T"), 2, " 万亿$"), ""),
        ("30 日变化", fmt(d30_b, 0, "B", signed=True), tone(d30_b)),
        ("SOFR−IORB", fmt(summary.get("sofr_minus_iorb_bp"), 0, "bp", signed=True),
         tone(summary.get("sofr_minus_iorb_bp"), good_positive=False)),
        ("HY OAS", fmt(summary.get("hy_oas"), 2, "%"), ""),
        ("10Y 真息", fmt(summary.get("real10y_pct"), 2, "%"), ""),
        ("VIX", fmt(summary.get("vix"), 2), ""),
        ("MOVE", fmt(summary.get("move"), 2), ""),
    ]
    cells = "".join(
        f'<div class="vital"><span>{escape(label)}</span><b class="{cls}">{escape(value)}</b></div>'
        for label, value, cls in items
    )
    return f'<div class="vitals">{cells}</div>'


def entry_cards() -> str:
    out = []
    for e in ENTRIES:
        out.append(f"""
    <a class="entry" href="{escape(e['href'])}">
      <div class="entry-top">
        <span class="entry-no">{escape(e['no'])}</span>
        <span class="entry-title">{escape(e['title'])}</span>
        <span class="tag {escape(e['tag_cls'])}">{escape(e['tag'])}</span>
      </div>
      <div class="entry-what">{escape(e['what'])}</div>
      <p class="entry-how">{escape(e['how'])}</p>
      <span class="entry-go">打开 →</span>
    </a>""")
    return "\n".join(out)


def stale_html(stale: list) -> str:
    if not stale:
        return ""
    rows = "".join(
        f'<div class="stale-row"><span>{escape(str(s.get("label")))}</span>'
        f'<b>停在 {escape(str(s.get("updated_utc")))}（{escape(str(s.get("days")))} 天）</b></div>'
        for s in stale if isinstance(s, dict)
    )
    return f'<section class="panel warn"><h2>有数据层停更</h2>{rows}</section>'


def main() -> None:
    snap = load(SITE / "snapshot.json")
    brief = load(SITE / "api" / "brief.json")
    summary = snap.get("summary") or {}
    a = (snap.get("layers") or {}).get("a") or {}

    headline = brief.get("headline") or "数据尚未生成"
    rating = brief.get("rating") or "unknown"
    rating_cls = {"green": "green", "yellow": "amber", "red": "red"}.get(str(rating), "amber")
    rating_zh = {"green": "偏松", "yellow": "中性偏紧", "red": "偏紧"}.get(str(rating), str(rating))
    as_of = a.get("as_of") or brief.get("as_of") or "未知"
    generated = snap.get("generated_utc") or "未知"

    html = HTML_TEMPLATE
    html = html.replace("<!--HEADLINE-->", escape(str(headline)))
    html = html.replace("<!--RATING-->", escape(rating_zh))
    html = html.replace("<!--RATING_CLS-->", rating_cls)
    html = html.replace("<!--ASOF-->", escape(str(as_of)))
    html = html.replace("<!--GENERATED-->", escape(str(generated)))
    html = html.replace("<!--VITALS-->", vitals(summary))
    html = html.replace("<!--ENTRIES-->", entry_cards())
    html = html.replace("<!--STALE-->", stale_html(snap.get("stale_layers") or []))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size:,} bytes)")


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>流动性主看板 · 目录</title>
<style>
  :root[data-theme="dark"] {
    --bg:#080c14; --bg-elev:#0f1623; --card:#121b2b; --card-hover:#162236;
    --border:rgba(148,163,184,0.14); --border-strong:rgba(148,163,184,0.26);
    --text:#f1f5f9; --text-sec:#94a3b8; --text-dim:#64748b;
    --green:#10b981; --green-bg:rgba(16,185,129,0.13);
    --amber:#f59e0b; --amber-bg:rgba(245,158,11,0.14);
    --red:#f43f5e; --red-bg:rgba(244,63,94,0.14);
    --blue:#38bdf8; --blue-bg:rgba(56,189,248,0.13);
    --shadow:0 12px 32px -8px rgba(0,0,0,0.45);
  }
  :root[data-theme="light"] {
    --bg:#f4f6fb; --bg-elev:#ffffff; --card:#ffffff; --card-hover:#f8fafc;
    --border:rgba(15,23,42,0.09); --border-strong:rgba(15,23,42,0.18);
    --text:#0f172a; --text-sec:#475569; --text-dim:#64748b;
    --green:#059669; --green-bg:rgba(5,150,105,0.11);
    --amber:#d97706; --amber-bg:rgba(217,119,6,0.12);
    --red:#e11d48; --red-bg:rgba(225,29,72,0.11);
    --blue:#0284c7; --blue-bg:rgba(2,132,199,0.11);
    --shadow:0 8px 24px -6px rgba(15,23,42,0.07);
  }
  * { box-sizing:border-box; margin:0; padding:0; }
  body { font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
         background:var(--bg); color:var(--text); line-height:1.5; -webkit-font-smoothing:antialiased;
         padding-bottom:40px; transition:background .2s ease,color .2s ease; }
  .wrap { max-width:1080px; margin:0 auto; padding:26px 22px 0; }
  .topbar { display:flex; justify-content:space-between; align-items:center; gap:14px; flex-wrap:wrap; margin-bottom:18px; }
  .brand { display:flex; align-items:center; gap:11px; }
  .brand-dot { width:11px; height:11px; border-radius:50%; background:var(--amber); box-shadow:0 0 0 5px var(--amber-bg); }
  .brand h1 { font-size:1.22rem; font-weight:750; letter-spacing:-0.01em; }
  .brand-sub { font-size:0.76rem; color:var(--text-sec); margin-top:2px; }
  .controls { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
  .asof { font-size:0.72rem; color:var(--text-dim); font-variant-numeric:tabular-nums; }
  .btn-ghost { background:var(--bg-elev); color:var(--text-sec); border:1px solid var(--border); border-radius:9px;
               padding:7px 11px; font-size:0.76rem; font-weight:650; cursor:pointer; font-family:inherit; }
  .btn-ghost:hover { color:var(--text); border-color:var(--border-strong); }
  .hero { background:var(--card); border:1px solid var(--border); border-radius:16px; padding:20px 22px;
          box-shadow:var(--shadow); margin-bottom:14px; }
  .hero-top { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; }
  .eyebrow { font-size:0.62rem; font-weight:700; letter-spacing:0.13em; color:var(--text-dim); }
  .headline { font-size:1.3rem; font-weight:750; letter-spacing:-0.01em; margin-top:4px; }
  .pill { display:inline-flex; align-items:center; gap:5px; padding:5px 11px; border-radius:999px;
          font-size:0.68rem; font-weight:700; white-space:nowrap; }
  .pill i { width:5px; height:5px; border-radius:50%; background:currentColor; display:inline-block; }
  .pill.green { background:var(--green-bg); color:var(--green); }
  .pill.amber { background:var(--amber-bg); color:var(--amber); }
  .pill.red { background:var(--red-bg); color:var(--red); }
  .vitals { display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:10px; margin-top:16px;
            padding-top:14px; border-top:1px solid var(--border); }
  .vital span { display:block; font-size:0.62rem; color:var(--text-dim); }
  .vital b { display:block; font-size:0.92rem; font-weight:700; font-variant-numeric:tabular-nums; margin-top:2px; }
  .vital b.green { color:var(--green); } .vital b.red { color:var(--red); } .vital b.muted { color:var(--text-dim); }
  .section-title { font-size:0.68rem; font-weight:700; letter-spacing:0.13em; color:var(--text-dim);
                   margin:22px 0 10px; }
  .entries { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; }
  .entry { display:flex; flex-direction:column; background:var(--card); border:1px solid var(--border);
           border-radius:14px; padding:16px 16px 14px; text-decoration:none; color:inherit; box-shadow:var(--shadow);
           transition:transform .15s ease,border-color .15s ease,background .15s ease; }
  .entry:hover { transform:translateY(-2px); border-color:var(--border-strong); background:var(--card-hover); }
  .entry-top { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
  .entry-no { font-size:0.62rem; font-weight:700; color:var(--text-dim); border:1px solid var(--border-strong);
              border-radius:5px; padding:1px 6px; }
  .entry-title { font-size:0.95rem; font-weight:750; flex:1; }
  .entry-what { font-size:0.72rem; color:var(--text-sec); margin-top:10px; }
  .entry-how { font-size:0.69rem; color:var(--text-dim); line-height:1.6; margin-top:8px; }
  .entry-go { margin-top:auto; padding-top:12px; font-size:0.68rem; font-weight:700; color:var(--blue); }
  .tag { display:inline-block; padding:2px 6px; border-radius:4px; font-size:0.58rem; font-weight:700; white-space:nowrap; }
  .tag.green { background:var(--green-bg); color:var(--green); }
  .tag.amber { background:var(--amber-bg); color:var(--amber); }
  .tag.blue { background:var(--blue-bg); color:var(--blue); }
  .panel { background:var(--card); border:1px solid var(--border); border-radius:14px; padding:14px 16px; margin-top:14px; }
  .panel.warn { border-color:rgba(245,158,11,0.35); }
  .panel h2 { font-size:0.82rem; font-weight:700; margin-bottom:8px; color:var(--amber); }
  .stale-row { display:flex; justify-content:space-between; gap:10px; font-size:0.7rem; color:var(--text-sec); padding:3px 0; }
  .stale-row b { font-weight:600; color:var(--text-dim); }
  .footer { margin-top:20px; padding-top:12px; border-top:1px solid var(--border); font-size:0.65rem;
            color:var(--text-dim); line-height:1.7; }
  .footer a { color:var(--text-sec); }
  @media (max-width:900px) { .entries { grid-template-columns:1fr; } .vitals { grid-template-columns:repeat(4,minmax(0,1fr)); } }
  @media (max-width:560px) { .vitals { grid-template-columns:repeat(2,minmax(0,1fr)); } .headline { font-size:1.15rem; } }
</style>
</head>
<body>
<div class="wrap">

  <header class="topbar">
    <div class="brand">
      <span class="brand-dot"></span>
      <div>
        <h1>流动性主看板</h1>
        <div class="brand-sub">一个入口，三个页面：总览 · 宏观流动性 · 个股期权筹码</div>
      </div>
    </div>
    <div class="controls">
      <span class="asof">数据日 <!--ASOF--> · 生成 <!--GENERATED--></span>
      <button class="btn-ghost" id="theme-toggle" type="button">浅色</button>
    </div>
  </header>

  <section class="hero">
    <div class="hero-top">
      <div>
        <div class="eyebrow">今日一句话</div>
        <div class="headline"><!--HEADLINE--></div>
      </div>
      <span class="pill <!--RATING_CLS-->"><i></i><!--RATING--></span>
    </div>
    <!--VITALS-->
  </section>

  <div class="section-title">目录</div>
  <div class="entries"><!--ENTRIES--></div>

  <!--STALE-->

  <footer class="footer">
    流动性主看板 · 数据来自 net-liquidity-dashboard 每日构建 · 不构成投资建议。<br>
    纯文本版：<a href="report.txt">report.txt</a> ·
    机器可读：<a href="snapshot.json">snapshot.json</a> ·
    <a href="api/brief.json">brief.json</a>
  </footer>

</div>

<script>
  (function () {
    var root = document.documentElement;
    var btn = document.getElementById("theme-toggle");
    var saved = localStorage.getItem("hub-theme");
    if (saved) root.setAttribute("data-theme", saved);
    function sync() { btn.textContent = root.getAttribute("data-theme") === "dark" ? "浅色" : "深色"; }
    sync();
    btn.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      localStorage.setItem("hub-theme", next);
      sync();
    });
  })();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
