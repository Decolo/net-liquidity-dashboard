#!/usr/bin/env python3
"""Build a standalone five-indicator regime dashboard demo.

Reads the latest snapshot from the parent repo, fetches two FRED series
(DTWEXBGS and DGS2) for the dollar sparkline / expectations proxy, and writes
five-indicator-regime.html next to this script.

No third-party dependencies. The generated HTML is fully self-contained.
"""
from __future__ import annotations

import csv
import json
import urllib.request
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = Path(__file__).resolve().parent
OUT = DEMO / "five-indicator-regime.html"


def load_json(name: str) -> dict:
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def load_json_optional(name: str) -> dict:
    """Optional layer: missing/corrupt file must not break the five cards."""
    try:
        return load_json(name)
    except (OSError, json.JSONDecodeError):
        return {}


def fred_series(series_id: str, n: int = 180) -> list[tuple[str, float]]:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    try:
        with urllib.request.urlopen(url, timeout=25) as resp:
            text = resp.read().decode("utf-8")
        rows: list[tuple[str, float]] = []
        for line in text.strip().splitlines()[1:]:
            parts = line.split(",")
            if len(parts) >= 2 and parts[1] not in ("", "."):
                rows.append((parts[0], float(parts[1])))
        return rows[-n:]
    except Exception as exc:  # network is optional for the demo
        print(f"[warn] FRED {series_id} fetch failed: {exc}")
        return []


def spark_geometry(values: list[float], w: int = 220, h: int = 44, pad: int = 3):
    if len(values) < 2:
        return "", "", (w / 2, h / 2)
    lo, hi = min(values), max(values)
    span = hi - lo or 1.0
    pts = []
    for i, value in enumerate(values):
        x = pad + (w - 2 * pad) * i / (len(values) - 1)
        y = pad + (h - 2 * pad) * (1 - (value - lo) / span)
        pts.append((x, y))
    line = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = line + f" L{w - pad:.1f},{h} L{pad:.1f},{h} Z"
    return line, area, pts[-1]


def spark_svg(values: list[float], color: str) -> str:
    line, area, last = spark_geometry(values)
    if not line:
        return ""
    return f"""<svg class="spark" viewBox="0 0 220 44" preserveAspectRatio="none" style="color:{color}" aria-hidden="true">
      <path class="spark-area" d="{area}"/>
      <path class="spark-line" d="{line}"/>
      <circle class="spark-dot" cx="{last[0]:.1f}" cy="{last[1]:.1f}" r="2.2"/>
    </svg>"""


def segbar(above: int, total: int) -> str:
    segments = "".join(
        f'<span class="{"on" if i < above else "off"}"></span>' for i in range(total)
    )
    return f'<div class="segbar" role="img" aria-label="{above}/{total} 板块站上 50 日线">{segments}</div>'


LAYER_META = {
    1: (
        "盈利 · 目的地",
        "10–20 年",
        "企业真实产出：利润、现金流、增长。长期看，这一层赢；盈利持续复合，价格最终会跟上。",
    ),
    2: (
        "流动性 · 潮汐",
        "几个月",
        "钱的多少、贵贱、信贷可得性。中期看，这一层主导；盈利平庸也能涨，盈利优秀也能跌。",
    ),
    3: (
        "仓位 · 风速",
        "几天–几周",
        "多少人押了同一个方向、多少杠杆压在上面。短期看，这一层决定跌得多快、多凶。",
    ),
}


def layer_section(num: int, body: str, two: bool = False) -> str:
    """One layer block: accent header (eyebrow / title / horizon) + card grid."""
    title, horizon, desc = LAYER_META[num]
    grid_cls = "layer-grid two" if two else "layer-grid"
    return f"""
  <section class="layer l{num}">
    <div class="layer-head">
      <div class="layer-title">
        <div class="layer-eyebrow">LAYER {num:02d}</div>
        <h2>{escape(title)}</h2>
        <p>{escape(desc)}</p>
      </div>
      <span class="pill horizon">{escape(horizon)}</span>
    </div>
    <div class="{grid_cls}">
{body}
    </div>
  </section>
"""


def card(
    title: str,
    status_cls: str,
    status: str,
    hero: str,
    unit: str,
    hero_label: str,
    metrics: list[tuple[str, str, str]],
    visual: str,
    read: str,
    source: str,
    tag: str,
    tag_cls: str,
    source_cls: str = "",
) -> str:
    metric_html = "".join(
        f'<div class="metric"><span>{escape(label)}</span><b class="{cls}">{escape(value)}</b></div>'
        for label, value, cls in metrics
    )
    return f"""
    <article class="card">
      <div class="card-top">
        <span class="card-title">{escape(title)}</span>
        <span class="pill {status_cls}"><i></i>{escape(status)}</span>
      </div>
      <div class="hero-value">{escape(hero)}<span>{escape(unit)}</span></div>
      <div class="hero-label">{escape(hero_label)}</div>
      <div class="metrics">{metric_html}</div>
      {visual}
      <p class="read">{escape(read)}</p>
      <div class="card-foot">
        <span class="src {source_cls}">{escape(source)}</span>
        <span class="tag {tag_cls}">{escape(tag)}</span>
      </div>
    </article>
    """


def _earn_fmt(value, suffix: str = "", digits: int = 1, signed: bool = False) -> str:
    if value is None:
        return "—"
    if signed:
        return f"{value:+.{digits}f}{suffix}"
    return f"{value:.{digits}f}{suffix}"


def _earn_tone(value, good_positive: bool = True) -> str:
    if value is None:
        return "muted"
    return "green" if (value > 0) == good_positive else "red"


def _earn_source(label: str, as_of: str | None) -> tuple[str, str]:
    """Per-tile source line; weekly data must never look like daily data."""
    if not as_of:
        return f"{label} · 日期未知", "warn"
    try:
        days = (date.today() - date.fromisoformat(as_of)).days
    except ValueError:
        return f"{label} · {as_of}", ""
    if days > 21:
        return f"{label} · {as_of}（停更 {days} 天）", "bad"
    if days > 10:
        return f"{label} · {as_of}（滞后 {days} 天）", "warn"
    return f"{label} · {as_of}", ""


def earnings_cards(earn: dict, ratio_series: list[float] | None = None) -> str:
    """Destination layer as three cards; a missing payload must never break the page."""
    earn = earn or {}
    ind = earn.get("indicators") or {}
    ratios = [v for v in (ratio_series or []) if v is not None]
    if not ind:
        return "\n".join(
            card(
                label, "amber", "无数据", "—", "", sub,
                [("状态", "尚未接入", "muted")], "",
                "运行 update_earnings.py 后这里会出现周更数据。",
                "尚未接入", "周更", "red", "bad",
            )
            for label, sub in (
                ("盈利方向", "前瞻 EPS"),
                ("修正广度", "分析师修正比"),
                ("盈利质量", "净利率与指引"),
            )
        )

    direction = ind.get("direction") or {}
    breadth = ind.get("breadth") or {}
    quality = ind.get("quality") or {}
    lseg = earn.get("lseg") or {}
    fs = earn.get("factset") or {}
    d = lseg.get("direction") or {}
    b = lseg.get("breadth") or {}
    q = fs.get("quality") or {}

    eps = d.get("forward_eps_4q")
    chg3 = d.get("chg_3m_pct")
    chg6 = d.get("chg_6m_pct")
    pe = d.get("forward_pe")
    latest = b.get("revision_ratio")
    pooled = b.get("ratio_4w")
    up = b.get("revisions_up")
    down = b.get("revisions_down")
    weeks = b.get("weeks_used")
    margin = q.get("net_margin_pct")
    delta = q.get("delta_pp")
    yoy = q.get("yoy_pct")
    avg5 = q.get("avg_5y_pct")
    gpos = q.get("guidance_pos")
    gneg = q.get("guidance_neg")
    quarter = q.get("quarter_label") or "最新季度"

    lseg_asof = lseg.get("as_of")
    fs_asof = fs.get("as_of")
    d_src, d_cls = _earn_source("LSEG", lseg_asof)
    b_src, b_cls = _earn_source("LSEG", lseg_asof)
    q_src, q_cls = _earn_source("FactSet", fs_asof)

    if chg3 is not None and chg3 > 0:
        d_read = (
            f"分析师在把未来四个季度的盈利预期往上修：3 个月 "
            f"{_earn_fmt(chg3, '%', 1, True)}，6 个月 {_earn_fmt(chg6, '%', 1, True)}。"
        )
    else:
        d_read = "前瞻 EPS 没有明显上修，方向偏平或偏下。"

    if latest is not None and pooled is not None:
        b_read = (
            f"本周上修 {up} 家、下修 {down} 家，比值 {latest:.2f}；"
            f"4 周合计 {pooled:.2f}（{weeks or 4} 周）。"
        )
        if latest < pooled - 0.25:
            b_read += "本周明显弱于 4 周合计，广度在收窄。"
    else:
        b_read = "修正广度数据不足。"

    if margin is not None:
        q_read = (
            f"净利率 {margin:.1f}%，环比 {_earn_fmt(delta, 'pp', 1, True)}；"
            f"同比 {_earn_fmt(yoy, '%', 1, True)}，5 年均 {_earn_fmt(avg5, '%', 1, True)}。"
            f"指引 {gpos} 正 / {gneg} 负。"
        )
    else:
        q_read = "净利率数据缺失。"

    d_card = card(
        "盈利方向", direction.get("status", "amber"),
        direction.get("label_zh", "无数据"),
        f"${eps:.2f}" if eps is not None else "—", "前瞻 4Q EPS",
        "未来四个季度的每股盈利预期",
        [
            ("3 个月", _earn_fmt(chg3, "%", 1, True), _earn_tone(chg3)),
            ("6 个月", _earn_fmt(chg6, "%", 1, True), _earn_tone(chg6)),
            ("Forward P/E", _earn_fmt(pe, "", 1), "muted"),
        ],
        "", d_read, d_src, "周更", "blue", d_cls,
    )
    b_card = card(
        "修正广度", breadth.get("status", "amber"),
        breadth.get("label_zh", "无数据"),
        _earn_fmt(latest, "", 2), "本周上/下修正比",
        "分析师上调 vs 下调 EPS 的家数比",
        [
            ("4 周合计", _earn_fmt(pooled, "", 2), "muted"),
            ("本周", f"{up} 上 / {down} 下" if up is not None and down is not None else "—", ""),
            ("样本", f"{weeks} 周" if weeks else "—", "muted"),
        ],
        spark_svg(ratios, "var(--layer1)") if len(ratios) >= 2 else "",
        b_read, b_src, "周更", "blue", b_cls,
    )
    q_card = card(
        "盈利质量", quality.get("status", "amber"),
        quality.get("label_zh", "无数据"),
        _earn_fmt(margin, "%", 1), f"{quarter} 净利率",
        "利润率趋势与公司指引",
        [
            ("环比", _earn_fmt(delta, "pp", 1, True), _earn_tone(delta)),
            ("同比 / 5 年均", f"{_earn_fmt(yoy, '%', 1, True)} / {_earn_fmt(avg5, '%', 1)}", "muted"),
            ("指引", f"{gpos} 正 / {gneg} 负" if gpos is not None and gneg is not None else "—", ""),
        ],
        "", q_read, q_src, "周更", "blue", q_cls,
    )
    return "\n".join((d_card, b_card, q_card))


def verdict_rows(earn: dict, liquidity: dict, positioning: dict) -> str:
    """Three-layer at-a-glance strip: layer name + status pill + one line."""
    ind = (earn or {}).get("indicators") or {}
    overall = ind.get("overall") or {}
    lseg = (earn or {}).get("lseg") or {}
    d = lseg.get("direction") or {}
    b = lseg.get("breadth") or {}
    if overall:
        bits = []
        if d.get("chg_3m_pct") is not None:
            bits.append(f"3M {d['chg_3m_pct']:+.1f}%")
        if b.get("revision_ratio") is not None and b.get("ratio_4w") is not None:
            bits.append(f"修正广度 {b['revision_ratio']:.2f} vs 4 周 {b['ratio_4w']:.2f}")
        earn_verdict = {
            "label": overall.get("label_zh", "无数据"),
            "cls": overall.get("status", "amber"),
            "text": "；".join(bits) or "—",
        }
    else:
        earn_verdict = {"label": "无数据", "cls": "amber", "text": "盈利层尚未接入"}
    rows = (
        (1, "盈利 · 目的地", earn_verdict),
        (2, "流动性 · 潮汐", liquidity),
        (3, "仓位 · 风速", positioning),
    )
    return "\n".join(
        f'<div class="verdict l{num}">'
        f'<span class="verdict-layer"><i></i>LAYER {num:02d} <b>{escape(name)}</b></span>'
        f'<span class="pill {escape(str(v.get("cls") or "amber"))}"><i></i>'
        f'{escape(str(v.get("label") or "无数据"))}</span>'
        f'<span class="verdict-text">{escape(str(v.get("text") or ""))}</span>'
        f"</div>"
        for num, name, v in rows
    )


def build_layers(cards: list[str], earn: dict, ratio_series: list[float] | None = None) -> str:
    """Page body in the video's order: earnings, liquidity, positioning."""
    return "\n".join((
        layer_section(1, earnings_cards(earn, ratio_series)),
        layer_section(2, "\n".join(cards[:3])),
        layer_section(3, "\n".join(cards[3:]), two=True),
    ))


def load_revision_ratios() -> list[float]:
    """Weekly revision ratios for the breadth sparkline; missing file is fine."""
    values: list[float] = []
    try:
        with (ROOT / "data/lseg_earnings_history.csv").open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                raw = row.get("revision_ratio")
                if raw:
                    values.append(float(raw))
    except (OSError, ValueError):
        return []
    return values


def signed_dollar_b(value: float, digits: int = 0) -> str:
    sign = "+" if value >= 0 else "-"
    return f"{sign}${abs(value):.{digits}f}B"


def main() -> None:
    latest = load_json("latest.json")
    bc = load_json("latest_bc.json")
    breadth = load_json("latest_breadth.json")
    finra = load_json("latest_finra_margin.json")
    lev = load_json("latest_lev_etf.json")
    earn = load_json_optional("latest_earnings.json")
    rows = load_json("site/api/series.json")["rows"]

    net_series = [r["net_T"] for r in rows if r.get("net_T") is not None]
    hy_series = [r["hy"] for r in rows if r.get("hy") is not None]

    dxy_rows = fred_series("DTWEXBGS", 180)
    dxy_series = [v for _, v in dxy_rows]
    dgs2_rows = fred_series("DGS2", 30)
    two_year = dgs2_rows[-1][1] if dgs2_rows else None

    finra_series: list[float] = []
    finra_path = ROOT / "data/finra_margin_history.csv"
    if finra_path.exists():
        with finra_path.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                raw = row.get("margin_debt_mn")
                if raw:
                    finra_series.append(float(raw) / 1e6)

    # --- numbers from the latest snapshot ---------------------------------
    net_t = latest["net_liquidity_T"]
    d30_b = latest["delta_30d_T"] * 1000.0
    reserves_t = latest["wresbal_T"]
    effr = latest["effr_pct"]
    spread_bp = (two_year - effr) * 100 if two_year is not None else None

    dxy = bc["series"]["DTWEXBGS"]
    dxy_last = dxy["value"]
    dxy_5d = dxy["chg_5d"]
    dxy_20d = dxy["chg_20d"]
    dxy_20d_pct = dxy_20d / (dxy_last - dxy_20d) * 100 if dxy_last else 0.0
    if not dxy_series:
        dxy_series = [dxy_last - dxy_20d, dxy_last]

    hy = bc["series"]["BAMLH0A0HYM2"]
    real10 = bc["series"]["DFII10"]["value"]
    move = bc["series"]["MOVE"]["value"]

    margin_t = finra["margin_debt_t"]
    margin_mom_b = finra["mom_change_mn"] / 1000.0
    margin_yoy_b = finra["yoy_change_mn"] / 1000.0
    lev_aum_b = lev["total_aum_B"]

    breadth_pct = breadth["sectors"]["pct_above_50d_ma"]
    above = len(breadth["sectors"]["above_50d_names"])
    total = breadth["sectors"]["count"]
    bq = breadth.get("breadth_quality") or {}
    rsp6 = (bq.get("rsp_spy") or {}).get("chg_120d_pct")
    iwm6 = (bq.get("iwm_spy") or {}).get("chg_120d_pct")
    spy_above_200 = breadth["spy"]["above_200d_ma"]
    if rsp6 is None or iwm6 is None:
        breadth_status = "中性"
    elif rsp6 > 0 and iwm6 > 0:
        breadth_status = "偏强"
    elif rsp6 < 0 and iwm6 < 0:
        breadth_status = "偏弱"
    else:
        breadth_status = "分化"
    rsp6_txt = f"{rsp6:+.1f}%" if rsp6 is not None else "—"
    iwm6_txt = f"{iwm6:+.1f}%" if iwm6 is not None else "—"
    spy200_txt = "下方" if spy_above_200 is False else ("上方" if spy_above_200 else "—")

    def pct_tone(v: float | None) -> str:
        if v is None:
            return "muted"
        return "green" if v > 0 else "red"

    spread_txt = f"{spread_bp:+.0f}bp" if spread_bp is not None else "—"
    title_status = "中性偏紧"

    cards = [
        card(
            "央行方向 / 预期",
            "amber",
            "抽水中",
            f"{net_t:.2f}",
            "万亿$",
            "净流动性（WALCL − TGA − RRP）",
            [
                ("30 日变化", signed_dollar_b(d30_b), "amber"),
                ("准备金（红线 $2.80T）", f"${reserves_t:.2f}T", "amber"),
                ("2Y − EFFR（预期代理）", spread_txt, "amber"),
            ],
            spark_svg(net_series, "var(--amber)"),
            f"水位仍高，但方向是抽水；SOFR−IORB 从 {latest['sofr_minus_iorb_bp_5d_ago']:.0f}bp 回落到 "
            f"{latest['sofr_minus_iorb_bp']:.0f}bp，资金价格边际转松。2Y 仍比 EFFR 高 "
            f"{spread_bp:.0f}bp——市场没在定价大幅降息。"
            if spread_bp is not None
            else "水位仍高，但方向是抽水；SOFR−IORB 回落，资金价格边际转松。2Y 数据未获取。",
            f"FRED WALCL/TGA/RRP · {latest['as_of']} · 日更",
            "预期为代理",
            "amber",
        ),
        card(
            "美元",
            "red",
            "走强",
            f"{dxy_last:.2f}",
            "DTWEXBGS",
            "Broad USD 指数",
            [
                ("5 日", f"{dxy_5d:+.2f}", "red"),
                ("20 日", f"{dxy_20d:+.2f}（{dxy_20d_pct:+.1f}%）", "red"),
                ("状态", "挤压全球美元债务人", "muted"),
            ],
            spark_svg(dxy_series, "var(--red)"),
            "美元走强 = 全球美元借款人被挤压。视频里说：除自己的组合外，如果只看一张图，就看美元。",
            f"FRED DTWEXBGS · {dxy['as_of']} · 日更",
            "直接",
            "green",
        ),
        card(
            "信用条件",
            "green",
            "信用稳",
            f"{hy['value']:.2f}",
            "% HY OAS",
            "高收益债违约保费",
            [
                ("10Y 真息（红线 3.0%）", f"{real10:.2f}%", "amber"),
                ("MOVE", f"{move:.2f}", ""),
                ("HY 5 日", f"{hy['chg_5d']:+.2f}", "green"),
            ],
            spark_svg(hy_series, "var(--green)"),
            f"信用没爆，但真息逼近 3.0% 红线——压估值，不压违约。HY OAS {hy['value']:.2f}%，5 日 {hy['chg_5d']:+.2f}。",
            f"ICE BofA / FRED · {hy['as_of']} · 日更",
            "直接",
            "green",
        ),
        card(
            "仓位与 OI",
            "amber",
            "高位回落",
            f"{margin_t:.3f}",
            "万亿$",
            f"FINRA 融资余额（{finra['as_of_month']}）",
            [
                ("环比", signed_dollar_b(margin_mom_b, 1), "amber"),
                ("杠杆 ETF AUM", f"${lev_aum_b:.1f}B", "amber"),
                ("CFTC / OI", "未接入", "muted"),
            ],
            spark_svg(finra_series[-72:], "var(--amber)"),
            f"杠杆还在高位（同比 {signed_dollar_b(margin_yoy_b, 1)}），但环比开始回落。杠杆 ETF AUM ${lev_aum_b:.1f}B，数据滞后 {lev['stale_days']} 天；这是燃料，不是方向；机构期货仓位和 OI 还没接进来。",
            f"FINRA 月更 · {finra['as_of_month']}；Yahoo {lev['data_as_of']}（滞后 {lev['stale_days']} 天）",
            "代理",
            "amber",
        ),
        card(
            "市场广度",
            "amber",
            breadth_status,
            f"{breadth_pct:.1f}",
            "%",
            "11 板块站上 50 日线（大板块 regime）",
            [
                ("等权/大盘（6 个月）", rsp6_txt, pct_tone(rsp6)),
                ("小盘/大盘（6 个月）", iwm6_txt, pct_tone(iwm6)),
                ("SPY vs 200 日线", spy200_txt,
                 "red" if spy_above_200 is False else ("green" if spy_above_200 else "muted")),
            ],
            segbar(above, total),
            f"大板块 {above}/{total} 在 50 日线上，但分化在大小盘：等权/大盘 6 个月 {rsp6_txt}，"
            f"小盘/大盘 {iwm6_txt}。"
            + ("SPY 在 200 日线下，反弹更依赖少数巨头。"
               if spy_above_200 is False else "SPY 在 200 日线上。"),
            f"yfinance 11 板块 + RSP/IWM/SPY · {breadth['as_of']}",
            "大板块 + 大小盘",
            "amber",
        ),
    ]

    liquidity_verdict = {
        "label": title_status,
        "cls": "amber",
        "text": (
            f"净流动性 30 日 {signed_dollar_b(d30_b)}；美元 20 日 {dxy_20d:+.2f}；"
            f"HY OAS {hy['value']:.2f}%"
        ),
    }
    positioning_verdict = {
        "label": "高位回落",
        "cls": "amber",
        "text": (
            f"融资余额环比 {signed_dollar_b(margin_mom_b, 1)}；"
            f"{above}/{total} 板块站上 50 日线（{breadth_status}）"
        ),
    }

    build_utc = latest["updated_utc"]
    as_of = latest["as_of"]

    html = HTML_TEMPLATE
    html = html.replace("<!--BUILD-->", escape(build_utc))
    html = html.replace("<!--ASOF-->", escape(as_of))
    html = html.replace("<!--SUMMARY_STATUS-->", title_status)
    html = html.replace(
        "<!--VERDICTS-->", verdict_rows(earn, liquidity_verdict, positioning_verdict)
    )
    html = html.replace("<!--LAYERS-->", build_layers(cards, earn, load_revision_ratios()))

    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size:,} bytes)")


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>三层模型 Regime 看板 · DEMO</title>
<style>
  :root[data-theme="dark"] {
    --bg: #080c14;
    --bg-elev: #0f1623;
    --card: #121b2b;
    --card-hover: #162236;
    --border: rgba(148, 163, 184, 0.14);
    --border-strong: rgba(148, 163, 184, 0.26);
    --text: #f1f5f9;
    --text-sec: #94a3b8;
    --text-dim: #64748b;
    --green: #10b981;
    --green-bg: rgba(16, 185, 129, 0.13);
    --amber: #f59e0b;
    --amber-bg: rgba(245, 158, 11, 0.14);
    --red: #f43f5e;
    --red-bg: rgba(244, 63, 94, 0.14);
    --blue: #38bdf8;
    --layer1: #60a5fa;
    --layer1-bg: rgba(96, 165, 250, 0.13);
    --layer2: #2dd4bf;
    --layer2-bg: rgba(45, 212, 191, 0.13);
    --layer3: #fb923c;
    --layer3-bg: rgba(251, 146, 60, 0.14);
    --shadow: 0 12px 32px -8px rgba(0, 0, 0, 0.45);
  }
  :root[data-theme="light"] {
    --bg: #f4f6fb;
    --bg-elev: #ffffff;
    --card: #ffffff;
    --card-hover: #f8fafc;
    --border: rgba(15, 23, 42, 0.09);
    --border-strong: rgba(15, 23, 42, 0.18);
    --text: #0f172a;
    --text-sec: #475569;
    --text-dim: #64748b;
    --green: #059669;
    --green-bg: rgba(5, 150, 105, 0.11);
    --amber: #d97706;
    --amber-bg: rgba(217, 119, 6, 0.12);
    --red: #e11d48;
    --red-bg: rgba(225, 29, 72, 0.11);
    --blue: #0284c7;
    --layer1: #2563eb;
    --layer1-bg: rgba(37, 99, 235, 0.09);
    --layer2: #0d9488;
    --layer2-bg: rgba(13, 148, 136, 0.10);
    --layer3: #ea580c;
    --layer3-bg: rgba(234, 88, 12, 0.10);
    --shadow: 0 8px 24px -6px rgba(15, 23, 42, 0.07);
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
    padding-bottom: 40px;
    transition: background 0.2s ease, color 0.2s ease;
  }
  body::before {
    content: "";
    position: fixed;
    inset: 0;
    pointer-events: none;
    background: radial-gradient(700px 320px at 15% -10%, rgba(56, 189, 248, 0.07), transparent 70%);
  }
  .wrap { max-width: 1320px; margin: 0 auto; padding: 22px 22px 0; position: relative; }

  .topbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 14px;
    flex-wrap: wrap;
    margin-bottom: 16px;
  }
  .brand { display: flex; align-items: center; gap: 11px; }
  .brand-dot {
    width: 11px; height: 11px; border-radius: 50%;
    background: var(--amber);
    box-shadow: 0 0 0 5px var(--amber-bg);
  }
  .brand h1 { font-size: 1.18rem; font-weight: 750; letter-spacing: -0.01em; }
  .demo {
    font-size: 0.6rem; font-weight: 700; letter-spacing: 0.08em;
    color: var(--blue); background: rgba(56, 189, 248, 0.12);
    border: 1px solid rgba(56, 189, 248, 0.25);
    border-radius: 5px; padding: 2px 6px; margin-left: 6px; vertical-align: 2px;
  }
  .brand-sub { font-size: 0.76rem; color: var(--text-sec); margin-top: 2px; }
  .controls { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .asof { font-size: 0.72rem; color: var(--text-dim); font-variant-numeric: tabular-nums; }
  .btn-ghost {
    background: var(--bg-elev);
    color: var(--text-sec);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 7px 11px;
    font-size: 0.76rem;
    font-weight: 650;
    cursor: pointer;
    font-family: inherit;
  }
  .btn-ghost:hover { color: var(--text); border-color: var(--border-strong); }

  .summary {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 18px 20px;
    box-shadow: var(--shadow);
    margin-bottom: 14px;
  }
  .summary-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    flex-wrap: wrap;
  }
  .eyebrow {
    font-size: 0.62rem; font-weight: 700;
    letter-spacing: 0.13em; color: var(--text-dim);
  }
  .summary-title {
    font-size: 1.35rem; font-weight: 750;
    letter-spacing: -0.01em; margin-top: 3px;
  }
  .pill {
    display: inline-flex; align-items: center; gap: 4px;
    padding: 4px 9px; border-radius: 999px;
    font-size: 0.64rem; font-weight: 700; white-space: nowrap;
  }
  .pill i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; display: inline-block; }
  .pill.green { background: var(--green-bg); color: var(--green); }
  .pill.amber { background: var(--amber-bg); color: var(--amber); }
  .pill.red { background: var(--red-bg); color: var(--red); }

  .l1 { --accent: var(--layer1); --accent-bg: var(--layer1-bg); }
  .l2 { --accent: var(--layer2); --accent-bg: var(--layer2-bg); }
  .l3 { --accent: var(--layer3); --accent-bg: var(--layer3-bg); }

  .verdicts {
    margin-top: 13px; padding-top: 2px;
    border-top: 1px solid var(--border);
  }
  .verdict {
    display: grid; grid-template-columns: 215px 88px 1fr;
    align-items: center; gap: 12px;
    padding: 9px 0;
    border-bottom: 1px solid var(--border);
  }
  .verdict:last-child { border-bottom: 0; padding-bottom: 0; }
  .verdict-layer {
    display: inline-flex; align-items: center; gap: 7px;
    font-size: 0.69rem; font-weight: 700; color: var(--text-sec);
    white-space: nowrap;
  }
  .verdict-layer i {
    width: 6px; height: 6px; border-radius: 50%;
    background: var(--accent); box-shadow: 0 0 0 3px var(--accent-bg);
  }
  .verdict-layer b { color: var(--text); font-weight: 700; }
  .verdict-text { font-size: 0.72rem; color: var(--text-sec); line-height: 1.5; }

  .layer { margin-top: 20px; }
  .layer-head {
    display: flex; align-items: center; gap: 13px; flex-wrap: wrap;
    margin-bottom: 11px; padding: 2px 0 2px 12px;
    border-left: 3px solid var(--accent);
  }
  .layer-title { flex: 1; min-width: 240px; }
  .layer-eyebrow {
    font-size: 0.59rem; font-weight: 700; letter-spacing: 0.15em;
    color: var(--accent);
  }
  .layer-title h2 {
    font-size: 1.04rem; font-weight: 750; letter-spacing: -0.01em; margin-top: 1px;
  }
  .layer-title p {
    font-size: 0.69rem; color: var(--text-dim); margin-top: 2px; line-height: 1.5;
  }
  .pill.horizon { background: var(--accent-bg); color: var(--accent); }
  .layer-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 11px;
  }
  .layer-grid.two { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 15px 15px 13px;
    box-shadow: var(--shadow);
    display: flex;
    flex-direction: column;
    min-height: 350px;
    transition: transform 0.15s ease, border-color 0.15s ease, background 0.15s ease;
  }
  .card:hover { transform: translateY(-2px); border-color: var(--border-strong); background: var(--card-hover); }
  .card-top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .card-title { font-size: 0.78rem; font-weight: 650; flex: 1; min-width: 90px; }

  .hero-value {
    font-size: 2.15rem; font-weight: 750; letter-spacing: -0.03em;
    line-height: 1.1; margin-top: 13px; font-variant-numeric: tabular-nums;
  }
  .hero-value span {
    font-size: 0.76rem; font-weight: 600; color: var(--text-sec);
    letter-spacing: 0; margin-left: 4px;
  }
  .hero-label { font-size: 0.65rem; color: var(--text-dim); margin-top: 2px; }

  .metrics {
    display: flex; flex-direction: column; gap: 4px;
    margin: 11px 0 0; padding-top: 10px;
    border-top: 1px solid var(--border);
  }
  .metric {
    display: flex; justify-content: space-between; align-items: baseline;
    gap: 8px; font-size: 0.71rem; line-height: 1.5;
  }
  .metric span { color: var(--text-sec); }
  .metric b { font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .metric b.red { color: var(--red); }
  .metric b.green { color: var(--green); }
  .metric b.amber { color: var(--amber); }
  .metric b.muted { color: var(--text-dim); }

  .spark { width: 100%; height: 44px; display: block; margin: 10px 0 0; }
  .spark-line {
    fill: none; stroke: currentColor; stroke-width: 1.8;
    vector-effect: non-scaling-stroke; stroke-linejoin: round; stroke-linecap: round;
  }
  .spark-area { fill: currentColor; opacity: 0.09; stroke: none; }
  .spark-dot { fill: currentColor; }

  .segbar { display: flex; gap: 2px; height: 8px; margin: 20px 0 0; }
  .segbar span { flex: 1; border-radius: 2px; background: var(--border-strong); }
  .segbar span.on { background: var(--green); }

  .read { font-size: 0.7rem; line-height: 1.55; color: var(--text-sec); margin: 9px 0 0; }
  .card-foot {
    display: flex; justify-content: space-between; align-items: flex-end;
    gap: 8px; margin-top: auto; padding-top: 10px;
    font-size: 0.59rem; color: var(--text-dim); line-height: 1.4;
  }
  .card-foot .src { max-width: 78%; }
  .card-foot .src.warn { color: var(--amber); }
  .card-foot .src.bad { color: var(--red); }
  .tag {
    display: inline-block; padding: 2px 5px; border-radius: 4px;
    font-size: 0.57rem; font-weight: 700; white-space: nowrap;
  }
  .tag.green { background: var(--green-bg); color: var(--green); }
  .tag.amber { background: var(--amber-bg); color: var(--amber); }
  .tag.red { background: var(--red-bg); color: var(--red); }
  .tag.blue { background: var(--layer1-bg); color: var(--layer1); }

  .quality {
    margin-top: 14px;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 18px 20px;
    box-shadow: var(--shadow);
  }
  .quality-head {
    display: flex; justify-content: space-between; align-items: center;
    gap: 10px; flex-wrap: wrap; margin-bottom: 12px;
  }
  .quality h2 { font-size: 0.95rem; font-weight: 700; }
  .quality-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
  .q-item {
    background: var(--bg-elev);
    border: 1px solid var(--border);
    border-radius: 11px;
    padding: 12px 13px;
  }
  .q-item b { display: block; font-size: 0.8rem; margin: 7px 0 4px; }
  .q-item p { font-size: 0.7rem; line-height: 1.6; color: var(--text-sec); }

  .footer {
    margin-top: 16px; padding-top: 12px;
    border-top: 1px solid var(--border);
    font-size: 0.65rem; color: var(--text-dim); line-height: 1.7;
  }

  @media (max-width: 840px) {
    .layer-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .card { min-height: 330px; }
  }
  @media (max-width: 820px) {
    .quality-grid { grid-template-columns: 1fr; }
    .summary-title { font-size: 1.2rem; }
  }
  @media (max-width: 720px) {
    .verdict { grid-template-columns: 1fr auto; }
    .verdict-text { grid-column: 1 / -1; }
  }
  @media (max-width: 600px) {
    .wrap { padding: 16px 14px 0; }
    .layer-grid, .layer-grid.two { grid-template-columns: 1fr; }
    .card { min-height: 0; }
    .hero-value { font-size: 2rem; }
  }
</style>
</head>
<body>
<div class="wrap">

  <header class="topbar">
    <div class="brand">
      <span class="brand-dot"></span>
      <div>
        <h1>三层模型 REGIME 看板 <span class="demo">DEMO</span></h1>
        <div class="brand-sub">视频框架 × net-liquidity-dashboard 最新快照</div>
      </div>
    </div>
    <div class="controls">
      <span class="asof">构建 <!--BUILD--> · 行情截至 <!--ASOF--></span>
      <button class="btn-ghost" id="theme-toggle" type="button">浅色</button>
    </div>
  </header>

  <section class="summary">
    <div class="summary-top">
      <div>
        <div class="eyebrow">REGIME SUMMARY · 三层模型</div>
        <div class="summary-title">盈利上修，潮汐收紧，风速高位回落</div>
      </div>
      <span class="pill amber"><i></i><!--SUMMARY_STATUS--></span>
    </div>
    <div class="verdicts"><!--VERDICTS--></div>
  </section>

  <main>
<!--LAYERS-->
  </main>

  <section class="quality">
    <div class="quality-head">
      <h2>数据质量与缺口</h2>
      <span class="tag amber">5/5 + 盈利层</span>
    </div>
    <div class="quality-grid">
      <div class="q-item">
        <span class="tag green">直接</span>
        <b>美元 · 信用</b>
        <p>DTWEXBGS、HY OAS、10Y 真息、MOVE，均为日更，直接来自 FRED / ICE BofA。</p>
      </div>
      <div class="q-item">
        <span class="tag amber">代理</span>
        <b>央行预期 · 仓位 · 广度</b>
        <p>2Y−EFFR 代理预期；FINRA + 杠杆 ETF 代理仓位；11 板块 ETF + 等权/小盘比值确认广度。</p>
      </div>
      <div class="q-item">
        <span class="tag red">未接入</span>
        <b>CFTC/OI · ZQ/OIS · 成分股广度</b>
        <p>下一步：CFTC TFF + ES/NQ OI；ZQ/FedWatch；S&amp;P 500 &gt;200dMA 占比。</p>
      </div>
    </div>
  </section>

  <footer class="footer">
    三层模型 REGIME DEMO · 数据来自 net-liquidity-dashboard 最新快照（<!--BUILD-->）· 不构成投资建议。<br>
    生成脚本：demo/build_demo.py ·
    <a href="https://decolo.github.io/net-liquidity-dashboard/">返回主看板</a>
  </footer>

</div>

<script>
  (function () {
    var root = document.documentElement;
    var btn = document.getElementById("theme-toggle");
    var saved = localStorage.getItem("five-indicator-theme");
    if (saved) root.setAttribute("data-theme", saved);
    function sync() {
      btn.textContent = root.getAttribute("data-theme") === "dark" ? "浅色" : "深色";
    }
    sync();
    btn.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      localStorage.setItem("five-indicator-theme", next);
      sync();
    });
  })();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
