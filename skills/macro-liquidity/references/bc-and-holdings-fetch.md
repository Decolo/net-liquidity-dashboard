# B/C auto slice + holdings micro (session-hardened)

## Commands

```bash
cd ~/net-liquidity-dashboard && source .venv/bin/activate
python update_bc.py
python holdings_liquidity_snapshot.py
python holdings_liquidity_snapshot.py --no-flow
python holdings_liquidity_snapshot.py --symbols SNDK.US,LRCX.US,AMAT.US
```

## What is NOT in update_bc / holdings snapshot

| Need | Where now |
|------|-----------|
| ICI fund/ETF flows | **`update_ici_flows.py`** (weekly) — see `references/finra-ici-bond-fetch.md` |
| FINRA margin debt | **`update_finra_margin.py`** (monthly) |
| Hyperscaler SEC debt forms | **`update_bond_issuance.py`** (event proxy, not size calendar) |
| Aggregate buybacks | Still manual / quarterly |
| TIC foreign flows | Still monthly manual |
| True IG calendar w/ notionals | Terminal or hand template `tech-ai-capex-debt` |
| Dealer gamma / CTA | Commercial or heavy model |

## Longbridge vs FRED

| Tool | Use |
|------|-----|
| FRED CSV | A system + B credit/FX + VIX |
| longbridge | Account margin; **per-holding** depth/capital/options; news/filings clues |
| longbridge finance-calendar | Events — **not** IG issuance database |

## JSON fields worth reading

**latest_bc.json:** `series.*.value`, `chg_5d`/`chg_20d`, `heuristic_flags`, `coverage.excluded`

**latest_holdings_liq.json:** per symbol `depth.spread_bps`, `capital.net.total`, `option_volume.put_call_ratio`, `flags`

## Teach-back (user 小白)

- CapNet = platform large+med+small in − out that day (proxy)  
- P/C = put vol / call vol (options heat, not “who owns stock”)  
- Spread bp = how expensive to cross the book (needs open market L2)

## User stance on holdings

持仓会变 — do **not** treat a changing position list as a pipeline bug.  
Web: Holdings **collapsed / optional**. Daily core = A + FRED B/C only.  
Always separate `updated_utc` (pull) from `capital.timestamp` (session funds).
