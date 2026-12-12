# quant_expiry_put_skew: expiry-day OTM put credit spread (the skew premium)

## Hypothesis and why the edge should exist
- India VIX (model-free, includes the wings) exceeds weekly ATM IV by about 2.16 vol points, so the extra premium sits in the
  out-of-the-money wings, mostly puts (Angarkhe, SSRN 7733420, 2026; India VIX above 30-day realised vol on 82 % of days 2008-26).
- Our own cell scan (EXPERIMENT_LOG) had its only t > 2.5 cells in 1-3 % OTM puts at 0-1 trading days to expiry.
- Retail F&O buyers lose on aggregate (SEBI studies: ~91-93 % of individual traders lose), and they buy cheap far OTM options,
  which supports a persistent overpricing of the wings that a seller can collect.
- A narrow OTM put spread is one short leg, so expiry-day margin is about Rs 73-80k (fits Rs 1 lakh) and the loss is capped by the width.
- Control: the identical rule on the call side (CE). If puts do not beat calls, the "skew" story is not what is paying.

## Rules
- Underlyings: NIFTY (expiry Tuesday, lot 65), SENSEX (expiry Thursday, lot 20). Expiry day only.
- Entry at 09:20 or 10:30. Sell the put whose premium is closest to `s` points, buy the put closest to `w` points
  (SENSEX premiums scaled x3.3 so the moneyness is similar).
- Exit 15:15. Whole-position MTM stop Rs 1,500 or Rs 2,500.
- Sizing: 1 lot, margin mode capital Rs 1,00,000 util 0.95 (skip a day that would need more).

## Sweep (96 configs, research/hunt/quant_grid.py)
side {PE, CE control} x entry {09:20, 10:30} x short premium s {6, 10, 15} x long premium w {2, 4} x MTM stop {1500, 2500} x index {NIFTY, SENSEX}.

## How to run
Same as quant_expiry_trend_spread.md with configs/hunt/quant_put_skew_{nifty,sensex}.jsonl, results to results/hunt/quant_put_skew_{nifty,sensex}.json, then
`python3 research/hunt/risk_overlay.py results/hunt/quant_put_skew_nifty.json results/hunt/quant_put_skew_sensex.json --kill 4000 --out results/hunt/quant_put_skew_overlay.json`.

## Out-of-sample checks
1. Choose on NIFTY before 2024-07-01, report the same config from 2024-07-01; SENSEX untouched as second check.
2. PE must beat its CE twin in both halves; if not, reject the skew explanation even if PE is positive.
3. Expected small edge per trade, so also report P&L per trade after costs and the share of P&L from the 5 best and 5 worst days
   (Angarkhe: 5 weeks erased 64 % of straddle gains; the tail must stay inside the -3 % day stop).
4. Pass bar as in quant_expiry_trend_spread.md.
