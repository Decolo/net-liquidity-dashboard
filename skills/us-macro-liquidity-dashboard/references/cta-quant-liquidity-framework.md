# CTA & Systematic Flow Liquidity Framework

Companion to the options positioning layer（现为 `market-heat-gauge` 的 `references/options-key-levels-ops.md`；原 `options-market-structure` 与 `options-key-levels-dashboard` 已删）. While that layer covers *options-driven* positioning (gamma, skew, P/C ratios), this framework covers *systematic/mechanical* flows from quant funds, vol-targeters, and risk parity — the non-discretionary money that moves markets without fundamental catalysts.

Use when: the question is "what are CTA/quant funds doing" or "is this selloff mechanical or fundamental."

## Five Dimensions

### 1. CTA Trend Signals (Most Important)

Trend-following CTAs manage ~$350B+ globally. They are purely mechanical — price above moving average = long, price below = sell.

**Key signals to check:**
- Price vs 50MA, 100MA, 200MA for major indices (SPX, NDX, RTY)
- Speed of the break matters: a slow grind below MA triggers gradual reduction; a sharp gap below triggers accelerated selling
- 2-day -3% in QQQ with prior uptrend = high probability of CTA selling
- CTA positioning is usually near-max after sustained rallies → large sell capacity

**Proxy indicators (when you can't access CTA positioning data):**
- Momentum factor ETF performance (MTUM) — sharp underperformance signals CTA stress
- SG CTA Index or SG Trend Index (monthly, but directionally useful)
- Managed futures fund flow data (weekly)

### 2. Volatility Targeting / Vol Control

Vol-target funds (risk parity lite, variable annuity hedgers) target a constant volatility level (e.g. 10% annualized). When realized vol rises, they mechanically reduce gross exposure.

**Key signals:**
- VIX level AND realized (historical) vol: if realized vol spikes faster than VIX, vol control is selling before options markets fully reprice
- Intraday range widening: SPX daily range expanding from 0.5% to 1.5%+ triggers exposure cuts
- MSTR (MicroStrategy) is a good direction indicator — high-beta, high-vol, large vol-control ownership

**Mechanics:**
- Target vol 10%, current realized vol jumps from 8% to 12% → reduce equity exposure by ~33%
- This is pro-cyclical selling: vol up → sell → vol up more → sell more

### 3. Dealer Gamma / Gamma Exposure (GEX)

Dealers who sell options to retail must delta-hedge. Their gamma position determines whether hedging stabilizes or destabilizes the market.

**Key signals:**
- After sustained rally to new highs → dealers likely short gamma (sold calls into strength)
- Short gamma environment: market down → dealers sell futures to delta-hedge → more selling → negative feedback
- 0DTE volume surge: massive same-day option volume amplifies end-of-day dealer hedging flows
- Index pinning at major strikes: dealers hedge around concentrated open interest

**Without GEX data (most retail platforms don't have it):**
- Watch for accelerating intraday moves without bounces = classic short gamma
- SPX puts/calls volume ratio spike
- CBOE total put/call ratio (available via Yahoo Finance `%5EPC` family)

### 4. Risk Parity

Bridgewater All-Weather and similar strategies allocate by risk contribution, not dollar amount. They depend on stable correlation assumptions.

**Key signals:**
- **Danger zone**: stocks down + bonds down simultaneously (both asset classes falling)
- 10Y yield rising while equities drop = risk parity forced to reduce total leverage → sell everything
- Gold + commodities joining the selloff confirms risk parity deleveraging
- Watch for: SPX/QQQ down + TLT down + GLD down in the same session

**Why it matters:**
- Risk parity unwinds are broad (all assets) and fast (VaR limits trigger intraday)
- Names with high risk contribution in the portfolio get hit hardest

### 5. Correlation Regime Shift

Diversification models assume correlations of 0.2-0.4 between asset classes. When stress hits, correlations spike to 0.8+.

**Key signals:**
- Cross-asset correlation: SPX-AGG, SPX-GLD, SPX-DXY
- If previously uncorrelated pairs suddenly move together → models break → forced selling
- Sector dispersion: when SPX is flat but QQQ is down 3% → rotation, not correlation crisis (yet)

**Transition marker:**
- Rotation (tech → defensives) = low systemic risk
- Broad selloff (all sectors down) = correlation spike = systemic risk

## Output Template (Concise)

```
CTA: [positioning read + nearest MA level to watch]
Vol Control: [VIX/realized vol direction + exposure change estimate]
Gamma: [likely dealer position + key strike levels]
Risk Parity: [bond/equity correlation signal]
Correlation: [rotation vs broad selloff judgment]

Risk Level: Low / Medium / High / Systemic
Key Trigger: [single most important level or event to watch next]
```

## Quick-Reference Cheatsheet

| Signal | Bullish (Low Liquidity Risk) | Bearish (High Liquidity Risk) |
|--------|------------------------------|-------------------------------|
| VIX | < 15, trending down | > 20, spiking |
| SPX vs 50MA | Above, holding | Breaking below |
| 10Y yield | Stable or falling | Rising + equities falling |
| QQQ intraday | Orderly, bouncing on dips | Accelerating selloffs, no bounces |
| Cross-asset | Rotation, not correlation | All assets falling together |
| 0DTE volume | Normal | Surging (amplifies dealer hedging) |
