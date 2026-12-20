#!/usr/bin/env python3
"""Build the integrated three-layer liquidity page (三层总览).

Skeleton = Druckenmiller 三层（盈利 / 流动性 / 仓位）; Jin 的视角插进流动性层
（2a 源头监管 → 2b 管道水量 → 2c 隔夜价格 → 2d 市场定价），受体（AI 巨头 CDS）
作为盈利与流动性之间的桥。

设计约束：
- 任何一层/序列缺失都不许让整页构建失败（这是旧 five-indicator 页冻结在
  2026-12-13 的原因：DTWEXBGS 被 FRED 403 跳过后 `bc["series"][...]` 直接 KeyError）。
- 缺失的序列显示「—」并在卡片脚注写明原因，不编数值。
- 数据全部来自本 repo 的 latest*.json 与 site/api/series.json，无外部请求。

Usage: python demo/build_three_layer.py [输出路径]
"""
from __future__ import annotations

import json
import sys
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else DEMO / "three-layer.html"


# ---------------------------------------------------------------- data loading

def load(name: str) -> dict:
    try:
        return json.loads((ROOT / name).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def g(obj, *path, default=None):
    """Safe nested get: g(bc, 'series', 'VIXCLS', 'value')."""
    cur = obj
    for key in path:
        if isinstance(cur, dict) and key in cur:
            cur = cur[key]
        else:
            return default
    return cur


def series_rows() -> list[dict]:
    rows = g(load("site/api/series.json"), "rows", default=[])
    return rows if isinstance(rows, list) else []


def col(rows: list[dict], key: str) -> list[float]:
    return [r[key] for r in rows if isinstance(r.get(key), (int, float))]


# ------------------------------------------------------------------- rendering

def fmt(value, digits: int = 2, suffix: str = "", signed: bool = False, dash: str = "—") -> str:
    if not isinstance(value, (int, float)):
        return dash
    return f"{value:+.{digits}f}{suffix}" if signed else f"{value:.{digits}f}{suffix}"


def num(value):
    """Numeric or None. Guards every comparison against JSON junk."""
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def tone(value, good_positive: bool = True, neutral_at_zero: bool = False) -> str:
    if not isinstance(value, (int, float)):
        return "muted"
    if neutral_at_zero and value == 0:
        return "muted"
    return "green" if (value > 0) == good_positive else "red"


def spark(values: list[float], color: str) -> str:
    values = [v for v in values if isinstance(v, (int, float))]
    if len(values) < 2:
        return ""
    w, h, pad = 220, 44, 3
    lo, hi = min(values), max(values)
    span = hi - lo or 1.0
    pts = [
        (pad + (w - 2 * pad) * i / (len(values) - 1),
         pad + (h - 2 * pad) * (1 - (v - lo) / span))
        for i, v in enumerate(values)
    ]
    line = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = line + f" L{w - pad:.1f},{h} L{pad:.1f},{h} Z"
    lx, ly = pts[-1]
    return (
        f'<svg class="spark" viewBox="0 0 {w} {h}" preserveAspectRatio="none" '
        f'style="color:{color}" aria-hidden="true">'
        f'<path class="spark-area" d="{area}"/>'
        f'<path class="spark-line" d="{line}"/>'
        f'<circle class="spark-dot" cx="{lx:.1f}" cy="{ly:.1f}" r="2.2"/></svg>'
    )


def cds_tone(bp) -> str:
    value = num(bp)
    if value is None:
        return "muted"
    return "red" if value > 150 else ("amber" if value > 60 else "green")


def segbar(above: int, total: int) -> str:
    if total <= 0:
        return ""
    segs = "".join(
        f'<span class="{"on" if i < above else "off"}"></span>' for i in range(total)
    )
    return f'<div class="segbar" role="img" aria-label="{above}/{total} 板块站上 50 日线">{segs}</div>'


def card(title, status_cls, status, hero, unit, hero_label, metrics, visual, read, source, tag, tag_cls, source_cls=""):
    metric_html = "".join(
        f'<div class="metric"><span>{escape(str(label))}</span>'
        f'<b class="{escape(str(cls))}">{escape(str(value))}</b></div>'
        for label, value, cls in metrics
    )
    return f"""
    <article class="card">
      <div class="card-top">
        <span class="card-title">{escape(title)}</span>
        <span class="pill {escape(status_cls)}"><i></i>{escape(status)}</span>
      </div>
      <div class="hero-value">{escape(str(hero))}<span>{escape(str(unit))}</span></div>
      <div class="hero-label">{escape(hero_label)}</div>
      <div class="metrics">{metric_html}</div>
      {visual}
      <p class="read">{escape(read)}</p>
      <div class="card-foot">
        <span class="src {escape(source_cls)}">{escape(source)}</span>
        <span class="tag {escape(tag_cls)}">{escape(tag)}</span>
      </div>
    </article>"""


def sub_head(code: str, title: str, desc: str) -> str:
    return (
        f'<div class="sub"><span class="sub-code">{escape(code)}</span>'
        f'<b>{escape(title)}</b><span class="sub-desc">{escape(desc)}</span></div>'
    )


def layer_section(num: int, title: str, horizon: str, desc: str, body: str, grid: str = "layer-grid") -> str:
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
{body}
  </section>"""


def age_note(label: str, as_of: str | None) -> tuple[str, str]:
    if not as_of:
        return f"{label} · 日期未知", "warn"
    try:
        days = (date.today() - date.fromisoformat(str(as_of)[:10])).days
    except ValueError:
        return f"{label} · {as_of}", ""
    if days > 21:
        return f"{label} · {as_of}（停更 {days} 天）", "bad"
    if days > 10:
        return f"{label} · {as_of}（滞后 {days} 天）", "warn"
    return f"{label} · {as_of}", ""


# ------------------------------------------------------------------- sections

def earnings_cards(earn: dict, ratio_series: list[float]) -> str:
    lseg = g(earn, "lseg", default={}) or {}
    fs = g(earn, "factset", default={}) or {}
    d = g(lseg, "direction", default={}) or {}
    b = g(lseg, "breadth", default={}) or {}
    q = g(fs, "quality", default={}) or {}
    ind = g(earn, "indicators", default={}) or {}

    if not d and not b and not q:
        return "\n".join(
            card(label, "amber", "无数据", "—", "", sub,
                 [("状态", "尚未接入", "muted")], "",
                 "运行 update_earnings.py 后这里会出现周更数据。",
                 "尚未接入", "周更", "red", "bad")
            for label, sub in (("盈利方向", "前瞻 EPS"), ("修正广度", "分析师修正比"), ("盈利质量", "净利率与指引"))
        )

    eps, chg3, chg6, pe = d.get("forward_eps_4q"), d.get("chg_3m_pct"), d.get("chg_6m_pct"), d.get("forward_pe")
    latest, pooled = b.get("revision_ratio"), b.get("ratio_4w")
    up, down, weeks = b.get("revisions_up"), b.get("revisions_down"), b.get("weeks_used")
    margin, delta, yoy, avg5 = q.get("net_margin_pct"), q.get("delta_pp"), q.get("yoy_pct"), q.get("avg_5y_pct")
    gpos, gneg = q.get("guidance_pos"), q.get("guidance_neg")
    quarter = q.get("quarter_label") or "最新季度"

    d_src, d_cls = age_note("LSEG", lseg.get("as_of"))
    q_src, q_cls = age_note("FactSet", fs.get("as_of"))

    d_read = (
        f"分析师在把未来四个季度的盈利预期往上修：3 个月 {fmt(chg3, 1, '%', True)}，6 个月 {fmt(chg6, 1, '%', True)}。"
        if isinstance(chg3, (int, float)) and chg3 > 0
        else "前瞻 EPS 没有明显上修，方向偏平或偏下。"
    )
    if isinstance(latest, (int, float)) and isinstance(pooled, (int, float)):
        b_read = f"本周上修 {up} 家、下修 {down} 家，比值 {latest:.2f}；4 周合计 {pooled:.2f}（{weeks or 4} 周）。"
        if latest < pooled - 0.25:
            b_read += "本周明显弱于 4 周合计，广度在收窄。"
    else:
        b_read = "修正广度数据不足。"
    q_read = (
        f"净利率 {fmt(margin, 1, '%')}，环比 {fmt(delta, 1, 'pp', True)}；同比 {fmt(yoy, 1, '%', True)}，"
        f"5 年均 {fmt(avg5, 1, '%', True)}。指引 {gpos} 正 / {gneg} 负。"
        if isinstance(margin, (int, float)) else "净利率数据缺失。"
    )

    return "\n".join((
        card("盈利方向", g(ind, "direction", "status", default="amber"), g(ind, "direction", "label_zh", default="—"),
             f"${eps:.2f}" if isinstance(eps, (int, float)) else "—", "前瞻 4Q EPS", "未来四个季度的每股盈利预期",
             [("3 个月", fmt(chg3, 1, "%", True), tone(chg3)),
              ("6 个月", fmt(chg6, 1, "%", True), tone(chg6)),
              ("Forward P/E", fmt(pe, 1), "muted")],
             "", d_read, d_src, "周更", "blue", d_cls),
        card("修正广度", g(ind, "breadth", "status", default="amber"), g(ind, "breadth", "label_zh", default="—"),
             fmt(latest, 2), "本周上/下修正比", "分析师上调 vs 下调 EPS 的家数比",
             [("4 周合计", fmt(pooled, 2), "muted"),
              ("本周", f"{up} 上 / {down} 下" if up is not None and down is not None else "—", ""),
              ("样本", f"{weeks} 周" if weeks else "—", "muted")],
             spark(ratio_series, "var(--layer1)"), b_read, d_src, "周更", "blue", d_cls),
        card("盈利质量", g(ind, "quality", "status", default="amber"), g(ind, "quality", "label_zh", default="—"),
             fmt(margin, 1), f"{quarter} 净利率", "利润率趋势与公司指引",
             [("环比", fmt(delta, 1, "pp", True), tone(delta)),
              ("同比 / 5 年均", f"{fmt(yoy, 1, '%', True)} / {fmt(avg5, 1, '%')}", "muted"),
              ("指引", f"{gpos} 正 / {gneg} 负" if gpos is not None and gneg is not None else "—", "")],
             "", q_read, q_src, "周更", "blue", q_cls),
    ))


def regulation_card() -> str:
    rows = (
        ("2026 Q1", "eSLR 改革落地，释放近 $5tn 杠杆空间", "已发生"),
        ("2027-01-01", "G-SIB surcharge 封顶在 2026 年水平", "未到"),
        ("2028-01-01", "G-SIB 重算 + Basel III Endgame，合计 CET1 −3.5%", "未到"),
        ("2028-07-01", "六个月 deferral 结束，修订后市场风险框架适用", "未到"),
    )
    body = "".join(
        f'<div class="metric"><span>{escape(when)} · {escape(what)}</span>'
        f'<b class="{"green" if state == "已发生" else "muted"}">{escape(state)}</b></div>'
        for when, what, state in rows
    )
    return f"""
    <article class="card wide">
      <div class="card-top">
        <span class="card-title">监管时间表</span>
        <span class="pill amber"><i></i>2027 缺钱 · 2028 才放</span>
      </div>
      <div class="hero-label">eSLR / G-SIB / Basel III —— 决定银行能放多少水</div>
      <div class="metrics">{body}</div>
      <p class="read">讲者的判断：2027 年看不到像 2026 年那样的大规模流动性注入，2028 年 1 月才有 G-SIB 与 Basel III 的资本金释放。这张表是静态日历，不是实时数据。</p>
      <div class="card-foot">
        <span class="src">Shanghao Jin《市场概述 2026-12-15》投影片 · 静态</span>
        <span class="tag amber">非实时</span>
      </div>
    </article>"""


def liquidity_section(latest: dict, bc: dict, h8: dict, rows: list[dict]) -> str:
    net_t = latest.get("net_liquidity_T")
    d30_b = latest.get("delta_30d_T")
    d30_b = d30_b * 1000 if isinstance(d30_b, (int, float)) else None
    wresbal = latest.get("wresbal_T")
    tga = latest.get("tga_T")
    rrp = latest.get("rrp_T")
    walcl_chg = latest.get("walcl_chg_30d_B")
    tga_chg = latest.get("tga_chg_30d_B")
    as_of = latest.get("as_of")

    net_status = "抽水" if isinstance(d30_b, (int, float)) and d30_b < 0 else ("放水" if isinstance(d30_b, (int, float)) else "—")
    net_cls = "amber" if net_status == "抽水" else ("green" if net_status == "放水" else "amber")
    net_read = (
        f"净水位 {fmt(net_t, 2)} 万亿$，30 日 {fmt(d30_b, 0, 'B', True)}。"
        f"其中总资产 30 日 {fmt(walcl_chg, 0, 'B', True)}、TGA 30 日 {fmt(tga_chg, 0, 'B', True)}。"
        "水位高不等于钱好用——看 2c 的隔夜价和 2d 的市场定价。"
    )
    water = card(
        "净水位", net_cls, net_status, fmt(net_t, 2), "万亿$", "WALCL − TGA − RRP",
        [("30 日变化", fmt(d30_b, 0, "B", True), tone(d30_b, good_positive=True)),
         ("准备金（红线 $2.80T）", fmt(wresbal, 2, "T"), "amber"),
         ("TGA", fmt(tga, 2, "T"), "muted"),
         ("RRP", fmt(rrp, 2, "T"), "muted")],
        spark(col(rows, "net_T"), "var(--layer2)"), net_read,
        f"FRED WALCL/TGA/RRP · {as_of} · 日更", "直接", "green",
    )

    loans = g(h8, "series", "TLAACBW027SBOG", default={}) or {}
    loans_v = loans.get("value_T")
    loans_read = (
        f"银行总贷款 {fmt(loans_v, 2)} 万亿$，4 周 {fmt(loans.get('chg_4w_B'), 0, 'B', True)}、"
        f"13 周 {fmt(loans.get('chg_13w_B'), 0, 'B', True)}。贷款增长 = 银行把流动性传到实体（最后一公里）。"
        if isinstance(loans_v, (int, float)) else "H.8 银行信贷数据缺失。"
    )
    chg4 = num(loans.get("chg_4w_B"))
    bank = card(
        "银行信贷", "green" if chg4 is not None and chg4 > 0 else "amber",
        "扩张" if chg4 is not None and chg4 > 0 else "—",
        fmt(loans_v, 2), "万亿$", "商业银行总贷款与租赁（H.8）",
        [("4 周", fmt(loans.get("chg_4w_B"), 0, "B", True), tone(loans.get("chg_4w_B"))),
         ("13 周", fmt(loans.get("chg_13w_B"), 0, "B", True), tone(loans.get("chg_13w_B"))),
         ("C&I 贷款", fmt(g(h8, "series", "BUSLOANS", "value_B"), 0, "B"), "muted")],
        "", loans_read, f"FRED H.8 · {loans.get('as_of')} · 周更", "直接", "green",
    )

    si = latest.get("sofr_minus_iorb_bp")
    si_5d = latest.get("sofr_minus_iorb_bp_5d_avg")
    srf = latest.get("srf_latest_B")
    funding_status = "平稳" if isinstance(si, (int, float)) and abs(si) <= 5 else ("紧张" if isinstance(si, (int, float)) else "—")
    funding_cls = "green" if funding_status == "平稳" else ("red" if funding_status == "紧张" else "amber")
    funding_read = (
        f"SOFR−IORB {fmt(si, 0, 'bp', True)}（5 日均 {fmt(si_5d, 0, 'bp', True)}），SRF 用量 {fmt(srf, 1, 'B')}。"
        "隔夜价平稳说明银行之间借钱不费力；持续 ≥15bp 才是压力。"
    )
    funding = card(
        "隔夜价格", funding_cls, funding_status, fmt(si, 0), "bp", "SOFR − IORB（正 = SOFR 更贵）",
        [("5 日均", fmt(si_5d, 0, "bp", True), tone(si_5d, good_positive=False)),
         ("SOFR / EFFR / TGCR", f"{fmt(latest.get('sofr_pct'), 2)} / {fmt(latest.get('effr_pct'), 2)} / {fmt(latest.get('tgcr_pct'), 2)}", "muted"),
         ("SRF 用量", fmt(srf, 1, "B"), "green" if srf == 0 else "red")],
        spark(col(rows, "sofr_iorb"), "var(--layer2)"), funding_read,
        f"NY Fed · {latest.get('funding_as_of')} · 日更", "直接", "green",
    )

    def bc_card(code: str):
        return g(bc, "series", code, default={}) or {}

    hy, ig, tp, real10 = bc_card("BAMLH0A0HYM2"), bc_card("BAMLC0A0CM"), bc_card("THREEFYTP10"), bc_card("DFII10")
    vix, move, t10y2y = bc_card("VIXCLS"), bc_card("MOVE"), bc_card("T10Y2Y")

    def missing_note(item: dict, label: str) -> str:
        return f"{label} 无备用源（FRED 403 时跳过）" if not item else ""

    hy_v = hy.get("value")
    credit_read = (
        f"HY OAS {fmt(hy_v, 2, '%')}（5 日 {fmt(hy.get('chg_5d'), 2, '', True)}）；"
        f"IG OAS {fmt(ig.get('value'), 2, '%')}；期限溢价 {fmt(tp.get('value'), 2, '%')}。"
        "IG 涨 + 期限溢价平 = 信用单独收紧（短期事件）；两者同涨 = 真收紧，最危险。"
    )
    credit = card(
        "信用与期限溢价", "green" if isinstance(hy_v, (int, float)) and hy_v < 4.5 else "amber",
        "信用稳" if isinstance(hy_v, (int, float)) and hy_v < 4.5 else "偏紧",
        fmt(hy_v, 2), "% HY OAS", "高收益债违约保费",
        [("IG OAS", fmt(ig.get("value"), 2, "%"), "muted"),
         ("期限溢价", fmt(tp.get("value"), 2, "%"), "muted"),
         ("HY 5 日", fmt(hy.get("chg_5d"), 2, "", True), tone(hy.get("chg_5d"), good_positive=False))],
        spark(col(rows, "hy"), "var(--green)"),
        credit_read + (" " + missing_note(ig, "IG OAS、期限溢价") if not ig or not tp else ""),
        f"ICE BofA / FRED · {hy.get('as_of')} · 日更", "直接", "green",
    )

    vix_v, move_v, real_v = vix.get("value"), move.get("value"), real10.get("value")
    vol_status = "恐慌" if isinstance(vix_v, (int, float)) and vix_v >= 25 else ("警戒" if isinstance(vix_v, (int, float)) and vix_v >= 20 else "平静")
    vol_cls = "red" if vol_status == "恐慌" else ("amber" if vol_status == "警戒" else "green")
    vol_read = (
        f"VIX {fmt(vix_v, 2)}（{vol_status}），MOVE {fmt(move_v, 2)}，10 年真息 {fmt(real_v, 2, '%')}。"
        "Jin 的价格层镜头：只看波动和利差，不看水位——利率波动（MOVE）是起点，不是附属。"
    )
    vol = card(
        "波动与真息", vol_cls, vol_status, fmt(vix_v, 2), "VIX", "股市恐慌 + 利率波动",
        [("MOVE（利率波动）", fmt(move_v, 2), "muted"),
         ("10Y 真息（红线 3.0%）", fmt(real_v, 2, "%"), "amber"),
         ("2s10s", fmt(t10y2y.get("value"), 2, "%"), "muted")],
        spark(col(rows, "vix"), "var(--red)"), vol_read,
        f"CBOE / FRED · {vix.get('as_of') or move.get('as_of')} · 日更", "直接", "green",
    )

    return "\n".join((
        sub_head("2a", "源头监管", "规则决定银行能放多少水"),
        f'<div class="layer-grid one">{regulation_card()}</div>',
        sub_head("2b", "管道水量", "央行账上还剩多少钱"),
        f'<div class="layer-grid two">{water}{bank}</div>',
        sub_head("2c", "隔夜价格", "银行之间借一晚现金贵不贵"),
        f'<div class="layer-grid one">{funding}</div>',
        sub_head("2d", "市场定价", "钱贵不贵、市场怕不怕（Jin 价格层镜头）"),
        f'<div class="layer-grid two">{credit}{vol}</div>',
    ))


def positioning_section(finra: dict, lev: dict, breadth: dict) -> str:
    margin_t = finra.get("margin_debt_t")
    mom_b = finra.get("mom_change_mn")
    mom_b = mom_b / 1000 if isinstance(mom_b, (int, float)) else None
    yoy_b = finra.get("yoy_change_mn")
    yoy_b = yoy_b / 1000 if isinstance(yoy_b, (int, float)) else None
    lev_aum = lev.get("total_aum_B")
    lev_stale = lev.get("stale_days")

    margin_status = "高位回落" if isinstance(mom_b, (int, float)) and mom_b < 0 else ("加杠杆" if isinstance(mom_b, (int, float)) else "—")
    margin = card(
        "融资余额", "amber", margin_status, fmt(margin_t, 3), "万亿$",
        f"FINRA 融资余额（{finra.get('as_of_month')}）",
        [("环比", fmt(mom_b, 1, "B", True), tone(mom_b)),
         ("同比", fmt(yoy_b, 1, "B", True), tone(yoy_b)),
         ("杠杆 ETF AUM", fmt(lev_aum, 1, "B"), "amber")],
        "",
        f"杠杆还在高位（同比 {fmt(yoy_b, 1, 'B', True)}），环比 {fmt(mom_b, 1, 'B', True)}。"
        f"杠杆 ETF AUM {fmt(lev_aum, 1, 'B')}，数据滞后 {lev_stale} 天——这是燃料，不是方向。",
        f"FINRA 月更 · {finra.get('as_of_month')}；Yahoo {lev.get('data_as_of')}（滞后 {lev_stale} 天）",
        "代理", "amber",
    )

    sectors = g(breadth, "sectors", default={}) or {}
    pct = sectors.get("pct_above_50d_ma")
    above = len(sectors.get("above_50d_names") or [])
    total = sectors.get("count") or 0
    bq = breadth.get("breadth_quality") or {}
    rsp6 = num(g(bq, "rsp_spy", "chg_120d_pct"))
    iwm6 = num(g(bq, "iwm_spy", "chg_120d_pct"))
    spy200 = g(breadth, "spy", "above_200d_ma")
    if rsp6 is None or iwm6 is None:
        b_status = "中性"
    elif rsp6 > 0 and iwm6 > 0:
        b_status = "偏强"
    elif rsp6 < 0 and iwm6 < 0:
        b_status = "偏弱"
    else:
        b_status = "分化"
    breadth_card = card(
        "市场广度", "amber", b_status, fmt(pct, 1), "%", "11 板块站上 50 日线",
        [("等权/大盘（6 个月）", fmt(rsp6, 1, "%", True), tone(rsp6)),
         ("小盘/大盘（6 个月）", fmt(iwm6, 1, "%", True), tone(iwm6)),
         ("SPY vs 200 日线", "下方" if spy200 is False else ("上方" if spy200 else "—"),
          "red" if spy200 is False else ("green" if spy200 else "muted"))],
        segbar(above, total),
        f"大板块 {above}/{total} 在 50 日线上，分化在大小盘：等权/大盘 {fmt(rsp6, 1, '%', True)}，"
        f"小盘/大盘 {fmt(iwm6, 1, '%', True)}。"
        + ("SPY 在 200 日线下，反弹更依赖少数巨头。" if spy200 is False else "SPY 在 200 日线上。"),
        f"yfinance 11 板块 + RSP/IWM/SPY · {breadth.get('as_of')}", "大板块 + 大小盘", "amber",
    )

    cot = card(
        "期货仓位（COT）", "amber", "未接入", "—", "", "CFTC TFF 杠杆基金 / 资产管理人净头寸",
        [("状态", "未接入", "muted"), ("替代", "见 jin-liquidity-watch 周检", "muted")],
        "", "讲者逻辑：CTA 接近 max short = 燃料，不是恶化。CFTC 数据周二报告、周五发布，目前只在周检脚本里取。",
        "未接入", "缺", "red", "bad",
    )
    return f'<div class="layer-grid">{margin}{breadth_card}{cot}</div>'


def receptor_section(cds: dict) -> str:
    results = cds.get("results") or []
    agg = cds.get("aggregates") or {}
    if not results:
        return (
            '<div class="layer-grid one">'
            + card("AI 巨头信用", "amber", "无数据", "—", "", "Merton 模型估算的违约保费",
                   [("状态", "未接入", "muted")], "",
                   "运行 update_cds.py 后这里会出现 7 家 hyperscaler 的模型估算值。",
                   "未接入", "模型估算", "red", "bad")
            + "</div>"
        )
    rows = "".join(
        f'<div class="metric"><span>{escape(str(r.get("ticker")))}</span>'
        f'<b class="{cds_tone(r.get("cds_bp"))}">{fmt(r.get("cds_bp"), 1, "bp")}</b></div>'
        for r in results if isinstance(r, dict)
    )
    return f"""
    <article class="card wide">
      <div class="card-top">
        <span class="card-title">AI 巨头信用成本</span>
        <span class="pill amber"><i></i>模型估算 · 非市场报价</span>
      </div>
      <div class="hero-label">谁拿到钱去扩产 —— 7 家 hyperscaler 的违约保费（Merton DD→CDS 映射）</div>
      <div class="metrics">{rows}</div>
      <p class="read">八家均值 {fmt(agg.get('big_tech_cds_bp'), 1, 'bp')}，剔除 ORCL 后 {fmt(agg.get('big_tech_ex_orcl_cds_bp'), 1, 'bp')}。只看排序和方向，绝对值是自校准的模型输出，不是市场报价。</p>
      <div class="card-foot">
        <span class="src">Merton 模型 + FRED DTB3 · {cds.get('updated_utc')}</span>
        <span class="tag amber">模型估算</span>
      </div>
    </article>"""


RULES = [
    ("2d 恶化 + 2b 没恶化", "情绪或事件冲击，价格自己会修复", "amber"),
    ("2d 恶化 + 2b / 2c 恶化", "真收紧，最危险", "red"),
    ("2d 好转 + L3 空头极满", "轧空燃料，反弹会很快", "green"),
    ("L1 走弱 + L2 宽松", "估值撑着，但盈利不接棒", "amber"),
]

HORIZON = [
    ("几天–几周", "LAYER 03 + 2d", "决定跌多快、反弹多猛"),
    ("几个月", "LAYER 02（2a / 2b / 2c）", "决定钱是真多还是假松"),
    ("10–20 年", "LAYER 01", "决定最终谁赢"),
]

GLOSSARY = [
    ("净水位", "美联储总资产 − 财政部账户 − 逆回购。央行账上还剩多少可用的钱。"),
    ("TGA", "财政部在美联储的账户。钱在这里时不在市场里，TGA 上升 = 抽水。"),
    ("RRP", "逆回购。机构把闲钱存在美联储的池子，RRP 下降 = 钱流回市场。"),
    ("准备金", "商业银行在美联储的存款。低于 $2.80T 视为紧张红线。"),
    ("SOFR − IORB", "隔夜拆借利率减准备金利率。银行之间借一晚现金贵不贵；持续 ≥15bp 才是压力。"),
    ("SRF", "常备回购便利。银行拿国债换现金的紧急窗口，用量 >0 说明有人求救。"),
    ("HY / IG OAS", "垃圾债 / 投资级债相对国债多付的利息。变贵 = 借钱成本变高。"),
    ("期限溢价", "投资者持有长期国债要求的额外补偿。上升 = 对未来财政与通胀的担忧。"),
    ("真息", "名义利率 − 通胀预期。压估值的主要变量，红线 3.0%。"),
    ("VIX", "股市恐慌度，标普期权隐含波动率。≥20 警戒，≥25 恐慌。"),
    ("MOVE", "美债波动率指数。利率晃不晃；Jin 价格层镜头的起点。"),
    ("CDS", "信用违约互换保费。违约保险的价格；本页的 CDS 是模型估算，不是市场报价。"),
    ("融资余额", "FINRA 统计的投资者借券商的钱买股票的余额。杠杆水位。"),
    ("杠杆 ETF", "TQQQ/SOXL 这类 2x/3x 基金。AUM 缩水 = 散户杠杆在撤。"),
    ("广度", "多少板块/成分股站上均线。广度差 = 反弹只靠少数巨头。"),
    ("gamma / OI 墙", "期权做市商的对冲行为与持仓堆积价位。详见期权关键价位看板。"),
]


def glossary_html() -> str:
    items = "".join(
        f'<div class="g-item"><b>{escape(term)}</b><p>{escape(desc)}</p></div>'
        for term, desc in GLOSSARY
    )
    return f'<section class="quality"><div class="quality-head"><h2>术语表</h2>' \
           f'<span class="tag blue">看不懂先查这里</span></div>' \
           f'<div class="g-grid">{items}</div></section>'


def rules_html() -> str:
    rule_rows = "".join(
        f'<div class="rule"><span class="pill {cls}"><i></i>{escape(cond)}</span>'
        f'<span class="rule-text">{escape(meaning)}</span></div>'
        for cond, meaning, cls in RULES
    )
    horizon_rows = "".join(
        f'<div class="metric"><span>{escape(h)}</span><b class="muted">{escape(who)}</b>'
        f'<b class="">{escape(what)}</b></div>'
        for h, who, what in HORIZON
    )
    return f"""
  <section class="quality">
    <div class="quality-head">
      <h2>怎么读：谁在什么时候说了算</h2>
      <span class="tag amber">冲突判读规则</span>
    </div>
    <div class="metrics">{horizon_rows}</div>
    <div class="rules">{rule_rows}</div>
  </section>"""


def verdicts(earn: dict, latest: dict, bc: dict, finra: dict, breadth: dict) -> str:
    ind = g(earn, "indicators", default={}) or {}
    overall = ind.get("overall") or {}
    d = g(earn, "lseg", "direction", default={}) or {}
    b = g(earn, "lseg", "breadth", default={}) or {}
    if overall:
        bits = []
        if isinstance(d.get("chg_3m_pct"), (int, float)):
            bits.append(f"3M {d['chg_3m_pct']:+.1f}%")
        if isinstance(b.get("revision_ratio"), (int, float)) and isinstance(b.get("ratio_4w"), (int, float)):
            bits.append(f"修正广度 {b['revision_ratio']:.2f} vs 4 周 {b['ratio_4w']:.2f}")
        earn_v = {"label": overall.get("label_zh", "—"), "cls": overall.get("status", "amber"), "text": "；".join(bits) or "—"}
    else:
        earn_v = {"label": "无数据", "cls": "amber", "text": "盈利层尚未接入"}

    d30 = latest.get("delta_30d_T")
    d30_b = d30 * 1000 if isinstance(d30, (int, float)) else None
    hy = g(bc, "series", "BAMLH0A0HYM2", "value")
    vix = g(bc, "series", "VIXCLS", "value")
    liq_v = {
        "label": "抽水" if isinstance(d30_b, (int, float)) and d30_b < 0 else "放水",
        "cls": "amber" if isinstance(d30_b, (int, float)) and d30_b < 0 else "green",
        "text": f"净水位 30 日 {fmt(d30_b, 0, 'B', True)}；HY OAS {fmt(hy, 2, '%')}；VIX {fmt(vix, 2)}",
    }

    mom = finra.get("mom_change_mn")
    mom_b = mom / 1000 if isinstance(mom, (int, float)) else None
    sectors = g(breadth, "sectors", default={}) or {}
    above = len(sectors.get("above_50d_names") or [])
    total = sectors.get("count") or 0
    pos_v = {
        "label": "高位回落" if isinstance(mom_b, (int, float)) and mom_b < 0 else "加杠杆",
        "cls": "amber",
        "text": f"融资余额环比 {fmt(mom_b, 1, 'B', True)}；{above}/{total} 板块站上 50 日线",
    }

    rows = ((1, "盈利 · 目的地", earn_v), (2, "流动性 · 潮汐", liq_v), (3, "仓位 · 风速", pos_v))
    return "\n".join(
        f'<div class="verdict l{num}"><span class="verdict-layer"><i></i>LAYER {num:02d} <b>{escape(name)}</b></span>'
        f'<span class="pill {escape(str(v["cls"]))}"><i></i>{escape(str(v["label"]))}</span>'
        f'<span class="verdict-text">{escape(str(v["text"]))}</span></div>'
        for num, name, v in rows
    )


def main() -> None:
    latest = load("latest.json")
    bc = load("latest_bc.json")
    h8 = load("latest_h8.json")
    finra = load("latest_finra_margin.json")
    lev = load("latest_lev_etf.json")
    breadth = load("latest_breadth.json")
    earn = load("latest_earnings.json")
    cds = load("latest_cds.json")
    rows = series_rows()

    ratios: list[float] = []
    try:
        import csv
        with (ROOT / "data/lseg_earnings_history.csv").open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                raw = row.get("revision_ratio")
                if raw:
                    ratios.append(float(raw))
    except (OSError, ValueError):
        ratios = []

    build_utc = latest.get("updated_utc") or "未知"
    as_of = latest.get("as_of") or "未知"

    body = "\n".join((
        layer_section(1, "盈利 · 目的地", "10–20 年",
                      "企业真实产出：利润、现金流、增长。长期看这一层赢；盈利持续复合，价格最终会跟上。",
                      f'<div class="layer-grid">{earnings_cards(earn, ratios)}</div>'),
        layer_section(2, "流动性 · 潮汐", "几个月",
                      "钱的多少、贵贱、信贷可得性。中期看这一层主导；盈利平庸也能涨，盈利优秀也能跌。",
                      liquidity_section(latest, bc, h8, rows)),
        layer_section(3, "仓位 · 风速", "几天–几周",
                      "多少人押了同一个方向、多少杠杆压在上面。短期看这一层决定跌得多快、多凶。",
                      positioning_section(finra, lev, breadth)),
    ))

    html = HTML_TEMPLATE
    html = html.replace("<!--BUILD-->", escape(str(build_utc)))
    html = html.replace("<!--ASOF-->", escape(str(as_of)))
    html = html.replace("<!--VERDICTS-->", verdicts(earn, latest, bc, finra, breadth))
    html = html.replace("<!--LAYERS-->", body)
    html = html.replace("<!--RECEPTOR-->", receptor_section(cds))
    html = html.replace("<!--RULES-->", rules_html())
    html = html.replace("<!--GLOSSARY-->", glossary_html())

    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size:,} bytes)")


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>三层流动性总览 · 盈利 / 流动性 / 仓位</title>
<style>
  :root[data-theme="dark"] {
    --bg: #080c14; --bg-elev: #0f1623; --card: #121b2b; --card-hover: #162236;
    --border: rgba(148,163,184,0.14); --border-strong: rgba(148,163,184,0.26);
    --text: #f1f5f9; --text-sec: #94a3b8; --text-dim: #64748b;
    --green: #10b981; --green-bg: rgba(16,185,129,0.13);
    --amber: #f59e0b; --amber-bg: rgba(245,158,11,0.14);
    --red: #f43f5e; --red-bg: rgba(244,63,94,0.14);
    --blue: #38bdf8;
    --layer1: #60a5fa; --layer1-bg: rgba(96,165,250,0.13);
    --layer2: #2dd4bf; --layer2-bg: rgba(45,212,191,0.13);
    --layer3: #fb923c; --layer3-bg: rgba(251,146,60,0.14);
    --shadow: 0 12px 32px -8px rgba(0,0,0,0.45);
  }
  :root[data-theme="light"] {
    --bg: #f4f6fb; --bg-elev: #ffffff; --card: #ffffff; --card-hover: #f8fafc;
    --border: rgba(15,23,42,0.09); --border-strong: rgba(15,23,42,0.18);
    --text: #0f172a; --text-sec: #475569; --text-dim: #64748b;
    --green: #059669; --green-bg: rgba(5,150,105,0.11);
    --amber: #d97706; --amber-bg: rgba(217,119,6,0.12);
    --red: #e11d48; --red-bg: rgba(225,29,72,0.11);
    --blue: #0284c7;
    --layer1: #2563eb; --layer1-bg: rgba(37,99,235,0.09);
    --layer2: #0d9488; --layer2-bg: rgba(13,148,136,0.10);
    --layer3: #ea580c; --layer3-bg: rgba(234,88,12,0.10);
    --shadow: 0 8px 24px -6px rgba(15,23,42,0.07);
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
         background: var(--bg); color: var(--text); line-height: 1.5; -webkit-font-smoothing: antialiased;
         padding-bottom: 40px; transition: background .2s ease, color .2s ease; }
  .wrap { max-width: 1320px; margin: 0 auto; padding: 22px 22px 0; }
  .topbar { display: flex; justify-content: space-between; align-items: center; gap: 14px; flex-wrap: wrap; margin-bottom: 16px; }
  .brand { display: flex; align-items: center; gap: 11px; }
  .brand-dot { width: 11px; height: 11px; border-radius: 50%; background: var(--amber); box-shadow: 0 0 0 5px var(--amber-bg); }
  .brand h1 { font-size: 1.18rem; font-weight: 750; letter-spacing: -0.01em; }
  .brand-sub { font-size: 0.76rem; color: var(--text-sec); margin-top: 2px; }
  .controls { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .asof { font-size: 0.72rem; color: var(--text-dim); font-variant-numeric: tabular-nums; }
  .btn-ghost { background: var(--bg-elev); color: var(--text-sec); border: 1px solid var(--border); border-radius: 9px;
               padding: 7px 11px; font-size: 0.76rem; font-weight: 650; cursor: pointer; font-family: inherit; }
  .btn-ghost:hover { color: var(--text); border-color: var(--border-strong); }
  .nav { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }
  .nav a { font-size: 0.72rem; color: var(--text-sec); text-decoration: none; border: 1px solid var(--border);
           border-radius: 8px; padding: 5px 10px; background: var(--bg-elev); }
  .nav a:hover { color: var(--text); border-color: var(--border-strong); }
  .summary { background: var(--card); border: 1px solid var(--border); border-radius: 16px; padding: 18px 20px;
             box-shadow: var(--shadow); margin-bottom: 14px; }
  .summary-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
  .eyebrow { font-size: 0.62rem; font-weight: 700; letter-spacing: 0.13em; color: var(--text-dim); }
  .summary-title { font-size: 1.35rem; font-weight: 750; letter-spacing: -0.01em; margin-top: 3px; }
  .pill { display: inline-flex; align-items: center; gap: 4px; padding: 4px 9px; border-radius: 999px;
          font-size: 0.64rem; font-weight: 700; white-space: nowrap; }
  .pill i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; display: inline-block; }
  .pill.green { background: var(--green-bg); color: var(--green); }
  .pill.amber { background: var(--amber-bg); color: var(--amber); }
  .pill.red { background: var(--red-bg); color: var(--red); }
  .l1 { --accent: var(--layer1); --accent-bg: var(--layer1-bg); }
  .l2 { --accent: var(--layer2); --accent-bg: var(--layer2-bg); }
  .l3 { --accent: var(--layer3); --accent-bg: var(--layer3-bg); }
  .verdicts { margin-top: 13px; padding-top: 2px; border-top: 1px solid var(--border); }
  .verdict { display: grid; grid-template-columns: 215px 96px 1fr; align-items: center; gap: 12px;
             padding: 9px 0; border-bottom: 1px solid var(--border); }
  .verdict:last-child { border-bottom: 0; padding-bottom: 0; }
  .verdict-layer { display: inline-flex; align-items: center; gap: 7px; font-size: 0.69rem; font-weight: 700;
                   color: var(--text-sec); white-space: nowrap; }
  .verdict-layer i { width: 6px; height: 6px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 0 3px var(--accent-bg); }
  .verdict-layer b { color: var(--text); font-weight: 700; }
  .verdict-text { font-size: 0.72rem; color: var(--text-sec); line-height: 1.5; }
  .layer { margin-top: 20px; }
  .layer-head { display: flex; align-items: center; gap: 13px; flex-wrap: wrap; margin-bottom: 11px;
                padding: 2px 0 2px 12px; border-left: 3px solid var(--accent); }
  .layer-title { flex: 1; min-width: 240px; }
  .layer-eyebrow { font-size: 0.59rem; font-weight: 700; letter-spacing: 0.15em; color: var(--accent); }
  .layer-title h2 { font-size: 1.04rem; font-weight: 750; letter-spacing: -0.01em; margin-top: 1px; }
  .layer-title p { font-size: 0.69rem; color: var(--text-dim); margin-top: 2px; line-height: 1.5; }
  .pill.horizon { background: var(--accent-bg); color: var(--accent); }
  .sub { display: flex; align-items: baseline; gap: 9px; flex-wrap: wrap; margin: 14px 0 8px; padding-left: 12px; }
  .sub-code { font-size: 0.62rem; font-weight: 700; letter-spacing: 0.1em; color: var(--accent);
              border: 1px solid var(--border-strong); border-radius: 5px; padding: 1px 6px; }
  .sub b { font-size: 0.82rem; font-weight: 700; }
  .sub-desc { font-size: 0.68rem; color: var(--text-dim); }
  .layer-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 11px; }
  .layer-grid.two { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .layer-grid.one { grid-template-columns: minmax(0, 1fr); }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 15px 15px 13px;
          box-shadow: var(--shadow); display: flex; flex-direction: column; min-height: 280px;
          transition: transform .15s ease, border-color .15s ease, background .15s ease; }
  .card.wide { min-height: 0; }
  .card:hover { transform: translateY(-2px); border-color: var(--border-strong); background: var(--card-hover); }
  .card-top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .card-title { font-size: 0.78rem; font-weight: 650; flex: 1; min-width: 90px; }
  .hero-value { font-size: 2.15rem; font-weight: 750; letter-spacing: -0.03em; line-height: 1.1; margin-top: 13px;
                font-variant-numeric: tabular-nums; }
  .hero-value span { font-size: 0.76rem; font-weight: 600; color: var(--text-sec); letter-spacing: 0; margin-left: 4px; }
  .hero-label { font-size: 0.65rem; color: var(--text-dim); margin-top: 2px; }
  .metrics { display: flex; flex-direction: column; gap: 4px; margin: 11px 0 0; padding-top: 10px; border-top: 1px solid var(--border); }
  .metric { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: 0.71rem; line-height: 1.5; }
  .metric span { color: var(--text-sec); }
  .metric b { font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .metric b.red { color: var(--red); } .metric b.green { color: var(--green); }
  .metric b.amber { color: var(--amber); } .metric b.muted { color: var(--text-dim); }
  .spark { width: 100%; height: 44px; display: block; margin: 10px 0 0; }
  .spark-line { fill: none; stroke: currentColor; stroke-width: 1.8; vector-effect: non-scaling-stroke;
                stroke-linejoin: round; stroke-linecap: round; }
  .spark-area { fill: currentColor; opacity: 0.09; stroke: none; }
  .spark-dot { fill: currentColor; }
  .segbar { display: flex; gap: 2px; height: 8px; margin: 20px 0 0; }
  .segbar span { flex: 1; border-radius: 2px; background: var(--border-strong); }
  .segbar span.on { background: var(--green); }
  .read { font-size: 0.7rem; line-height: 1.55; color: var(--text-sec); margin: 9px 0 0; }
  .card-foot { display: flex; justify-content: space-between; align-items: flex-end; gap: 8px; margin-top: auto;
               padding-top: 10px; font-size: 0.59rem; color: var(--text-dim); line-height: 1.4; }
  .card-foot .src { max-width: 78%; }
  .card-foot .src.warn { color: var(--amber); } .card-foot .src.bad { color: var(--red); }
  .tag { display: inline-block; padding: 2px 5px; border-radius: 4px; font-size: 0.57rem; font-weight: 700; white-space: nowrap; }
  .tag.green { background: var(--green-bg); color: var(--green); }
  .tag.amber { background: var(--amber-bg); color: var(--amber); }
  .tag.red { background: var(--red-bg); color: var(--red); }
  .tag.blue { background: var(--layer1-bg); color: var(--layer1); }
  .quality { margin-top: 14px; background: var(--card); border: 1px solid var(--border); border-radius: 16px;
             padding: 18px 20px; box-shadow: var(--shadow); }
  .quality-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
  .quality h2 { font-size: 0.95rem; font-weight: 700; }
  .rules { display: flex; flex-direction: column; gap: 8px; margin-top: 12px; }
  .rule { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .rule-text { font-size: 0.72rem; color: var(--text-sec); }
  .g-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .g-item { background: var(--bg-elev); border: 1px solid var(--border); border-radius: 11px; padding: 11px 13px; }
  .g-item b { display: block; font-size: 0.78rem; margin-bottom: 3px; }
  .g-item p { font-size: 0.69rem; line-height: 1.6; color: var(--text-sec); }
  .footer { margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--border); font-size: 0.65rem;
            color: var(--text-dim); line-height: 1.7; }
  .footer a { color: var(--text-sec); }
  @media (max-width: 900px) { .layer-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 720px) { .verdict { grid-template-columns: 1fr auto; } .verdict-text { grid-column: 1 / -1; }
                              .g-grid { grid-template-columns: 1fr; } }
  @media (max-width: 600px) { .wrap { padding: 16px 14px 0; }
                              .layer-grid, .layer-grid.two, .layer-grid.one { grid-template-columns: 1fr; }
                              .card { min-height: 0; } .hero-value { font-size: 2rem; } }
</style>
</head>
<body>
<div class="wrap">

  <header class="topbar">
    <div class="brand">
      <span class="brand-dot"></span>
      <div>
        <h1>三层流动性总览</h1>
        <div class="brand-sub">Druckenmiller 三层骨架 × Jin 视角（监管 → 水量 → 隔夜价 → 市场定价）</div>
      </div>
    </div>
    <div class="controls">
      <span class="asof">构建 <!--BUILD--> · 行情截至 <!--ASOF--></span>
      <button class="btn-ghost" id="theme-toggle" type="button">浅色</button>
    </div>
  </header>

  <nav class="nav">
    <a href="https://decolo.github.io/net-liquidity-dashboard/">主看板 · 美元水位计</a>
    <a href="https://decolo.github.io/options-key-levels/">期权关键价位</a>
    <a href="#rules">怎么读</a>
    <a href="#glossary">术语表</a>
  </nav>

  <section class="summary">
    <div class="summary-top">
      <div>
        <div class="eyebrow">REGIME SUMMARY · 三层</div>
        <div class="summary-title">先看仓位有没有极端，再看钱是真松还是假松，最后看盈利接不接得住</div>
      </div>
    </div>
    <div class="verdicts"><!--VERDICTS--></div>
  </section>

  <main>
<!--LAYERS-->

    <section class="layer l2">
      <div class="layer-head">
        <div class="layer-title">
          <div class="layer-eyebrow">受体 · 桥</div>
          <h2>谁拿到钱去扩产</h2>
          <p>流动性层的出口、盈利层的入口：AI 巨头与 Neo Cloud 的融资成本。</p>
        </div>
        <span class="pill horizon">几个月</span>
      </div>
      <div class="layer-grid one"><!--RECEPTOR--></div>
    </section>
  </main>

  <div id="rules"><!--RULES--></div>
  <div id="glossary"><!--GLOSSARY--></div>

  <footer class="footer">
    三层流动性总览 · 数据来自 net-liquidity-dashboard 最新快照（<!--BUILD-->）· 不构成投资建议。<br>
    生成脚本：demo/build_three_layer.py ·
    <a href="https://decolo.github.io/net-liquidity-dashboard/">主看板</a> ·
    <a href="https://decolo.github.io/options-key-levels/">期权关键价位</a><br>
    周检（讲者六桶 + COT 仓位）在本地跑：<code>python3 ~/Github/jin-liquidity-watch/skills/jin-liquidity-watch/scripts/pull.py</code>
  </footer>

</div>

<script>
  (function () {
    var root = document.documentElement;
    var btn = document.getElementById("theme-toggle");
    var saved = localStorage.getItem("three-layer-theme");
    if (saved) root.setAttribute("data-theme", saved);
    function sync() { btn.textContent = root.getAttribute("data-theme") === "dark" ? "浅色" : "深色"; }
    sync();
    btn.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      localStorage.setItem("three-layer-theme", next);
      sync();
    });
  })();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
