# IPO Window & Liquidity Drain Analysis

Session-dated notes on how large AI/tech IPOs drain liquidity from existing secondary-market positions, and how to factor this into portfolio timing.

## Case Study: May–June 2026 Window

| IPO | Symbol | Listing Date | IPO Price | Mkt Cap at Open | Revenue (LTM) | P/S |
|-----|--------|-------------|-----------|-----------------|---------------|-----|
| Cerebras | CBRS | 2026-05-14 | ~$185 | $40B+ | $78.7M (2023) | ~500x |
| CoreWeave | 待定 | 待定 | 待定 | $30–50B (est) | 待定 | 待定 |
| Anthropic | 待定 | 6月? (rumored) | 待定 | $50–80B (est) | 待定 | 待定 |

### Cerebras ($CBRS) — 已上市

**What it is:** Wafer-scale AI chip startup. One giant chip instead of many GPUs connected by NVLink. Revenue $78.7M (2023), net loss $127M. IPO at ~$185, market cap $40B+.

**Valuation absurdity:** 500x+ P/S. Pure narrative bet that wafer-scale computing breaks NVIDIA's monopoly.

**Liquidity impact:**
- Growth funds must sell existing AI positions (NVDA, CRDO, TSEM, MU) to fund CBRS allocation
- CBRS opened flat ($185) — no pop means institutions got full allocation, not retail FOMO
- First-day flat = more supply pressure in days 2–5 as funds rebalance

### Anthropic — 待定（消息未确认）

**What it is:** #2 AI lab behind OpenAI. Claude models compete directly with ChatGPT.

**Rumored timeline:** 6月 2026, but no SEC S-1 filing visible as of 2026-05-14.

**Liquidity impact if it happens:**
- $50–80B valuation would be the largest AI IPO ever
- Would drain 2×–3× the capital Cerebras absorbed
- Same growth-fund universe (T. Rowe Price, Fidelity, ARK, etc.) → forced selling of existing AI infra

### How to Track Upcoming IPOs

**Primary sources:**
1. SEC EDGAR: `sec.gov/cgi-bin/browse-edgar?company=Anthropic` — S-1 filing appears 3–4 weeks before listing
2. IPO journalists on X: @DeidreBosa (CNBC), @chenlily (Bloomberg)
3. Renaissance Capital IPO calendar: `renaissancecapital.com/ipohome/marketwatch.aspx`

**Signal to watch:**
- S-1 filing → confirmed
- Roadshow dates → 1–2 weeks out
- Price range revision → demand indicator

## Analytical Framework

**Step 1: Size the drain**
```
Estimated IPO valuation × typical institutional allocation (~60–70%) 
= Capital locked away from secondary market
```

Cerebras: $40B × 60% = ~$24B institutional lock-up
Anthropic (if $60B): $60B × 60% = ~$36B
Total May–June drain: $60B+ if both happen

**Step 2: Identify competing positions**
Same growth funds hold:
- NVIDIA, AMD (GPU)
- MU, SNDK, WDC (memory)
- CRDO, TSEM, MRVL (optical/interconnect)
- SMCI, DELL (server)

These are the first positions sold to fund IPO subscriptions.

**Step 3: Time the re-entry**
```
IPO pricing → listing day → 3–5 day rebalancing → funds re-deploy cash → secondary bounce
```

Historical pattern: secondary-market AI names dip -5–15% during heavy IPO windows, then recover as IPO allocations stabilize and earnings confirm demand.

## Regime Assessment Template

| Regime | IPO Flow | Secondary Impact | Action |
|--------|----------|-----------------|--------|
| Light (≤1 IPO/mo, <$10B) | Minimal | Temporary -2–5% | Hold through |
| Moderate (1–2 IPOs/mo, $10–30B each) | Noticeable | -5–10%, 1–2 weeks | Trim high-beta, keep cash |
| Heavy (≥2 IPOs/mo, $30B+ each) | Severe | -10–20%, broad-based | Raise cash, wait for re-entry post-IPO |

May–June 2026: **Moderate–Heavy** (CBRS $40B + Anthropic potential $50–80B)

## Pitfall

- Do not confuse "IPO opens flat" with "no impact." Flat open means institutions got their fill — they still had to sell secondary positions to fund it.
- Narrative IPOs (no revenue, pure story) deflate faster than revenue-backed IPOs. If AI sentiment turns, CBRS could drop 30–50% in weeks, releasing locked capital back to secondaries.
