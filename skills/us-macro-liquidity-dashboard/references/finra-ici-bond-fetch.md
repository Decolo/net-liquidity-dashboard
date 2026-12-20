# FINRA / SEC debt-form feeds (non-daily B)

Implemented under `~/Github/net-liquidity-dashboard`（不是 `~/net-liquidity-dashboard`，旧路径不存在）。User treats these as **enhancements**, not daily A-layer plumbing.

## Commands

```bash
cd ~/Github/net-liquidity-dashboard && source .venv/bin/activate
python update_finra_margin.py      # monthly
python update_bond_issuance.py     # daily poll OK; event layer
python update_bond_issuance.py --days 120
python run_jobs.py monthly|daily
```

Outputs: `latest_finra_margin.json`, `latest_bond_issuance.json`
History CSVs: `data/finra_margin_history.csv`, `data/bond_filings_recent.csv`
Deps: `openpyxl`, `xlrd` (in requirements.txt)

---

## FINRA margin debt (monthly)

| Item | Detail |
|------|--------|
| What | Aggregate customer **debit balances** in securities margin accounts ($ millions) |
| Official page | https://www.finra.org/rules-guidance/key-topics/margin-accounts/margin-statistics |
| Excel | `https://www.finra.org/sites/default/files/2021-03/margin-statistics.xlsx` (path can move) |
| API/feed | **None** — FINRA states no data feeds outside webpage/Excel |
| Lag | Often published ~3rd week after month-end → cron ~25th recheck |
| Read | `margin_debt_t`, `mom_change_mn`, `yoy_change_mn` |

**Teach-back:** "how much the whole US retail/institutional brokerage book borrowed to buy securities" — not your account.

---

## SEC hyperscaler debt-form proxy (event)

| Item | Detail |
|------|--------|
| Source | `https://data.sec.gov/submissions/CIK##########.json` |
| User-Agent | Required descriptive UA (script sets one) |
| Forms tracked | `424B2`, `424B3`, `424B5`, `FWP`, `S-3ASR`, `S-3` |
| Issuers | AMZN, GOOGL, META, MSFT, ORCL, AAPL, NVDA (edit list in script) |
| Not | Deal size, coupon, or complete IG calendar — only "capital markets doc activity" |

**Pitfall:** Many FWP/424B are routine shelf takedowns; do not auto-label "$Xbn AI bond deal" without reading the filing.

Sleep ~0.25s between CIKs to be polite to SEC.

---

## ICI fund / ETF flows — 已移除

ici.org 整站被 Akamai 拦（403 Access Denied，换浏览器 UA 也无效），`update_ici_flows.py` 从 2026-07 起每周静默失败（job 步带 `continue-on-error`，流水线仍报 success）。用户确认不需要该层，已从 `jobs.json` / workflow / `server.py` / `build_site.py` / 页面整体删除。

要恢复先找到可访问的镜像或替代口径（如 ETF 净流入），不要直接重跑旧脚本——原 URL 仍是 403。

---

## Cost / priority (session conclusion)

| Feed | Impl cost | Daily observe? |
|------|-----------|----------------|
| FINRA | Low (xlsx) | No — monthly |
| SEC debt forms | Medium (metadata only) | Poll OK; interpret as events |

---

## What remains manual

- Buybacks, TIC foreign flows
- True bond **calendar with notional** (Bloomberg/IFR or hand template `tech-ai-capex-debt`)
- Market-wide gamma / CTA
