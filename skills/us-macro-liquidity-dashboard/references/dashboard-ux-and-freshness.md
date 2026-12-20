# Desk UX + data freshness (user-hardened)

## UX (why earlier desks failed)

1. v1 (multi-panel English flags + Holdings up front): too much jargon, Holdings timestamps confused with live quotes.
2. v2 (3 text cards + 15-row main table + static PNGs hidden in `<details>`): still felt heavy and visually crude — a 15-row text table forces the user to memorize what numbers mean instead of seeing trends and danger zones visually.

**Target layout (trend-chart-first ECharts):**

1. Header: title + time-window switcher (`近1月 / 近2月 / 近半年`) + theme toggle + `数据日` vs `拉取日` stamp.
2. Hero verdict bar: status pill (`🟢/🟡/🔴`) + dynamic 1-sentence plain-Chinese takeaway + 4-stage clickable pipeline strip (`① 央行总水库 → ② 银行隔夜水管 → ③ 企业信用与估值 → ④ 股市心率与外资`).
3. **2×2 interactive ECharts trend grid** (the primary screen — no 15-row table, max 2 series per canvas, secondary views behind compact `.mini-seg` header toggles):
   - Card 1 (水源水量): Net Liquidity line + 30d net flow green/red bars; toggle `准备金红线` plots `WRESBAL` against `3.00T 警戒 / 2.80T 缺水河床红线`.
   - Card 2 (隔夜水价): `SOFR − IORB` line + NY Fed SRF emergency repo $B bars (`≤0bp` easy zone, `+15bp 抢钱警报线`); toggle `大行过路费` plots `SOFR − TGCR` against `+4bp 月末考核 / +6bp 惜贷红线`.
   - Card 3 (企业信用与估值重力): `HY OAS` line + `MOVE` dashed line (`4.5% 信贷爆雷红线`); toggle `10年真利息` plots `DFII10` 10Y real rate against `2.5% 承压 / 3.0% 估值高压红线`.
   - Card 4 (股市现场与外资): `VIX` line + `USD/JPY` line (`20 警戒线` / `25 恐慌抛售线`).
   - Each card gets **one** short everyday analogy line and **one** 1-line chart-reading rule; watch-bar alerts derive dynamically from `brief.rating_drivers` + live thresholds (never hardcode calendar dates).
4. `<details>` drawer at bottom (collapsed by default): slow/secondary gauges (sector breadth >50d MA, FINRA monthly margin debt, leveraged ETF AUM, SEC tech-bond filings, ICI weekly flows) + 3 one-line anti-pitfall rules.
5. `<details>` for Holdings — local-only optional; show `capital.timestamp` separately from pull time.

**Do not:** front-load English heuristic flag chips; dump 15 metric rows into a main table; hide the primary trend charts inside collapsed drawers; treat Holdings as core.

## Three clocks

| Clock | Example field | Meaning |
|-------|---------------|---------|
| 拉取日 | `updated_utc` on latest*.json | When we downloaded |
| 数据日 as_of | FRED last observation, ICI week end, FINRA month | What the number is *about* |
| 平台资金时刻 | `capital.timestamp` | LB capital snapshot session (often last cash close) |

## Freshness check recipe

```bash
# local clocks
python snapshot_report.py
# or jq as_of fields from latest.json / latest_bc.json

# live FRED last row (narrow window avoids timeout)
curl -sL "https://fred.stlouisfed.org/graph/fredgraph.csv?id=SOFR&cosd=2026-06-01" | tail -3
# compare WALCL, RRPONTSYD, VIXCLS, BAMLH0A0HYM2, DEXJPUS, ...

# FINRA still on page month?
# ICI combined xls last weekly date vs latest_ici_flows.json
```

**Answer shape when challenged:** table 本地 as_of | 源站末条 | 判定 — not “yes all fresh”.

## Agent self-check of local web

```bash
curl -s http://127.0.0.1:8765/api/health
curl -s http://127.0.0.1:8765/ | head   # expect 极简看板 / 数据日
jq '.summary' site/snapshot.json
jq '.rows[-1]' site/api/series.json
```

If user says 看不懂: fix UI first, do not add more metrics.
