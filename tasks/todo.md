# Net Liquidity Dashboard — 核心缺口补全

计划文件: ~/.claude/plans/dazzling-wibbling-bubble.md (2026-07-18)

## Checklist

- [x] Phase 1: `jobs.json` + `run_jobs.py` 配置驱动重构
- [x] Phase 2: `update_h8.py` — H.8 商业银行信贷（A 层传导）
- [x] Phase 3: `regime.py` 制度标记 + server/前端集成
- [x] Phase 4: `update_bc.py` 扩展 — 离岸美元融资压力
- [x] Phase 5: `update_buybacks.py` — 企业回购代理
- [x] Phase 6: `update_breadth.py` — 市场宽度
- [x] Phase 7: server 集成 + 端到端验证

## Review (2026-07-18)

### 实施结果

**新增数据模块（4 个脚本，全部验证通过）**
- `update_h8.py`: TLAACBW027SBOG ($25.62T) + BUSLOANS，4w/13w 变化，收缩标记
- `update_buybacks.py`: PKW/SPY 比值（日频）+ S&P 季度回购 CSV（13 季种子数据，需手动追加）
- `update_breadth.py`: 11 个 SPDR 板块 ETF 参与度 + SPY 均线位置 + 大小盘风格
- `update_bc.py` 扩展: 金融/非金融 CP−国库券利差 + 外国官方逆回购池（WLRRAFOIAL）

**制度标记层**
- `regime.py`: 3 组互斥状态（balance_sheet/rates/funding）+ 5 个布尔标记
- 阈值集中在 `THRESHOLDS` 字典，输出含 inputs/thresholds 便于审计
- 注入 `/api/snapshot`，新增 `/api/regime` 端点，前端 tag 行展示

**架构**
- `run_jobs.py` 改为 `jobs.json` 配置驱动，加脚本不再改代码
- `update.py` 增加 regime 输入字段（walcl_chg_30d_B / tga_chg_30d_B / iorb_chg_60d_bp）

### 与计划的偏差（数据源勘误）

| 计划 | 实际 | 原因 |
|------|------|------|
| TEDRATE | DCPF3M−DTB3 | TEDRATE 2022-01 已停更（LIBOR 废止）；金融 CP 利差是现代继任者 |
| CPN3M | DCPN3M | CPN3M 月频，DCPN3M 日频 |
| RRPONFIMAD | WLRRAFOIAL | 原系列 ID 不存在；WLRRAFOIAL 为正确的外国官方逆回购池 |

### 验证记录

- 6 个日频脚本 `run_jobs.py daily` 全部通过
- `/api/health` `/api/snapshot` `/api/regime` `/api/h8` `/api/buybacks` `/api/breadth` 均 200
- 前端浏览器验证：regime 标记行、主表 4 个新行、8 张图表全部渲染
- 当日快照: 净流动性 $5.987T (30d +0.153T)、regime = qe_active/on_hold/easy、
  flags = rrp_near_zero + buyback_proxy_weak、金融 CP 利差 22bp (20d +15bp 走阔，值得关注)

### 遗留事项

- `data/sp500_buybacks_quarterly.csv` 需每季手动追加（S&P DJI 新闻稿，季末后 2-3 周）
- 2025-Q2 之后的回购数据待补
- debt_ceiling_watch 是启发式（TGA 30d 降幅 >$100B），确认仍需人工
- 真实 XCCY basis、期权 gamma、CTA 仓位仍无免费源（已在 excluded 列表声明）

---

# 美元水位计 — Pages 日更站 + Agent 整合（2026-07-24 plan 已批准）

计划文件: ~/.claude/plans/unified-drifting-hollerith.md

## Checklist

- [x] A: G1 隐私闸门（.gitignore）+ big-bang commit + 迁移 Decolo + 开 Pages
      （顺带修复：本地是浅克隆 → unshallow；merge upstream 12 个 cron 数据提交）
- [x] B1: `voice.py` 白话映射 + TestRating（TDD）— 9 评级用例钉死 rrp_near_zero 仅信息展示
- [x] B2: `build_site.py` 站点构建 + 36 测试全绿（含序列化泄漏扫描）
- [x] B3: 双模式改造（/api/health 探测取代 hostname 判断）+ 浏览器双模式验证
- [x] C: workflow 上线，dispatch 双 job 全绿（1m17s），Pages 200，brief.json 在线
- [x] D: part1 完成并推送（46 测试全绿，线上 brief 实测成功）
- [x] E2E: skill 端到端跑一次

## 完成记录（E2E，2026-07-24）

- `python3 compute.py --mode part1` 线上 brief.json 拉取成功（schema_version=1，rating=green，as_of=2026-07-23）
- `python3 compute.py --mode full` TIER 0 正常渲染中文宏观层，站点来源标注为 decolo.github.io/net-liquidity-dashboard
- `python3 compute.py --mode weekly` JSON 有效，7 日 sparkline 与环比正常
- 按 skill.md「报告呈现契约」输出三层白话报告：宏观层直接引用 brief.json headline/regime 标签未改写
- 观察到关键现象：宏观 🟢 充裕 vs 微观多 🔴（IWM 脆弱、Amihud 上升趋势、量能异常低），BLUF 按规则评为 🔴 紧张并说明宏观对冲理由

## 决策记录（本轮）

- 站点纯中文白话；微观（Longbridge）不上日更站，留 agent 实时消费
- 仓库迁移：ruleaker → Decolo（原账号无写权限，新建仓库推送历史；旧仓库保留为 upstream 远端）
- 评级规则：🔴 funding=stress 或 vol_elevated；🟡 qt_active 或 hiking 或
  {credit_tightening, h8_loans_contracting, debt_ceiling_watch}；**rrp_near_zero 仅信息展示**
  （结构性常态，否则永久黄灯）
- brief.json 为两仓库契约（schema v1），模板生成无 LLM
- 隐私：latest_holdings_liq.json 从未被 commit（已核实 git ls-files），.gitignore 防未来

---

# 美元水位计 v2 — ECharts 趋势图解版升级（2026-12-03 用户已确认原型）

原型验证文件: `/Users/decolo/hermes-tmp/liquidity-dashboard-v2.html`

## Checklist

- [x] Slice 1: 数据源补齐 — `update.py` 新增 EFFR + 纽约联储 SRF 急诊回购并输出 `data/a_series_180d.json`；`update_bc.py` 新增 `^MOVE` 并输出 `data/bc_series_180d.json`（均容错降级，单源故障不中断构建）
- [x] Slice 2: 站点与 API 序列契约（TDD）— `test_build_site.py` 先写 `TestSeriesArtifact` 测试 → `build_site.py` 生成 `site/api/series.json`（兼容 `brief_history.jsonl` 回退，保持 `api/brief.json` v1 不变）→ `server.py` 暴露 `/api/brief` 与 `/api/series`
- [x] Slice 3: 前端 `web/index.html` 升级 — 替换为动态驱动的 ECharts 4 图趋势看板（双模式兼容 GitHub Pages 与本地 `:8765`，零硬编码数字，保留慢变量抽屉与本地可选持仓区）
- [x] Slice 4: 文档同步与端到端验证 — 更新 `README.md`，跑通全量单测与本地静态页浏览器渲染检查，提交推送到 `origin/main` 并触发 GitHub Actions 部署验证线上页面

## Review (2026-12-03)

- 37 个单元测试全绿（含新增 `TestSeriesArtifact` 序列泄漏与构建产物断言，`api/brief.json` v1 契约完全向后兼容）
- 静态构建产物 `site/` 经本地 HTTP + 真实浏览器实测：4 张 ECharts 画布与 95 天序列正常渲染，单位换算（万亿 → 亿，430 亿$ / TGA 9020 亿$）核验无误
- 双模式兼容：GitHub Pages 静态模式与本地 `python server.py`（`:8765`）共享同一份 `web/index.html`
- 第二轮方法论升级（同日）：补入 3 个盲点指标且零扩卡片——① `WRESBAL` 商业银行准备金 `2.80T` 缺水红线、② `SOFR − TGCR`（`TGCRRATE`）大行通道过路费 `+4/+6bp` 考核堵车线、③ `DFII10` 10年美债实际利率 `2.5%/3.0%` 估值重力线；同步沉淀至 `us-macro-liquidity-dashboard` skill 与线上看板。

---

# 广度卡升级 Step 1 — 补大小盘确认（2026-12-09 用户确认「按照你的建议改」）

## Checklist

- [x] Slice 1: `update_breadth.py` — 增加 RSP/IWM 对 SPY 的 20/60/120 交易日比值变化 + `breadth_quality` regime，写入 `latest_breadth.json`
- [x] Slice 2: `demo/build_demo.py` 第 5 卡 — hero 标明「11 板块（大板块 regime）」，metrics 增加「等权/大盘 6M」「小盘/大盘 6M」，状态改为「分化」
- [x] Slice 3: 重新生成 `demo/five-indicator-regime.html`，chrome-cdp 截图验证第 5 卡
- [x] Slice 4: 同步 `SCHEDULE.md` 中关于广度指标的描述
- [ ] 暂缓（Step 2）: S&P 500 成分股 >200 日线比例作为 headline

## Review (2026-12-09)

**数据（2026-12-09）**
- 11 板块：9/11 站上 50 日线（81.8%），5 涨 5 跌
- 等权/大盘 6 个月：+7.66%；小盘/大盘 6 个月：-5.02%；regime = mixed
- 标记：`breadth_strong_ge_80pct`、`spy_below_200d`、`breadth_mixed_6m`、`small_caps_lagging_vs_equal_weight_ge_5pct_6m`

**卡片变化**
- hero 数字保留 11 板块占比，标签明确为「大板块 regime」，不再冒充全市场广度
- 新增两行：等权/大盘、小盘/大盘；状态由「中性偏弱」改为「分化」；来源日期动态取 `as_of`
- summary 与 lights 同步改为「广度分化」

**健壮性修复**
- yfinance 批量下载部分失败（首次运行 8/16 只失败）时，逐只重试最多 3 次
- 重试后仍缺失则报错退出，**不覆盖上一份快照**（首次失败曾写出 null 字段）

**验证**
- `python -m unittest -q`：37 个测试全过
- 重新生成 HTML 并用 chrome-cdp 实测第 5 卡与 summary，布局正常

---

# 五指标 Demo 上线 GitHub Pages（2026-12-13 用户确认 implement）

## Checklist

- [x] 动态化 demo 卡 1–4 的数据日期（不再写死）
- [x] CI：`build_site.py` 之后构建 demo 并复制到 `site/five-indicator-regime.html`
- [x] 主看板加「五指标版」入口；demo 页加「返回主看板」
- [x] demo 构建脚本纳入 git；生成的 HTML 加入 `.gitignore`
- [x] 本地构建 + chrome-cdp 验证入口/返回链接
- [x] 提交并推送，等 Actions 部署后验证线上 URL

## Review (2026-12-13)

- 线上地址：`https://decolo.github.io/net-liquidity-dashboard/five-indicator-regime.html`，HTTP 200
- Actions run `49055261044`：update 5m9s + deploy 9s，五指标 demo 构建步骤成功
- 主看板顶部「五指标版」入口、demo 页「返回主看板」均实测可跳转
- 日期已改为动态：线上卡 1 = 2026-12-11、卡 3 = 2026-12-10、卡 5 = 2026-12-11
- 广度数据随 CI 更新：2026-12-11 为 27.3%（3/11 板块 >50dMA）；等权/大盘 6M +5.7%，小盘/大盘 6M -7.3%

---

# 盈利层 · 目的地（2026-12-14 计划已批准）

计划文件: `~/.claude/plans/unified-exploring-hartmanis.md`

## Checklist

- [x] `update_earnings.py`：LSEG（方向 + 修正广度）+ FactSet（净利率 + 指引）周报解析、历史 CSV、单源降级
- [x] `test_earnings.py`：解析 / 日期锚点 / 3M6M / 平滑 / 状态规则 / 合并保留旧块
- [x] 首次回填 26 期，生成 `latest_earnings.json`
- [x] demo 加「盈利层」全宽区块（方向 / 广度 / 质量三 tile）
- [x] `jobs.json` weekly + workflow step + `server.py` / `build_site.py` 注册
- [x] 本地验证：单测全绿、构建、chrome-cdp 截图、`/api/earnings`
- [x] 提交推送、dispatch workflow、线上验证

## Review (2026-12-14)

**数据（2026-12-11，LSEG issue 881 / FactSet）**
- 方向：前瞻 4Q EPS $408.13，3M +7.04%，6M +15.93%，Forward P/E 17.3 → 上修
- 广度：本周 427 上 / 351 下，ratio 1.22；4 周合计 1.87 → 边际转弱
- 质量：Q4 净利率 15.0%（上季 15.1%，同比 13.3%，5 年均 12.6%）；指引 57 正 / 53 负 → 持平
- 综合：边际走弱（方向 2 + 广度 1 + 质量 1 = 4/6）

**实现**
- `update_earnings.py`：LSEG + FactSet 周报 PDF 解析，`--backfill 26` 回填 27 期
- `latest_earnings.json` + `data/lseg_earnings_history.csv` + `data/factset_earnings_history.csv`
- demo 卡片行下方新增「盈利层 · 目的地」三 tile；820px 塌成单列
- `jobs.json` weekly + workflow step（schedule / dispatch=all）+ `server.py` / `build_site.py` 注册
- 63 个单测全绿（新增 26 个）

**部署**
- 线上：`https://decolo.github.io/net-liquidity-dashboard/five-indicator-regime.html`，HTTP 200
- Actions run `49137940217`：weekly 步骤成功，update + deploy 全绿
- 线上页面实测：三 tile、日期 2026-12-11、来源行、返回主看板正常

**与计划的偏差**
- 广度 hero 用「本周 1.22」而不是「4 周均值 1.87」：4 周均值会掩盖本周从 1.81 掉到 1.22 的转弱；4 周合计仍作为对照显示。
- 删除未用的 `smooth()`，改用 pooled ratio（4 周上/下家数合计）。

**风险**
- 免费 PDF 版式漂移：`--debug-text` / `--from-file` 可诊断；单源失败保留旧块。
- LSEG 期号发现：锚点 + 周序推算 + 解析验证；失败时方向有 FactSet 代理兜底。
- 周更数据不会冒充日更：每 tile 自己的 `as_of`，`updated_utc` 只在新数据时前进。

---

# 三层模型重排 demo 页（2026-12-14 计划已批准）

计划文件: `~/.claude/plans/unified-exploring-hartmanis.md`

## Checklist

- [x] `layer_section` 纯函数 + `LAYER_META`（标题 / 说明 / horizon）
- [x] 盈利层复用 `card()`：`earnings_cards` 替换 `earnings_section`，`card()` 去掉编号、转义 read/source
- [x] `verdict_rows` 三行摘要 + `build_layers` 按 01/02/03 拼装
- [x] 模板占位符合并为 `<!--LAYERS-->`（删 `<!--CARDS-->` / `<!--EARNINGS-->`）
- [x] CSS：层头 / 三层网格 / 2 列层 / 摘要 verdicts / 层色 token；删死样式
- [x] 测试：earnings_cards、verdict_rows、layer_section、build_layers 顺序、模板占位符
- [x] 本地构建 + chrome-cdp 截图 1440 / 900 / 560，深浅色
- [x] 提交推送、workflow 构建、线上验证

## Review (2026-12-14)

**页面结构**
- 顶部 SUMMARY 改为三层 verdict：盈利·目的地 / 流动性·潮汐 / 仓位·风速，各带状态 pill + 一句话；五颗散灯与长段落删除
- 正文三层：LAYER 01 盈利（方向 / 修正广度 / 盈利质量）→ LAYER 02 流动性（央行 / 美元 / 信用）→ LAYER 03 仓位（仓位与 OI / 市场广度）
- 每层带 accent 竖条、`LAYER 0N`、一句层说明、horizon pill（10–20 年 / 几个月 / 几天–几周）
- 标题改为「三层模型 REGIME 看板」；文件名与 URL 不变

**实现**
- `layer_section` + `LAYER_META`、`verdict_rows`、`build_layers` 三个纯函数；模板占位符合并为 `<!--LAYERS-->`
- 盈利层复用 `card()`（删除 `_earn_tile` / `earnings_section`）；`card()` 去掉编号、转义 read/source
- 修正广度卡新增 revision-ratio sparkline（读 `data/lseg_earnings_history.csv`）
- 层 accent 用独立 `--layer1/2/3` token，不复用状态色；`.card-foot .src.warn/.bad` 保留滞后高亮
- 响应式：3 列 → ≤840px 2 列 → ≤600px 1 列；第三层默认 2 列

**验证**
- `.venv/bin/python -m unittest discover -p 'test_*.py'`：68 个全绿（新增 5 个：verdict_rows ×2、layer_section、build_layers 顺序、模板占位符）
- 本地 chrome-cdp 截图 1440 / 900 / 560，深色 + 浅色：三层顺序、第三层两列、摘要三行、盈利三卡正常
- CI run `49140511635`：completed / success（weekly、build site、demo、deploy 全过）
- 线上 `https://decolo.github.io/net-liquidity-dashboard/five-indicator-regime.html`：HTTP 200，39,798 bytes；LAYER 01 < 02 < 03、3 行 verdict、8 张卡、`$408.13` / `15.0%` / LSEG & FactSet 日期齐全、无占位符残留

**与计划的偏差**
- 3→2 列断点从 900px 调到 840px：900px 截图发现 3 张卡的第二行只剩一张（孤儿卡），改为 840 后 900px 仍是 3 列
- 摘要层名从「LAYER 01 · 盈利 · 目的地」改为「LAYER 01 **盈利 · 目的地**」，去掉重复中点

**备注**
- 首次线上复核时本机代理/DNS 故障（curl 000、gh unexpected EOF）；2026-12-15 网络恢复后复核通过

---

# 第 3 站加 IG 保费 + 期限溢价（2026-12-16 计划已批准）

背景：Jin 的「长期水价」镜头里，信用分层（IG 先走 vs HY 后走）和期限溢价是主看板缺的两块。
IG OAS 数据其实已抓（`update_bc.py` 有 BAMLC0A0CM，`latest_bc.json` / `bc_series_180d.json` 都有 `ig`），
只是 `build_series()` 没往 series.json 传、页面没画。期限溢价需新抓 FRED THREEFYTP10。

## Checklist

- [x] `update_bc.py`：SERIES 加 `THREEFYTP10`（layer `B-term-premium`）+ read_hints + 180d 行加 `tp10`
- [x] `server.py`：`build_snapshot()` summary 加 `term_premium`
- [x] `build_site.py`：`build_series()` 透传 `ig` / `tp10` 到 series.json rows
- [x] `web/index.html`：第 3 站切换按钮加「好公司保费」(data-mode="ig")；副标题加期限溢价
- [x] `web/index.html`：`renderCharts()` 加 `cardModes.credit === 'ig'` 分支（IG 左轴 / HY 右轴）
- [x] 跑 `update_bc.py` + `build_site.py`，确认 ig/tp10 落盘
- [x] 浏览器验证三个模式切换 + 副标题数值

## 数据源实测（2026-12-16）

| 指标 | 源 | 状态 |
|------|-----|------|
| 期限溢价 | FRED `THREEFYTP10`（Kim-Wright 口径） | ✓ 免 key，9632 行，最新 2026-12-04（滞后约 1 周） |
| IG OAS | FRED `BAMLC0A0CM` | ✓ 已在抓，12-14 = 1.01 |
| swap spread | FRED `DSWP10` | ✗ 2016-10-28 停更；CME 结算页 403 封 IP |
| ACM 期限溢价 | NY Fed | ✗ 页面 302→404，API 400；用 THREEFYTP10 替代 |
| OAT-Bund 日频 | ECB FM 数据流 | ✗ 7 维 series key 未试通；FRED 月频可用 |

## Review (2026-12-16)

**改动**
- `update_bc.py`：SERIES 加 `THREEFYTP10`（layer `B-term-premium`）+ read_hints；`bc_series_180d.json` 行加 `tp10`
- `server.py`：`build_snapshot()` summary 加 `term_premium`
- `build_site.py`：`build_series()` 透传 `ig` / `tp10`（原来 ig 抓了但没往 series.json 传）
- `web/index.html`：第 3 站按钮 2 个 → 3 个（违约保费 / 好公司保费 / 10年真利息）；新增 `ig` 分支（IG 左轴 + HY 右轴双轴）；`c3-sub` / `p3-sub` 加 IG 与期限溢价

**实测数值（2026-12-15/16）**
- IG OAS 1.01% · HY 3.85% · 期限溢价 0.9048%（FRED 12-04，滞后约 1 周）· 真息 2.79% · MOVE 92.16
- `data/bc_series_180d.json`：ig 180/180 非空、tp10 180/180 非空
- `site/api/series.json` 末行：`{'d':'2026-12-15','hy':3.85,'ig':1.01,'real10y':2.79,'tp10':0.9048,'move':92.16,'vix':24.61}`

**验证**
- `.venv/bin/python -m unittest discover -p 'test_*.py'`：68 个全绿
- `site/index.html` 与 `web/index.html` 逐字节相同（build_site 是 verbatim copy）
- 本地 `python3 -m http.server` 起站，浏览器实测：三个按钮齐全；`ig` 模式两条序列各 180 点；`real` / `hy` 模式未受影响（MOVE 132 点，因 Yahoo 只给 6mo）
- 截图确认 ig 模式双轴渲染正常（左 0.6–1.6% / 右 2.3–4.8%）

**备注**
- 期限溢价用 Kim-Wright 口径（THREEFYTP10），NY Fed ACM 页面 302→404、markets API 400，无免费端点
- swap spread 无免费源（DSWP10 停更 2016、CME 结算页 403），未接入
- 未 commit、未 push：等确认后再提交

---

# update_cds.py 接入日常 + 本机 FRED 限流（2026-12-16）

## Checklist

- [x] `jobs.json` daily 桶加 `update_cds.py`
- [x] `requirements.txt` 加 `scipy>=1.10`（脚本 `from scipy.stats import norm`，CI 没装会 ImportError → 静默失败）
- [x] 跑一次 `update_cds.py` 验证能出数（旧版备份 `/tmp/latest_cds.backup-20261216.json`）
- [ ] 是否把 cds 层接进页面（`server.py` JSON_FILES → `build_site.py` 透传 → `web/index.html` 渲染）—— 待用户拍板
- [ ] 是否 commit / push —— 待用户拍板

## Review (2026-12-16)

**CDS 代理实测（2026-12-15 17:29 UTC，Merton 模型 + 2026-07 校准）**

| 代码 | 7月 CDS | 现在 CDS | 变化 | 杠杆% |
|------|---------|----------|------|-------|
| ORCL | 192.5 | 202.7 | +10 | 31.4 |
| NVDA | 12.1 | 40.4 | +28 | 0.4 |
| META | 105.4 | 61.1 | -44 | 5.4 |
| AMZN | 74.1 | 44.2 | -30 | 5.3 |
| MSFT | 52.6 | 24.0 | -29 | 1.8 |
| AAPL | 18.6 | 6.7 | -12 | 1.7 |
| GOOGL | 46.6 | 42.6 | -4 | 3.7 |

大科技均值 60.2bp，剔除 ORCL 36.5bp。新增 flag `orcl_cds_ge_200bp`。

**局限**：不是市场报价（Merton + DD→CDS 经验映射，校准锚在 ORCL/MSFT 三个参考点，绝对值自指）；名单没有 neocloud；校准仍是 2026-07 那套。

**事故：本机 FRED 限流**

跑 `run_jobs.py daily` 时 `update.py` / `update_bc.py` / `update_h8.py` / `update_cds.py` 四个 exit=1，
报 `403 Client Error: Forbidden for url: fredgraph.csv`。原因：同一会话里为了探「长期水价有没有免费源」，
对 FRED 连发约 50–60 次（批量试 series ID + `update_bc.py` 的 15 个 + 拉全历史 CSV），其中一批还带了浏览器 UA。
23:31 复测仍 403。

- 数据文件未损坏：`latest_bc.json`（含 THREEFYTP10）、`latest_cds.json`（12-15 17:29）、`site/` 全部完好，脚本在写盘前就失败
- CI 从 GitHub IP 跑，不受影响，线上照常日更
- 已停手不再重试，重试只会延长封禁

**规则**：探源时小批量试、不带浏览器 UA、不拉全历史 CSV；已 403 就停手。

---

## 计划：流动性 skill 整合 → 页面整合（2026-12-20，待批准）

范围：6 个流动性相关 skill（宏观水位 / 微观结构 / 讲者周检 / 筹码方法 / 期权看板 / 元层）。
纪律：删或搬之前先 `cp -r` 到 `~/hermes-tmp/<name>-backup-2026-12-20/`；结构性变更（删目录、实体转软链）先确认。

### Phase 1 — skill 整合

- [x] P1 收编无版本保护的 skill 到真源 repo
  - `us-macro-liquidity-dashboard`（404 行）→ `~/Github/net-liquidity-dashboard/skills/`（repo 现无 skills/）
  - `options-key-levels-dashboard`（112 行）→ `~/Github/options-key-levels/skills/`
  - `~/Github/jin-liquidity-watch` 不是 git 仓库 → git init + push
  - 三处实体改软链，逐个用 skill_view 验证能加载
- [x] P2 合并期权/筹码重复（3 处讲同一件事）
  - 主体保留 `market-heat-gauge`（方法论 + 脚本）
  - `options-key-levels-dashboard` 的看板运维内容 → 并入 `market-heat-gauge/references/options-key-levels-ops.md`
  - `us-macro` 里的 gamma 段落 → 删，只留指针
  - 修断链：market-heat-gauge 引用了不存在的 `semiconductor-investment-frameworks`
- [x] P3 清 `us-macro` 的中国宏观残留（与「只看美股」冲突）
  - `nbs-macro-confirmation-electronic-materials.md`（5 处国家统计局）→ 删
  - `macro-risk-assessment-checklist.md`（社融）、`macro-sentiment-dashboard.md`（NBS）→ 逐条判，删或改
- [x] P4 收敛重复口径：VIX 滞后/源坑只留 `us-macro` 一处，jin 与 us-liquidity-monitor 留指针
- [x] P5 双向引用：us-macro ↔ jin-liquidity-watch ↔ market-heat-gauge 各加 Related 段
- [x] P6 验证：6 个 skill 全部 skill_view 可加载、无断链、各 repo `git status` 干净并 push

### Phase 2 — 页面整合（Phase 1 完成后）

- [x] 以 Druckenmiller 三层为骨架做一页总入口（盈利 / 流动性 2a–2d / 仓位）
- [x] `five-indicator-regime.html` 接实时数据（现冻结在 2026-12-11）
- [x] 入口收敛成一个 + 底部术语表

### Review

**Phase 1 — skill 整合（完成，2026-12-20）**

| 对象 | 结果 |
|------|------|
| `market-heat-gauge` | 并入期权看板运维 2 个 reference，修断链，加 Related；新建私有 repo `Decolo/market-heat-gauge`（`305e0a4`） |
| `jin-liquidity-watch` | git init + 首次入库 + 私有 repo `Decolo/jin-liquidity-watch`（`9426bd7`）；20 个单测通过 |
| `us-macro-liquidity-dashboard` | 搬进本 repo `skills/`，Hermes 侧改软链；删 2 个 A 股/中国向 reference；加 VIX 权威口径表；`2cf1d5a` |
| `options-key-levels-dashboard` | 实体删除，内容并入 market-heat-gauge；4 处入边引用已改 |
| 保留独立 | `us-liquidity-monitor`（盘口微观）、`us-equity-analysis-layers`（元层） |

备份：`~/hermes-tmp/skills-backup-2026-12-20/`。

**Phase 2 — 页面整合（完成，2026-12-20）**

- `demo/build_three_layer.py` 生成三层总览页：盈利 / 流动性（2a 监管 → 2b 水量 → 2c 隔夜价 → 2d 市场定价）/ 仓位 + 受体（AI 巨头 CDS）+ 判读规则 + 术语表
- 旧 `build_demo.py` 删除原因：DTWEXBGS 被 FRED 403 跳过后直接 KeyError，页面冻结在 2026-12-13；新脚本全部走安全 get，缺序列显示「—」
- CI 改为直接写 `site/three-layer.html`；主看板入口按钮改为「三层总览」；提交 `10e7ded`

**未做 / 遗留**

- `us-equity-analysis-layers` 仍是 Hermes 私有实体，无 git 保护
- `us-macro` 的 `ipo-liquidity-drain-analysis.md` 是 2026-05 的时点案例，含未兑现传闻条目；已在 References 标注「只当方法参考」，未删
- HY/IG OAS、期限溢价、广义美元仍无免费替代源，FRED 403 时线上显示「—」

---
## A 层 FRED 备用源（2026-12-21）

FRED 12-19 起 403（本机 + CI 同样），A 层停在 12/17，B/C 靠备用源还在更。

计划：
- [x] 探源验证：Fed H.4.1 zip / PRates zip / Treasury DTS / NY Fed rates + ON RRP 全部 200
- [x] `fallback_sources.py`：A 层 8 个序列（WALCL/WRESBAL/WTREGEN/RRPONTSYD/SOFR/EFFR/TGCRRATE/IORB）+ `used()` 记录
- [x] `test_fallback_sources.py`：TGA 7 日均值、RRP 仅隔夜且按日求和、SDMX 解析（3 测，离线）
- [x] `update.py`：`fetch_fred` 失败即退备用源；`latest.json` 增加 `fallback_series`
- [x] 本地实跑（FRED 仍 403）：fallback 全通，net 5.90 / walcl 6.75 / tga 0.85 / wresbal 2.996 与 FRED 旧值逐项吻合
- [ ] 提交代码 → push → `gh workflow run update.yml -f bucket=none` → 线上 snapshot 复核

Review：
- 口径对齐实测：TGA 7 日均值取周三 849,676 $M = FRED WTREGEN 0.85T；WRESBAL 取周均值（`RESH4R_XAW_N.WW`）2,995,713 与 FRED 2.996T 一致；WALCL 6,749,679 一致
- 未覆盖：H.8（编码式 SERIES_NAME 未映射）、HY/IG OAS、期限溢价、GDP
- RRP 备用源只回溯 500 次操作 ≈ 2 年（FRED 恢复后主路径不缺历史）

---

## 改名记录（2026-12-20）

两个 skill 名字太像（`us-macro-liquidity-dashboard` vs `us-liquidity-monitor`），按层改名：

| 旧名 | 新名 | 层 |
|------|------|-----|
| `us-macro-liquidity-dashboard` | `macro-liquidity` | 宏观：水位 / 隔夜价 / 信用 |
| `us-liquidity-monitor` | `market-microstructure` | 微观：盘口价差 / 深度 / 成交 |

- 仓库目录名不变（`~/Github/us-liquidity-monitor`），只改 skill 目录与 frontmatter `name`
- 三处软链（`~/.hermes/skills/finance`、`~/.agents/skills`、`~/.claude/skills`）已重建并验证可达
- 入边引用已同步：skills-registry-management、educational-kb-frameworks、investment-research、
  longbridge-cli、us-equity-analysis-layers、fieldtheory-ft、jin-liquidity-watch、market-heat-gauge
- `csp-capex-monitor` 里提到的是**仓库**（`compute.py` / sibling repo），不是 skill 名，未改
