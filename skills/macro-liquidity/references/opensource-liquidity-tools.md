# Open-source / free US liquidity tools (survey)

Prefer fork/adapt over greenfield for A-layer Net Liquidity.

## Primary fork candidate

| Project | Why | Gaps vs full A/B/C map |
|---------|-----|------------------------|
| [ruleaker/net-liquidity-dashboard](https://github.com/ruleaker/net-liquidity-dashboard) | MIT; FRED CSV no key; units fixed; charts + `latest.json`; GH Actions | No SOFR−IORB by default (local patch adds); no B/C |
| Local path | `~/net-liquidity-dashboard` | Extended `update.py` may differ from upstream |

## Broader score dashboards (research toy)

| Project | Why | Caution |
|---------|-----|---------|
| [YSKM523/macro-liquidity](https://github.com/YSKM523/macro-liquidity) | CN UI; Net Liq + multi-factor score; SOFR−IORB, HY, curve; CF Worker | Author: weak signal, not oracle; do not ship “仓位旋钮” as live trading |

## Indexes & scripts

| Resource | Role |
|----------|------|
| [ruleaker/awesome-macro-liquidity](https://github.com/ruleaker/awesome-macro-liquidity) | Data sources, thinkers, tools list |
| [dharmatech/net-liquidity.ps1](https://github.com/dharmatech/net-liquidity.ps1) | PowerShell Net Liq; FiscalData TGA sample |
| TradingView | `WALCL - WTREGEN - RRPONTSYD` zero-code A chart |

## Hosted (no code)

- streetstats.finance liquidity / Fed balance sheet pages  
- condoredge Fed Net Liquidity card  
- FRED graph builder; NY Fed Markets Data Hub (SOFR, RRP ops)

## Coverage vs user A/B/C map

| Layer | OSS coverage |
|-------|----------------|
| A Net Liq | Strong (ruleaker family) |
| A SOFR−IORB | Partial (YSKM523; local ruleaker patch) |
| B buybacks / ETF / tech bonds / yen carry | Almost none as one product |
| C gamma / CTA | Almost none |

**Build policy:** fork A base → add price series → only then hand-wire B/C proxies user cares about.
