# round4_term_slope: the weekly IV term structure as the seller's gate

## Why this is new
Earlier gates looked at one implied vol against realised vol. The term structure (this week's IV against next week's) is a
separate piece of information about the price of variance risk, never used in rounds 1-3.

## Hypothesis and source
- Johnson, "Risk Premia and the VIX Term Structure", JFQA 52(6), 2017: the term structure's second principal component,
  SLOPE, "summarizes nearly all" the information about the price of variance risk and predicts excess returns of variance
  assets across maturities, beyond other variance-premium proxies.
- NIFTY analogue: slope = iv_next / iv - 1 at 09:20 (next weekly ATM IV vs current weekly; features.py). When the front is
  rich relative to the next week (low or negative slope, stress), or the reverse, the short-dated premium should be priced
  differently. Johnson's sign is for 30-day VIX futures, so the side is chosen from IS data and frozen.

## Trade, pre-check and protocol
Identical to round4_dealer_gamma.md Parts A and B with `slope` in place of `gex` (same script and configs file, rows
"RX fly slope low/mid/high"). Only days with 1-3 trading days to expiry, where both weekly IVs are clean.
Extra check: report the correlation of slope with gex and with India VIX over IS days; if |corr with VIX| > 0.7, slope adds
nothing over the VIX filters that failed in round 1, and the spec is stopped regardless of P&L.

## Pass
As round4_dealer_gamma.md (OOS >= +1.0 %/mo, >= 40 trades, t >= 2, day >= -3 %, week >= -5 %, margin <= Rs 1 lakh,
traded tercile beats the all-days fly and the opposite tercile OOS).
