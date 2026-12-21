---
name: macro-liquidity
description: Use when 查美元/美股流动性、净水位、SOFR−IORB、FINRA 融资、看板或快照。
---

# US Macro Liquidity Dashboard

Class-level workflow for **getting and reading** dollar-system (A-layer) liquidity numbers—and knowing what they do *not* measure. This skill is the **data + tooling** path.

## When to use

- User wants **current** Net Liquidity / TGA / RRP / reserves / SOFR−IORB
- Build or extend a local dashboard (Python charts, `latest.json`)
- Search open-source before writing a scraper from scratch
- Connect live numbers to the A/B/B'/C equity-liquidity map

Do **not** use this skill alone for “is the market going up?” — A-layer is funding plumbing, not a price oracle.

## Layer discipline (non-negotiable)

| Layer | Question | This skill’s default scope |
|-------|----------|----------------------------|
| **A** | System water + overnight price | **In scope** — `update.py` |
| **B auto (daily FRED)** | Credit / FX carry proxy / dollar / curve | **In scope** — `update_bc.py` |
| **B monthly** | FINRA margin debt | **In scope** — `update_finra_margin.py` (**not** daily observation) |
| **B event** | Hyperscaler debt *SEC form proxy* (424B/FWP…) | **In scope** — `update_bond_issuance.py` (not full IG size calendar) |
| **B still manual** | Buybacks, TIC, deal size/coupon extraction | Templates/KB |
| **C auto** | VIX | **In scope** — `update_bc.py` |
| **C holdings** | L2 / capital / option PC on *your* names | **Optional only** — user持仓常变; not a stable desk series |
| **C hard** | Full-market gamma / CTA / book depth index | Out of scope here → `market-heat-gauge`（gamma 五层剧本 + 期权关键价位看板）、`references/cta-quant-liquidity-framework.md`（CTA/系统化资金） |

**Never:** CDS widen = “Fed has no liquidity”; tech CapEx bonds = “Fed easing”; RRP↓ = automatic equity bullish; DXY = bank reserves; Longbridge capital = official exchange tape.

**已移除：** ICI 基金流层（ici.org 整站 403，无法抓取）—— 不要在脚本表、cron 或页面里再引用它，移除清单见下文「移除一个数据层」。

KB topics: `us-dollar-liquidity`, `us-equity-liquidity-sources`, `yen-carry-us-liquidity`, `tech-ai-capex-debt`, `hyperscaler-ai-capex-debt-snapshot`.

## Prefer open source before greenfield

1. Survey GitHub / awesome lists for `net liquidity`, `WALCL`, `RRPONTSYD`.
2. **Default A-layer base:** [ruleaker/net-liquidity-dashboard](https://github.com/ruleaker/net-liquidity-dashboard)  
   **公网已发布版:** 主看板（目录）https://decolo.github.io/net-liquidity-dashboard/ ；美元水位计在 `/water-level.html`；三层总览 `/three-layer.html`；期权关键价位 `/options/`（GitHub Pages；本地 127.0.0.1:8765 需手动起）  
   - FRED **CSV** (no API key)  
   - Correct unit conversion to $T  
   - `latest.json` + dark charts + optional GH Actions  
3. Fuller Chinese “environment score” (optional read, do not copy as trading system): [YSKM523/macro-liquidity](https://github.com/YSKM523/macro-liquidity)  
4. Resource index: [ruleaker/awesome-macro-liquidity](https://github.com/ruleaker/awesome-macro-liquidity)

**Pitfall:** Re-implementing WALCL−TGA−RRP without unit tests — RRP is **billions**, WALCL/TGA **millions**.

## Local base path & CI reality

Repo root: `~/Github/net-liquidity-dashboard` (remote `Decolo/net-liquidity-dashboard`, deployed to `https://decolo.github.io/net-liquidity-dashboard/`).

GitHub Actions (`.github/workflows/update.yml`) runs automatically at 22:00 UTC Mon–Fri (`daily`, plus `weekly` on Mondays and `monthly` on the 1st), appends `data/brief_history.jsonl`, builds `site/` (`snapshot.json`, `api/brief.json`, `index.html`), commits data back to `main`, and deploys GitHub Pages. Because CI updates in the cloud without this Mac, **the local checkout can lag behind `origin/main` by weeks** — read `https://decolo.github.io/net-liquidity-dashboard/snapshot.json` + `raw.githubusercontent.com/Decolo/net-liquidity-dashboard/main/data/brief_history.jsonl` (or `git pull` first) rather than trusting stale local `latest*.json`.

Scripts (configured via `jobs.json`, run from `~/Github/net-liquidity-dashboard` with `.venv`):

| Script | Layer | Cadence | Output |
|--------|-------|---------|--------|
| `python update.py` | A (+ SOFR/IORB/EFFR/TGCR/WRESBAL + NYFed SRF) | daily | `latest.json`, `data/a_series_180d.json`, charts |
| `python update_bc.py` | B/C FRED (+ DFII10 10Y real rate) + Yahoo `^MOVE` + CP/FX/labor | daily | `latest_bc.json`, `data/bc_series_180d.json`, charts |
| `python update_h8.py` | A bank loan transmission (H.8) | daily | `latest_h8.json`, chart |
| `python update_buybacks.py` | B buyback proxy (PKW/SPY + quarterly) | daily | `latest_buybacks.json`, chart |
| `python update_breadth.py` | C sector breadth (>50d MA %) | daily | `latest_breadth.json`, chart |
| `python update_lev_etf.py` | B/C leveraged ETF AUM (`data/lev_etf_history.jsonl`) | daily | `latest_lev_etf.json`, chart |
| `python update_bond_issuance.py` | B tech debt SEC forms (424B/FWP) | daily/event | `latest_bond_issuance.json` |
| `python update_finra_margin.py` | B market margin debt | monthly | `latest_finra_margin.json` |
| `python holdings_liquidity_snapshot.py` | C holdings micro (LB, local only, gitignored) | session | `latest_holdings_liq.json` |
| `python build_site.py` | static Pages bundle + `brief_history.jsonl` upsert | CI / build | `site/snapshot.json`, `site/api/brief.json`, `site/api/series.json` |
| `python run_jobs.py daily\|weekly\|monthly\|session\|all` | bucket runner | cron / CI | runs above |

```bash
cd ~/Github/net-liquidity-dashboard && source .venv/bin/activate
git pull                      # sync CI-committed JSON/history before local work
python run_jobs.py daily
```

**Still missing from auto scripts:** TIC, sized IG deal calendar, market-wide gamma.  
**User stance:** FINRA / bond = **non-daily** — keep out of daily primary view.

## FRED series bank (A-layer)

| Series | Role | FRED units (typical) | Into $T |
|--------|------|----------------------|---------|
| `WALCL` | Fed total assets (Wed level; H.4.1 ~Thu) | millions | / 1e6 |
| `WTREGEN` | TGA week average | millions | / 1e6 |
| `RRPONTSYD` | ON RRP volume | **billions** | / 1e3 |
| `WRESBAL` | Reserve balances (official-ish quantity) | millions | / 1e6 |
| `SOFR` | Secured overnight financing rate | percent | — |
| `IORB` | Interest on reserve balances | percent | — |
| `EFFR` | Effective federal funds rate (unsecured bank-to-bank) | percent | — |
| `TGCRRATE` | Tri-party general collateral rate (`SOFR−TGCR` = dealer bridge fee) | percent | — |

```text
Net Liquidity [M] = WALCL − TGA − RRP   # market convention, not Fed official
SOFR − IORB (bp)  = (SOFR − IORB) × 100
```

**Price vs quantity:**  
- Quantity (WALCL / WRESBAL / Net Liq): how much water.  
- Price (SOFR−IORB): how expensive overnight funding feels.  
- They can diverge; **do not** conclude “tight” from Net Liq alone if SOFR sits **below** IORB.

Optional day-frequency TGA: Treasury Fiscal Data API (`https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance?filter=record_date:gte:YYYY-MM-DD&page[size]=300&sort=record_date`). Filter `account_type == "Treasury General Account (TGA) Closing Balance"` and read `open_today_bal` ($ millions — DTS stores the closing row's figure in `open_today_bal` while `close_today_bal` is `"null"`). Daily TGA ≠ WTREGEN week avg — label which you use.

Zero-key fast JSON supplements (prefer over sequential FRED CSV pulls, which time out over local proxies):
- **NY Fed SRF / Repo emergency operations & collateral mix (Treasury / Agency / Agency MBS):** `https://markets.newyorkfed.org/api/rp/repo/all/results/last/90.json` → `repo.operations[]` where `operationType == "Repo"`, sum `totalAmtAccepted / 1e9` ($B) by `operationDate`. Note: SRF accepts Treasury, Agency debt, and **Agency MBS** as standard eligible collateral — do not conflate SRF Agency MBS collateral with private commercial real-estate CMBS bailouts.
- **Dealer balance-sheet bridge fee (`SOFR − TGCR`):** FRED `TGCRRATE` (daily CSV, zero key) or NY Fed `secured/tgcr/last/100.json`. Baseline median ~`+2bp`; `≥+4bp` = month/quarter-end window-dressing congestion; `≥+6bp` = dealer balance-sheet lockup (distinguishes temporary regulatory bottleneck from permanent reserve drain).
- **Bank reserves scarce-floor (`WRESBAL`):** `< 3.00T` = getting shallow (amber); `< 2.80T` = scarce-reserve floor (LCLoR red line — banks compete aggressively for overnight cash even when headline Net Liquidity looks ~5.8T).
- **10Y real interest rate (`DFII10`, TIPS yield):** FRED `DFII10` (daily CSV). Measures true inflation-adjusted valuation gravity on tech growth stocks & gold (`≥2.5%` = valuation headwind, `≥3.0%` = heavy gravity red line; separates "credit default risk" HY from "real rate valuation compression").
- **NY Fed overnight rates (often 1 business day fresher than FRED):** `https://markets.newyorkfed.org/api/rates/secured/sofr/last/90.json`, `secured/tgcr/last/90.json`, `unsecured/effr/last/90.json` → `refRates[]` (`effectiveDate`, `percentRate`).
- **Bond rate volatility (`^MOVE`):** `yfinance.Ticker("^MOVE").history(period="3mo")` — pass `period=` (`"1mo"` / `"3mo"`), never `start=`, because Yahoo's chart endpoint returns `result: None` on `^MOVE` date-range queries.

CSV pattern (no key, always pass narrow `cosd=` window + short curl `--max-time`):

```text
https://fred.stlouisfed.org/graph/fredgraph.csv?id=WALCL&cosd=2026-06-01
```

## Reading a snapshot (template)

```text
WALCL / TGA / RRP / Net Liq / Δ30d  → quantity story
WRESBAL                             → bank reserves anchor
SOFR, IORB, SOFR−IORB bp            → price story
as_of dates                         → do not mix stale weekly with daily blindly
```

Heuristics **[H]** only:

- RRP ≈ 0 → parking facility empty; **not** automatic risk-on  
- SOFR−IORB clearly **positive and rising** → funding stress watch  
- SOFR−IORB **near zero or negative** → price layer not stressed  
- Net Liq ↑ with SOFR stress → dig deeper (composition, calendar)

## B/C FRED series (`update_bc.py`)

| Series | Layer | Role |
|--------|-------|------|
| `BAMLH0A0HYM2` | B-credit | HY OAS (wider = credit tighter) |
| `BAMLC0A0CM` | B-credit | IG OAS |
| `DFII10` | B-real-rate | 10Y real interest rate / TIPS yield (≥2.5% valuation headwind, ≥3.0% red line) |
| `^MOVE` (Yahoo) | B-rates-vol | ICE BofA Treasury vol (`period="6mo"` via yfinance) |
| `VIXCLS` | C-vol | Equity vol thermometer |
| `DEXJPUS` | B-carry | USDJPY; sharp ↓ = yen strength / carry stress proxy |
| `DTWEXBGS` | B-dollar | Broad USD — **not** reserves |
| `T10Y2Y` | B-curve | 10Y−2Y context |
| `THREEFYTP10` | B-term-premium | 10Y term premium (Kim-Wright) — 长期钱价格；周更，滞后约 1 周 |

Heuristic flags in JSON are **teaching aids only** (e.g. HY≥4.5, VIX≥25, USDJPY −2 in 5d).

## Holdings micro (`holdings_liquidity_snapshot.py`) — deprioritized

**User stance:** 持仓一直在变 — do **not** treat Holdings as a primary series, chase list mismatches, or put it front-and-center on the web desk. Fold as optional / on-demand.

Longbridge query only: `positions` → `quote` / `depth` / `capital` / `option volume`.

**Three clocks (never collapse):** (1) 快照拉取 `updated_utc` (2) 报价 last/post (3) 资金流 `capital.timestamp` — often prior cash session. After hours empty depth is normal. Platform capital ≠ exchange tape.

## Cadence & cron (do not flatten to daily)

Project `SCHEDULE.md` + `references/finra-ici-bond-fetch.md`.

| Bucket | Scripts | Suggested |
|--------|---------|-----------|
| daily | `update.py`, `update_bc.py`, `update_bond_issuance.py` | weekdays AM |
| monthly | `update_finra_margin.py` | ~25th (publish lag) |
| session | `holdings_liquidity_snapshot.py` | US cash hours / on demand |

```cron
30 8 * * 1-5  cd ~/net-liquidity-dashboard && .venv/bin/python run_jobs.py daily >> logs/daily.log 2>&1
0 10 25 * *   cd ~/net-liquidity-dashboard && .venv/bin/python run_jobs.py monthly >> logs/monthly.log 2>&1
```

## Web dashboard + agent fetch (local)

Project root: `~/Github/net-liquidity-dashboard`（注意：不是 `~/net-liquidity-dashboard`，旧路径不存在，2026-09-28 实测修正）

```bash
cd ~/Github/net-liquidity-dashboard && source .venv/bin/activate
python server.py                 # http://127.0.0.1:8765/
# optional: python server.py --refresh daily
```

| URL | Use |
|-----|-----|
| `http://127.0.0.1:8765/` | **ECharts 趋势图解版** (`web/index.html`, 4 站趋势图 + 慢变量抽屉，与线上 GitHub Pages 双模式同源) |
| `/api/snapshot` | Merged JSON (agent default) |
| `/api/brief` `/api/series` | 白话评级摘要 (`brief.json` v1) + 180日对齐趋势序列 (`series.json`，含 NYFed SRF 急诊量与 Yahoo `^MOVE`) |
| `/api/report` | Plain-text read-order report |
| `/api/a` `/api/bc` `/api/finra` `/api/bond` `/api/holdings` | Single layer |
| `POST /api/refresh?bucket=daily\|monthly\|session\|all` | Re-pull then return snapshot |

**No server (agent CLI):**

```bash
python snapshot_report.py          # text
python snapshot_report.py --json   # full merge
```

### Desk UX rules (user-corrected — non-negotiable)

Both the original multi-panel English-flag desk AND a 15-row text-heavy main table felt overwhelming and crude to the user. When building or updating web views (or standalone ECharts HTML prototypes in `~/hermes-tmp`):

1. **Trend-chart-first, not table-first**: lead with a 1-sentence plain verdict + 4-stage pipeline strip (`央行水库 → 隔夜水管 → 企业信用 → 股市心率`) + 4 interactive ECharts trend cards (2×2 grid) covering only the core fast gauges:
   - ① 水源水量：净流动性趋势 + 近30日进出水红绿柱（右上可一键切看 `WRESBAL` 银行准备金 `2.80T` 缺水河床红线）
   - ② 隔夜水价：`SOFR − IORB` 利差线 + 央行 SRF 急诊借款柱状图（右上可切看 `SOFR − TGCR` 大行通道过路费 `+4/+6bp` 考核堵车线）
   - ③ 企业信用与估值重力：垃圾债 `HY OAS` + 债市波动 `MOVE`（右上可切看 `DFII10` 10年实际利率 `2.5%/3.0%` 估值重力线）
   - ④ 股市情绪与跨国套息：`VIX` + `USD/JPY`
2. **Draw judgment thresholds directly on the canvas**: put dashed `markLine` / `markArea` bands with plain Chinese labels on every chart (`+15bp 抢钱警报线`, `2.80T 缺水河床红线`, `4.5% 信贷爆雷红线`, `3.0% 估值高压红线`, `VIX 20 警戒 / 25 恐慌抛售线`) so the curve's distance to the line explains itself visually without long prose. Keep max 2 series per canvas — expose secondary views (`WRESBAL`, `SOFR−TGCR`, `DFII10`) via a compact `.mini-seg` header toggle rather than stacking 3+ lines on one chart.
3. **Ultra-concise everyday copy**: max one 1-line everyday analogy per card (水库锁水、底水河床、当铺借钱、大行过路费、央行挂急诊、违约保险、真利息地心引力、测心率) + one 1-line reading guide; provide time-window toggles (`1M / 2M / 6M`). Avoid hardcoding calendar event dates in `web/index.html` — compose watch alerts dynamically from `brief.rating_drivers` and live threshold checks so deployed Pages never go stale.
4. **Collapse ALL slow/secondary metrics**: put FINRA margin, SEC 424B filings, sector breadth, and leveraged ETF AUM inside a collapsed `<details>` drawer at the bottom — never dump 15 metric rows onto the primary screen.
5. Every card/metric still separates **数据日** vs **拉取日**; Holdings stays optional/collapsed.
6. If user questions legibility/dates: inspect live JSON/DOM yourself first.

Detail: `references/dashboard-ux-and-freshness.md`.

## Freshness honesty (before “都是最新”)

Pull OK ≠ every field is calendar-today. Spot-check live FRED (`cosd=` recent window; full CSV may timeout), FINRA page month, SEC filings window. Answer with **as_of vs source table**, not blanket yes. DEXJPUS/DTWEXBGS often lag at source; WALCL weekly; Holdings not in `daily` bucket.

## Analysis framework (when user asks “现在流动性怎样”)

**Completion criterion:** A quantity + A price + B credit or yen + C VIX; label slow lag; no liquidity=bullish. **Holdings skip by default.**

1. Load `/api/snapshot` or `snapshot_report.py --json`  
2. A quantity — Net Liq, 30d Δ, WRESBAL, RRP  
3. A price — SOFR−IORB bp  
4. B daily — HY; USDJPY; curve context  
5. C daily — VIX  
6. B slow only if needed + lag label  
7. Holdings only if user asks  
8. Concise Chinese + 数据日; no trade order  
9. Never: CDS=Fed empty; tech bonds=Fed QE; RRP↓=auto risk-on; DXY=reserves

### 小白向回复范例（实测 2026-07-13 结构，数字每次重拉）

**先一句话结论** → **三问**（水/隔夜价/风险管道）→ **主表数字+数据日** → **慢变量一行** → **红线**。

```text
结论：水管不紧 + 隔夜不贵 + 信用/波动平静 → 环境偏松；≠买卖指令

① 水：NetLiq / 30dΔ / WRESBAL / RRP  + as_of
② 价：SOFR−IORB bp（≤0 偏松；≥+15 走阔警惕）+ funding_as_of
③ 险：HY / VIX / USDJPY(常滞后) + as_of
慢：FINRA 月、SEC 发债文件 — 标滞后
不做：持仓微观默认跳过；不写「所以做多/做空」
```

### 解释一个概念 / 对比（用户说「太长了」「我是小白」「看不懂」时）

- **ASCII 图先行**：一张对话内文字图 + 一句话结论，全文压在 10 行左右，不写多段论证。
- **一次一个概念配一个日常比喻**（水塔 vs 水龙头、借 30 年的担惊受怕补偿）；堆公式或多个新名词会被直接放弃理解。
- **「太长了」= 压缩，不是重讲**：把上一版压成 ≤6 行核心结论，不要换一套说法再展开一遍。
- **问「有没有数据源 / 能不能拿到」= 要取舍，不要普查**：先给「做哪几项、其余别做」的两三行建议 + 一句「要我动手吗」。用分类表格把每条源都列一遍，用户读不进去，要的是结论。
- **第二次说「太长了」「直接说你的建议就好」= 只剩一行建议 + 一个确认问题**：不再补理由、表格或备选方案，再解释就是没听懂。
- 指标名先翻成白话再给读数，不要直接甩 `IR vol 6.2→5.8` 这类原始数字。
- **白话里不夹缩写**：解释里出现 `IR vol` / `OAS` / `CDS` 这类词，用户下一步必然反问「什么的利率」「这是什么」。先用日常说法（利率晃不晃、借长期钱要加多少价），等用户问缩写再给。
- **泛指词当场落到具体品种**：说「利率波动」要补是 10年国债的波动还是互换期权隐含波动率，说「保费」要补是公司债比国债多付的利息还是违约保险。白话不等于含糊——只给泛指词，用户会立刻反问「什么的利率」「这就是 CDS 吗」，白绕一轮。
- **看板标签本身不能误导**：OAS 类指标在卡片上写「违约保费」会被当成 CDS。标「公司债比国债多付的利息」，把「违约保险」留给 CDS 代理；两者方向一致但不是同一个数，混着标用户会把它们当成一回事。
- **讲传导链一次只引入一个变量**，讲完停下确认，不要一口气铺完整条链再回头补——用户会在第二个变量上掉队，表现为连着追问「没理解」。
- **「太抽象了 / 看不懂」= 换具体数字算例，不是换一套说法重讲框架**。压估值类问题直接算「未来的 100 块在今天值多少」（当前利率 vs 2% vs 1%，1/5/10/20/30 年）和「每年赚 10 块的股票在不同利率下该值多少」两组表，数字摆出来比任何解释都快。
- **判断类问题给分解表，不给推理链**。问「市场是不是在押注降息」时，先用套利恒等式（借十年 ≈ 借十次一年）推出「长端 = 预期短端平均 + 期限溢价」，再逐期限（2Y/5Y/10Y 各配 `THREEFYTP2/5/10`）算「名义 − 期限溢价 = 预期未来政策利率」并与当期政策利率比，两张表并排（现在 vs 历史某时点）。不要直接拿名义长端减政策利率——溢价可正可负，会把补偿读成预期。模型估计值只讲方向不讲精度。推导与交付细节见 `references/rates-and-curve-layer.md`。
- 用户要「图文通俗解释」时写**独立讲解页**（`~/hermes-tmp/build_rates_explainer.py` → `<date>-rates-explainer.html`），一课一个概念、一课一张图，配深色 ASCII 文字图打头。不要往数据看板里加图——看板是查数用的。

## FRED 备用源（已实现 2026-12-19，A 层补齐 2026-12-21）

`update_bc.py` 和 `update.py` 都调 `fallback_sources.py`：FRED 失败时才走备用源，正常日子零额外请求。逐序列 try/except，单个源失败不再拖垮整层；`bc_series_180d.json` 对失败序列保留上一次好值（stale-not-missing）。A 层走了备用源时，`latest.json` 会写 `fallback_series: [...]` 标出来。

| 序列 | 备用源 | 口径/限制 |
|------|--------|-----------|
| `WALCL` | Fed H.4.1 预格式化包 zip（`RESPPMA_N.WW`） | 总资产减合并抵销，周三水平，$M；与 FRED 同日对齐（2026-12-16 = 6,749,679） |
| `WRESBAL` | Fed H.4.1 同包（`RESH4R_XAW_N.WW`，不是 `..._N.WW` 周三水平） | 准备金**周均值**，$M；2026-12-16 = 2,995,713 与 FRED 一致 |
| `WTREGEN` | Treasury DTS 日度 TGA 收盘余额 → 日频 ffill → 7 日滚动均值只取周三 | 复现 H.4.1 周均值定义（2026-12-16: 849,676 $M vs FRED 0.85T）；DTS 只有 2022-04 起 |
| `RRPONTSYD` | NY Fed `/api/rp/reverserepo/all/results/last/500.json`，只算 `operationType=Reverse Repo` + `term=Overnight`，按日求和 /1e9 → $B | `search.json` 对 reverserepo 返回 400，`last/N` 上限 500 次操作 ≈ 2 年 |
| `SOFR` / `EFFR` / `TGCRRATE` | NY Fed `rates/{secured/sofr,unsecured/effr,secured/tgcr}/search.json?startDate=&endDate=` | 全历史（2020 起），`refRates[].percentRate` |
| `IORB` | Fed PRates 包 `FRB_PRATES_xml.zip`（`RESBM_N.D`） | 含下一工作日预发行行，按 `date.today()` 截断；与 SOFR 求交集才出利差 |
| `VIXCLS` | CBOE `VIX_History.csv` | 注意 FRED VIXCLS 比 CBOE 晚一天 |
| `T10Y2Y` / `DTB3` | Treasury 名义收益率曲线 CSV | |
| `DFII10` | Treasury 实际收益率曲线 CSV | |
| `T10YIE` | 名义 10Y − 实际 10Y | |
| `CPILFESL` / `PAYEMS` / `UNRATE` | BLS API v1（免 key，25 次/天） | |

无备用源、失败即跳过：HY/IG OAS（ICE BofA 专有）、`THREEFYTP10`（Kim-Wright）、`DTWEXBGS`、`DEXKOUS`、`DCPF3M`/`DCPN3M`、`WLRRAFOIAL`、`GDP`、**H.8**（`TLAACBW027SBOG`/`BUSLOANS`：H.8 包 zip 里的 `SERIES_NAME` 是 `B1001NCBA` 这类编码，没做映射，`update_h8.py` 仍整层失败）。

踩坑：H41 zip 9MB 解出 127MB XML（`H41_data.xml`），`ET.iterparse` 扫一遍约 5–6 秒，只取目标 `SERIES_NAME` 并 `el.clear()`；PRates zip 55KB 很小。Fed DDP 预格式化包 2027-03-31 退役，届时改用各 release 页 XML（页面声明 XML 仍保留）或 FRED 恢复后主路径。

BLS 坑：v1 返回的行里 `period` 可能是 `M13`（年均值），解析时只收 `M01`–`M12`，否则整条序列解析失败变空。

`update_cds.py` 的无风险利率 `DTB3` 也走 `fallback_sources.fallback("DTB3")`（Treasury 3M CSV），FRED 403 时 CDS 代理层不再整层失败（2026-12-21）。

## VIX 口径（唯一权威处）

其他 skill 提到 VIX 新鲜度时指向这里，不要各写一份。

| 源 | 新鲜度 | 用法 |
|----|--------|------|
| CBOE `VIX_History.csv` | 当日收盘，最快 | **首选**；307 重定向，curl 要 `-L` |
| FRED `VIXCLS` | 比 CBOE 晚一个交易日 | 看板主源；403 时由 `fallback_sources.py` 切 CBOE |
| 水位计 `series.json` 的 `vix` | 可能滞后一天 | 只做趋势对齐，不要当最新读数 |
| yfinance `^VIX` | 与 CBOE 一致 | 临时取数（`references/macro-sentiment-dashboard.md` 的快拉脚本） |
| Longbridge `.VIX.US` | 实时 + 日K（单次 1000 根） | 本地临时查；要 token，CI 不接 |

阈值：VIX ≥ 20 警戒（`market-microstructure` 用它推翻「正常 regime」假设），≥ 25 恐慌抛售线。

## 长期钱价格：免费源实测（2026-12-16）

用户问「Jin 看重的长期水价能不能拿到」时直接查这张表，不要重新普查。

| 指标 | 源 | 结论 |
|------|-----|------|
| 期限溢价 | FRED `THREEFYTP10`（Kim-Wright 口径） | ✓ 免 key，1990 起 9,217 行，滞后约 1 周 |
| ACM 期限溢价 | NY Fed | ✗ 页面 302→404，`markets.newyorkfed.org/api/acm/*` 400，无免费端点 |
| swap spread | FRED `DSWP10` | ✗ 2016-10-28 停更 |
| swap 结算 | CME `CmeWS/mvc/Settlements/...` | ✗ 403 封 IP（自动化抓取） |
| OAT-Bund 日频 | ECB `data-api` FM 数据流 | ✗ 7 维 series key 试多组均 404，未试通 |
| OAT-Bund 月频 | FRED `IRLTLT01FRM156N` − `IRLTLT01DEM156N` | ✓ 可用但月频 |

已接进看板的只有 `THREEFYTP10`（第 3 站副标题 + tooltip）。swap spread 与 OAT-Bund 不做：前者无免费源，后者只有月频。

## CDS 在不在观察方法里？

| | 状态 |
|--|------|
| **概念层** | **有** — 早期框架与 KB：`CDS 走阔 ≠ Fed 没水`；信用压力可来自 B 层，勿并进 A |
| **日常自动管道** | **有代理，无市场数据** — `update_cds.py` 已在 `jobs.json` daily 桶，产出 `latest_cds.json`（Merton 结构模型 + DD→CDS 经验映射，覆盖 7 家超大科技股）。不是市场报价：校准锚在 ORCL/MSFT 三个参考点上，绝对值自指，只有方向和排序可读；名单里没有 neocloud。脚本 import `scipy`，`requirements.txt` 必须有它，否则 CI 静默失败 |
| **信用替代** | **有** — 日频用 **HY OAS**（`BAMLH0A0HYM2`）当「怕不怕违约」温度计 |
| **若用户问 CDS** | 解释定义 + 与 OAS 分工；看板第 3 站有「AI巨头CDS」模式（横条图，读 `snapshot.layers.cds.results`），必须同时说明是模型估算、不是市场报价 |

**白话：** CDS≈给债券买的违约保险价；日常用「公司债比国债多付多少利息（HY/IG OAS）」做观察，CDS 代理只给排序和方向。两者不是同一个数：OAS 是债券本身的利差，CDS 是另一份保险合约，CDS 动得更快。看到别人喊 CDS 不代表 A 层准备金没了。
## Extension order

1. ~~A + SOFR/IORB/WRESBAL~~  
2. ~~B/C FRED~~  
3. ~~Holdings micro (optional)~~  
4. ~~FINRA / SEC debt-form (non-daily)~~  
5. ~~Web + 极简中文 desk + API~~  
6. Optional: ETF share proxy, TIC, 424B size parse  
7. No auto position-score without honesty labels

## 停更诊断（某层数据悄悄不动）

排查顺序：

1. `gh run list --repo Decolo/net-liquidity-dashboard --limit 15` — 定时任务是否真的在跑、最后一次成功是什么时候。GitHub schedule 常延迟数小时，漏跑也常见。
2. 抓线上 `https://decolo.github.io/net-liquidity-dashboard/snapshot.json`，逐层比对 `updated_utc` 与 `as_of`，定位是哪一层落后。
3. `gh run view <id> --log` 找该层的 Traceback。job 步带 `continue-on-error`，所以整条流水线仍报 success，必须展开日志才看得到失败。

判定源站问题还是脚本问题：直接 `curl` 源的下载 URL（先按脚本里的 UA，再换浏览器 UA），看状态码和 content-type。整站 403 + `Access Denied` 指向边缘 CDN 拦自动化请求，换 UA 无效，此时只能换源或停用该层。

可见性机制（已实现）：`build_site.py` 的 `STALE_LIMITS_DAYS` 按各层发布节奏判定停更，写入 `snapshot.stale_layers`；`web/index.html` 顶部渲染提示条；workflow 的 "Flag stale layers" 步输出 `::warning::`。新增数据层时把阈值一并加进 `STALE_LIMITS_DAYS`，否则新层停更依旧静默。

## 移除一个数据层（端到端清单）

停更的层确认不要了就整体删掉，漏一处就会在页面或 CI 里留下幽灵引用。按顺序改：

1. `git rm` 抓取脚本 + `latest_*.json` + `data/*.csv`（同层历史文件一起删）
2. `jobs.json` 去掉对应 bucket；workflow 去掉该 bucket 的 cron、步骤和 dispatch 选项
3. `server.py`：`JSON_FILES` 条目、`summary` 字段、`build_report` 行、docstring 里的路由与 bucket 列表
4. `build_site.py`：`STALE_LIMITS_DAYS` 与 `LAYER_LABELS_ZH` 的条目，`site_snapshot()` 里 `layers.pop(<key>)`
5. `web/index.html`：渲染该层的 JS 变量与赋值；合用的卡片要改标题和文案，别留半句旧口径
6. `SCHEDULE.md` 补一段移除原因，避免以后被当成漏配
7. 本地 `build_site.py` 验证 → 只提交源码文件 → push → `gh workflow run update.yml -f bucket=none` → 线上确认该层文字与停更提示条都消失

## 新增一个指标（端到端清单）

抓到了不等于页面有。`latest_bc.json` 里有、`data/bc_series_180d.json` 里也有，页面仍可能一直空着——中间每一跳都要显式加字段，漏一跳就静默缺失、没有任何报错。按顺序改：

1. `update_bc.py`：`SERIES` 加 FRED ID（带 `layer`）+ `read_hints` 补一句怎么读；`write_status()` 的 180d 行加该键，用 `reindex(bc_idx).ffill()`（周频/月频 series 靠 ffill 补齐，否则大片 null）
2. `server.py`：`build_snapshot()` 的 `summary` 加字段（`s("<FRED_ID>")`）
3. `build_site.py`：`build_series()` 三处都要动——`last` 初始字典、逐日 `if br.get("<key>") is not None` 分支、`rows.append({...})`。漏 `rows.append` 是最常见的静默缺失
4. `web/index.html`：卡片右上 `.mini-seg` 加 `<button data-mode="<mode>">`；`renderCharts()` 加对应 `if (cardModes.<card> === '<mode>')` 分支；副标题 `c<n>-sub` 与管道 `p<n>-sub` 补读数
5. 跑 `.venv/bin/python update_bc.py` → `.venv/bin/python build_site.py`，核对 `site/api/series.json` 末行含新键且非 null
6. 验证：`.venv/bin/python -m unittest discover -p 'test_*.py'`；`site/index.html` 必须与 `web/index.html` 逐字节相同（`build_site.py` 是 verbatim copy，diff 不一致说明没重新构建）；本地静态站（`python3 -m http.server <port> --directory site`，用 background 跑）点一遍每个 mode，确认图例序列点数与副标题数字
7. 改动写进 `tasks/todo.md`（计划 checklist → Review → 实测数值）；默认不 commit、不 push，先报改动清单等用户确认

**量纲差很多的两个序列放同一张图 → 双轴**：给 `yAxis` 两个 `type: 'value'`，各自用 `min: (v) => ...` / `max: (v) => ...` 按自身数据定范围，序列上标 `yAxisIndex`。共用一个轴会把小量级那条压成直线，读不出先后顺序。

**没有时间序列的层（横截面快照）**：`renderCharts()` 只拿得到 `SERIES_ROWS`，走 `series.json` 的层照第 3、4 步改即可；横截面数据（每家当前只有一个数）要另开全局 `SNAP`（在 `loadAll()` 里 `SNAP = snap`），分支内读 `SNAP.layers.<key>` 并对缺层做空数组兜底——`renderCharts()` 开头有 `if (!rows.length) return`，`series.json` 空的时候整段分支不会执行，所以兜底必须写在分支内部，否则缺层直接静默不报错。

## 维护与交付

- 用户说"你来决策吧 / 我只要最终结果"之后不要再逐步确认，直接做完并报告结果。
- 改完必须在线上页面复核（`browser_exec` 读 DOM + 截图），不要只看本地构建通过。
- workflow 只有 schedule 和 workflow_dispatch，push 代码不会触发部署。
- 用户要「存起来 / 方便以后看」的分析 → 写单文件 HTML 到 `~/hermes-tmp/<topic>-<date>.html`（自包含、无外链、随系统深浅色、可打印），先渲染截图自查排版再交付。
- 「在浏览器打开」= 用户自己的 Chrome：`open -a "Google Chrome" <path>`。`browser_exec` 的会话用户看不到，用它打开后用户会再要求重开一次。

## Pitfalls

- **Unit mismatch** on RRP vs WALCL → garbage Net Liq  
- **Chinese `亿$` vs `$B` (`十亿$`) scaling from `$T` (`万亿$`)**: multiply `$T` values (`delta_30d_T`, `tga_T`) by `10000` for `亿$` (`10^8`) and by `1000` for `十亿$` (`$B`) — multiplying `$T * 1000` with an `亿$` unit label understates numbers 10×. Always verify rendered DOM strings in a real browser before shipping.
- **Calibrate threshold `markLine`s against recent empirical distribution**: check min/median/max over the trailing 6–12 months before picking a warning line (e.g., `DFII10` vs `SOFR−TGCR`) so older cycle rules don't trigger permanent false alarms or never fire.
- **CI data-commit race on `workflow_dispatch`**: run `set -e` and confirm `git push origin main` succeeded (`ALL_PROXY=socks5h://127.0.0.1:7890` for `git`, `https_proxy=http://127.0.0.1:7890` for `gh`) before triggering `gh workflow run update.yml`, then `git pull --ff-only` after completion — otherwise the workflow commits fresh `latest*.json`/`data/*.json` onto the pre-push tip and rejects your push. 本地已有未推送提交时 push 会被 reject，改用 `git pull --rebase origin main`（`--ff-only` 会失败）再 push。
- **Sequential FRED CSV pulls hang over proxy**: fetch `decolo.github.io/net-liquidity-dashboard/snapshot.json` + `raw.githubusercontent.com/Decolo/net-liquidity-dashboard/main/data/brief_history.jsonl` first (<2s for 80+ days of daily macro history), then supplement with NY Fed JSON APIs using `curl --max-time 8`; parse downloaded files in `execute_code` rather than running `python - << 'EOF'` heredocs in `terminal` right after `curl` (which triggers manual approval prompts mid-turn)
- **FRED CSV 端点 403 会同时打到本机和 GitHub Actions**：一轮里发 50+ 次（批量试 series ID 存不存在 + `update_bc.py` 的 15 个 + 拉全历史 CSV）会让 FRED 返回 403 数小时，`update.py` / `update_bc.py` / `update_h8.py` / `update_cds.py` 全部 exit=1。**2026-12-19 实测：403 不只封本机，GitHub Actions 的 IP 也一样被拒**（`fredgraph.csv?id=WALCL` / `BAMLH0A0HYM2` / `TLAACBW027SBOG` 均 403；带浏览器 UA 反而连接失败、`/data/*.txt` 301），所以别假设 CI 是安全网。探源时小批量试、别带浏览器 UA、别拉全历史 CSV；已经 403 就停手，重试只会延长封禁。后果：daily 桶里所有 FRED 脚本失败 → `latest_*.json` 保留上一次好值（脚本在写盘前就失败，不会写坏）→ 线上新加的字段显示 `—`，直到 FRED 恢复；`STALE_LIMITS_DAYS` 会在超期后亮停更提示条。
- **验收看板必须走 http，不能用 `file://`**：`site/index.html` 要 fetch `./snapshot.json` 和 `./api/*.json`，`open -a "Google Chrome" file://…` 会让页面报「数据加载失败」。用 `python3 -m http.server <port> --directory site`（background 跑）再开 `http://127.0.0.1:<port>/index.html`。
- Claiming “全部最新” from `updated_utc` without each series `as_of` vs source  
- **HTTP 200 不等于数据可用**：第三方源会在非交易时段返回降级 payload（字段全 0、报价缺失、数值是整齐的占位常量），而不是报错。判定可用性要看字段级特征（总量是否为 0、关键字段覆盖率、是否只剩两个固定常量），不要只看状态码；发现降级时宁可不输出，也比输出一个看起来正常的假数字好。
- Jargon multi-panel / English flags as primary UI — use 三问 + 数据日  
- Holdings front-and-center or treating position churn as a pipeline bug  
- Collapsing 拉取日 with `capital.timestamp`  
- Treating ruleaker BTC overlay as equity signal  
- ICI 层已移除：ici.org 整站被 Akamai 拦（403），换 UA 无效；恢复前先找到可用镜像或替代口径，不要重跑旧脚本  
- FINRA Excel path can move  
- SEC 424B/FWP ≠ sized IG deal  
- Longbridge JSON may append upgrade banner  
- After-hours `depth` empty is normal  
- Python 3.9: `Optional[X]` if `X | None` fails  
- 改了 `build_site.py` / `web/index.html` 后 push 不会触发部署（workflow 只有 schedule 和 workflow_dispatch），必须 `gh workflow run update.yml -f bucket=none` 手动跑一次才生效  
- **提交前先查本地改动和 CI 的重叠**：`build_site.py` / `run_jobs.py` 会改写 `latest*.json`、`data/*`、`charts/*.png`，这些归 CI 所有，本地版本通常更旧。提交前跑 `comm -12 <(git status --porcelain | awk '{print $2}' | sort) <(git diff --name-only HEAD origin/main | sort)`，重叠的整批 `git checkout --` 丢掉（CI 那份更新鲜），只提交源码 + CI 还没产出的新层数据；再 `git pull --rebase origin main` 后 push。本地跑 `build_site.py` 往 `data/brief_history.jsonl` 追加的那条记录也属于要丢的一批。  

## Related skills

- `longbridge` — optional holdings; query only  
- `fn-adversarial-review` — challenge “liquidity = price”
- `jin-liquidity-watch` — 讲者周检（Shanghao Jin《市场概述》六桶：价格/预期/管道/仓位/受体/监管）；它的宏观数字取自本 skill 的看板，口径以本 skill 为准
- `market-heat-gauge` — 筹码与期权（gamma 五层剧本、OI 墙、期权关键价位看板运维）；本 skill 的 C-hard 层指向它
- `market-microstructure` — 盘口微观结构（价差/深度/成交/资产定价），与本 skill 的宏观层互补

## References

- `references/opensource-liquidity-tools.md` — repos / when to fork  
- `references/bc-and-holdings-fetch.md` — B/C FRED + Longbridge micro  
- `references/finra-ici-bond-fetch.md` — FINRA/SEC URLs, parse, cron（ICI 已移除，文件内保留原因）  
- `references/rates-and-curve-layer.md` — 利率与曲线层：FRED series 清单、曲线构建与形态判定、怎么读、坑
- `scripts/rates_curve_snapshot.py` — ② 层一键当前读数（水平/15年分位/斜率/3月形态/10Y 三分解）；引用看板数字前先跑它重取
- `references/dashboard-ux-and-freshness.md` — 极简 UI rules + as_of verification  
- `references/cta-quant-liquidity-framework.md` — CTA / vol-target / risk parity 的系统化资金流（判断「机械卖盘还是基本面」）
- `references/macro-sentiment-dashboard.md` — 情绪快拉脚本（VIX/MOVE/VVIX/SKEW/VIX 期限结构）+ 恐慌/ complacent 判读表
- `references/ipo-liquidity-drain-analysis.md` — 2026-05 的 IPO 抽水案例笔记（时点旧、含未兑现的传闻条目，只当方法参考，不要引用其中的日期与数字）
