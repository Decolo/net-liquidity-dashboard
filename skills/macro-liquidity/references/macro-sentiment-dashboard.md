# Macro Market Sentiment Dashboard — Quick Pull

A reproducible script pack for rapidly assessing whether the market is in "panic / oversold / crowded short" territory versus "complacent / overbought".

## When to Use

- User references a historical market call (e.g. "Shanghao Jin said X in March — what's the same data look like now?")
- User asks "当前市场情绪怎么样" or "现在超卖/超买吗"
- User wants to validate a macro thesis (e.g. "CTA 卖到头了吗", "gamma 翻转了吗")

## One-Shot Python Script

```python
import yfinance as yf
from datetime import datetime

def macro_dashboard():
    results = {}

    # 1. SPX
    spx = yf.Ticker('^GSPC')
    spx_hist = spx.history(period='6mo')
    results['SPX'] = {
        'latest': round(spx_hist['Close'].iloc[-1], 2),
        '3m_low': round(spx_hist['Close'].min(), 2),
        '3m_high': round(spx_hist['Close'].max(), 2),
    }

    # 2. VIX
    vix = yf.Ticker('^VIX')
    vix_hist = vix.history(period='3mo')
    results['VIX'] = {
        'latest': round(vix_hist['Close'].iloc[-1], 2),
        '3m_low': round(vix_hist['Close'].min(), 2),
        '3m_high': round(vix_hist['Close'].max(), 2),
    }

    # 3. VIX Term Structure (VIX3M - VIX)
    vix3m = yf.Ticker('^VIX3M')
    vix3m_hist = vix3m.history(period='3mo')
    results['VIX_Term'] = {
        'VIX': round(vix_hist['Close'].iloc[-1], 2),
        'VIX3M': round(vix3m_hist['Close'].iloc[-1], 2),
        'spread': round(vix3m_hist['Close'].iloc[-1] - vix_hist['Close'].iloc[-1], 2),
        'interpretation': 'Contango' if vix3m_hist['Close'].iloc[-1] > vix_hist['Close'].iloc[-1] else 'Backwardation',
    }

    # 4. MOVE Index (Treasury Vol)
    move = yf.Ticker('^MOVE')
    move_hist = move.history(period='3mo')
    results['MOVE'] = {
        'latest': round(move_hist['Close'].iloc[-1], 2),
        '3m_low': round(move_hist['Close'].min(), 2),
        '3m_high': round(move_hist['Close'].max(), 2),
    }

    # 5. 10Y Yield
    tnx = yf.Ticker('^TNX')
    tnx_hist = tnx.history(period='3mo')
    results['Yield_10Y'] = {
        'latest_pct': round(tnx_hist['Close'].iloc[-1], 2),
        '3m_low_pct': round(tnx_hist['Close'].min(), 2),
        '3m_high_pct': round(tnx_hist['Close'].max(), 2),
    }

    # 6. VVIX (VIX of VIX)
    vvix = yf.Ticker('^VVIX')
    vvix_hist = vvix.history(period='3mo')
    results['VVIX'] = {
        'latest': round(vvix_hist['Close'].iloc[-1], 2),
        '3m_low': round(vvix_hist['Close'].min(), 2),
        '3m_high': round(vvix_hist['Close'].max(), 2),
    }

    # 7. SKEW (Tail Risk)
    skew = yf.Ticker('^SKEW')
    skew_hist = skew.history(period='3mo')
    results['SKEW'] = {
        'latest': round(skew_hist['Close'].iloc[-1], 2),
        '3m_low': round(skew_hist['Close'].min(), 2),
        '3m_high': round(skew_hist['Close'].max(), 2),
    }

    # 8. SPX Options Put/Call Volume (today's chain)
    spx_opt = yf.Ticker('^SPX')
    try:
        exp = spx_opt.options[0]
        chain = spx_opt.option_chain(exp)
        call_vol = chain.calls['volume'].sum()
        put_vol = chain.puts['volume'].sum()
        results['SPX_Options'] = {
            'expiration': str(exp),
            'call_volume': int(call_vol),
            'put_volume': int(put_vol),
            'put_call_ratio': round(put_vol / call_vol, 3) if call_vol else None,
        }
    except Exception as e:
        results['SPX_Options'] = {'error': str(e)}

    return results


if __name__ == '__main__':
    import json
    print(json.dumps(macro_dashboard(), indent=2, ensure_ascii=False))
```

## Interpretation Cheat Sheet

| Indicator | Panic/Oversold Zone | Neutral | Complacent/Overbought |
|-----------|---------------------|---------|----------------------|
| VIX | >30 | 17–22 | <14 |
| MOVE | >100 | 70–85 | <60 |
| VVIX | >120 | 90–110 | <80 |
| SKEW | >145 | 130–140 | <120 |
| VIX3M−VIX | Backwardation (<0) | +1 to +4 | >+5 (steep contango) |
| SPX P/C Volume | >1.5 | 0.8–1.2 | <0.7 |

### "Very Optimistic" vs "Neutral" Distinction

When the user asks "是不是到了非常乐观的情景", do not just read the table. Compare current readings to historical extremes:

| | Current (Neutral-Optimistic) | Truly Extreme Optimism (e.g. 2021 EOY) |
|---|---|---|
| VIX | 17–18 | 12–15 |
| Call skew / SKEW | ~141 (tail hedges still demanded) | <125 (no one buys puts) |
| Put/Call ratio | >1.0 (defensive buying) | 0.6–0.8 (everyone long calls) |
| VIX term | Contango +3 (future > spot) | Flat or inverted |
| Long-only activity | [S] FOMO re-entry after freeze | [S] Overallocated + levered |

**Key rule:** If SKEW >140 and PCR >1.0, the market is **not** "very optimistic" — it is "rising but hedged." Participants are buying puts while chasing upside. True euphoria = SKEW <125 + PCR <0.8 + VIX <15.

## Historical-Point Comparison Workflow

When the user references a past market call (e.g. "3月底 Shanghao Jin 的判断"), always do:

1. **Get exact historical close** for that date from `history()`:
   ```python
   mask = (hist.index >= '2026-03-28') & (hist.index <= '2026-04-01')
   historical_close = hist[mask]['Close'].iloc[-1]
   ```
2. **Compute change**: `(latest / historical - 1) * 100`
3. **Build a before/after table** with the specific indicators the original call referenced.
4. **Tag each cell**: `[P]` for direct price data, `[S]` for your inference on sentiment shift.

## Historical Macro Call Validation Workflow

When validating a past analyst macro call (e.g. "Shanghao Jin said X on date Y — is he right and what's changed?"):

1. **Extract the specific indicators** from the original call. Common macro tweet indicators:
   - **CTA positioning** → proxy via SPX momentum + vol regime (CTA are trend-followers; if SPX rallied hard after "卖到头", they were likely forced to cover/flip long)
   - **Long-only freeze / Prime book net short** → proxy via SPX P/C ratio, VVIX, put skew
   - **Neg gamma** → proxy via VIX level + VIX term structure (high VIX + backwardation = extreme neg gamma; VIX collapse = gamma pressure released)
   - **10Y vol / MOVE** → direct from `^MOVE`
   - **Call skew** → proxy via SKEW index
   - **Liquidity** → proxy via Fed balance sheet, RRP levels, or credit spreads (not in yfinance)

2. **Build a before/after comparison table** with explicit tags:
   - `[P]` direct data point
   - `[S]` inference from data (e.g. "CTA 已转买方" inferred from +13% SPX move)

3. **Answer two questions explicitly:**
   - **"方向验证了吗？"** — Did the market move in the direction the call predicted?
   - **"同样的赔率还在吗？"** — Is the setup still as attractive, or has the market already priced it in?

**Example structure:**
```
指标              当时判断                当下数据              状态
───────────────────────────────────────────────────────────────────
CTA              卖到头，将转买方        SPX +13% since call    [S] 已验证
10Y vol          超去年，过度紧张        MOVE 115→70            [P] 完全验证
Neg gamma        超去年                  VIX 31→17.89          [S] 大幅缓解
Call skew        严重，没人看多          SKEW 141, PCR 1.4      [P] 仍偏高
```

4. **Conclude with regime assessment:**
   - `Panic/Oversold` → `[S]` 左侧机会
   - `Neutral` → `[S]` 已定价，赔率不在
   - `Complacent/Overbought` → `[S]` 右侧风险区

## Upcoming Catalyst Calendar

**Always verify exact dates before making position decisions.**

| Event | Typical Schedule | Next Occurrence | Data Source |
|-------|-----------------|-----------------|-------------|
| **NVIDIA Earnings** | Quarterly, ~2 months after last | Check exact date | Company IR, earnings whisper |
| **Fed FOMC** | 8x per year | Check schedule | federalreserve.gov |
| **Major IPOs** | Varies | CRDO (done), Anthropic (Q3 rumor) | SEC filings, news |

**Session Example (2026-05-19)**:
- **Error**: Claimed NVIDIA earnings was May 28
- **Actual**: May 20 (next day)
- **User correction**: "怎么记得是这周" (How did you remember it as this week?)
- **Root cause**: Did not verify exact date

**Verification Rule**: Before citing any earnings date or macro event date:
```bash
# Check earnings calendar
opencli twitter search "NVDA earnings date" --limit 5

# Or financial data sites
open https://earningswhispers.com/stocks/nvda
```

## Pitfalls

- **yfinance `^CPCE` (Equity Put/Call Ratio)** is often delisted in yfinance. Use SPX option-chain P/C ratio instead.
- **SPX option chain** may fail if no options expire today; wrap in `try/except`.
- **VIX3M** ticker is `^VIX3M` in yfinance.
- **MOVE** is `^MOVE` (ICE BofA MOVE Index).
- All of these require working network; if Clash Verge proxy is off, everything breaks (see memory: proxy at 127.0.0.1:7890).
- **Catalyst dates**: Always verify exact dates before making position decisions. Do not rely on memory.
