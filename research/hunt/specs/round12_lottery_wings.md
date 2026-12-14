# round12_lottery_wings: sell the far wings on days retail buys lottery tickets

Owner: trader specialist. Code: `research/hunt/round12_trader.py lottery` (Part A), `grid lottery`, `score lottery` (Part B).

## Idea
Indian retail crowds into cheap, far out-of-the-money index options near expiry. When that demand is unusually heavy in
the first hour, the far wings should be overpriced by more than usual, so the seller of those wings is paid more for the
same risk. The signal is the share of first-hour option volume in strikes 1.5 % or more out of the money, against its
own last 20 days. It times when to sell wings; it says nothing about direction.

## Why this is new
- Closest past ideas: round 5 option flow and PCR (volume signed or split by calls/puts, used to call the index
  DIRECTION; failed) and round 11/12 hero-zero (BUYING far OTM on expiry; failed because the ticket is overpriced).
  This spec uses volume by MONEYNESS, not by side or sign, and uses it to time the SELLING of the overpriced ticket.
- Unconditional condors and flies (family A) were tested; this conditions the wing sale on demand pressure.
- The gate controls for the price of the tail (round12_tail_ratio's x at 10:15), ATM implied vol, the gap and the
  first-hour range. It passes only if volume says something the option prices don't already say.

## Sources
- Agarwal, Ghosh, Prabhala and Zhao, "Animal Spirits on Steroids: Evidence from Retail Options Trading in India"
  (AEA 2026 programme, dated 24 Nov 2025; read via fetch of the programme page): retail is 42 % of expiration-day
  volume, about 87 % of a contract's volume is in its last five days, deep OTM index options have skewness of 7.5 to
  18.1, and when costs rose traders moved to cheaper, more out-of-the-money options. https://www.aeaweb.org/conference/2026/program/paper/StD8aadb
- Boulatov, Eisdorfer, Goyal and Zhdanov, "Cheap Options Are Expensive" (2021 working paper; read via fetch): options
  that look cheap in rupee terms are overpriced, and the overpricing tracks net retail demand; mini-index options are
  overpriced against regular ones (about 0.5 % calls, 1.2 % puts ATM). US stock options, so a cue, not proof for Nifty.
  https://finance-conference.wpcarey.asu.edu/sites/default/files/imported/21-11-20-04-07-04_Cheap_Options_Are_Expensive%20(1).pdf
- Our own round 11/12 hero-zero: buying far OTM late on expiry lost money in every variant (HANDOFF 6d, 6e), which is
  the same overpricing seen from the buyer's side.

## Data
1-min NIFTY options with volume from `data/parquet/{NIFTY_UPX,NIFTY_OHLC,NIFTY_DHAN}` (the sim store drops volume, so
the script reads the parquet). Nearest expiry only, strikes on the 50 grid within ATM ± 10 steps (Dhan years carry only
that much, so every year is measured the same way). 2021-11 to the end of the data. First line of the output:
`n_with_volume`; if a source has no volume (all zero), say so and judge the gate on the years that have it.

## Part A gate (no engine)
At 10:15 (bars 0-59): L = volume in calls with strike ≥ S × 1.015 plus puts with strike ≤ S × 0.985, divided by all
volume in ATM ± 10 steps. zL = (L − mean of the previous 20 days in the same tdte bucket) / their sd (needs 10 days of
history; buckets tdte 0, 1, ≥ 2).
Target: sell the call at ceil(S × 1.015) and the put at floor(S × 0.985) at the 10:16 close, buy back at 15:15.
`wing` = Rs a lot after the round 11 friction model; `wing_ret` = per rupee of premium.
Per tdte bucket:
1. Terciles of zL (cuts from IS) on `wing` Rs/lot, IS and OOS.
2. OLS `wing_ret` on zL with controls x_h (tail ratio at 10:15), iv_h, |gap|, first-hour range / S.
Pass a bucket when: IS zL coefficient t ≥ 2.5 and positive, IS top-minus-bottom tercile ≥ +Rs 200 a lot, and OOS
coefficient and tercile spread both positive. Also reported: short ATM straddle by zL (does demand spill into the body?).
IS = 2021-11 to 2024-12, OOS = 2025 on.

## Part B (only for a bucket that passed)
`grid lottery` writes configs: iron condor, sell CE/PE n steps OTM (n 6, 7, 8 ≈ 1.2-1.7 % at 24,000), buy n + w
(w 2, 3), entry 10:16, exit 15:15, overall stop Rs 1,500 / 2,000, on days with zL ≥ 0.5 or ≥ 1.0. 24 cells a bucket.
Run with `opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round12_lottery_wings.jsonl
--out results/hunt/raw/round12_lottery_wings.json --with-daily`, then `score lottery`. Usual pass bar (HANDOFF 5).

## Risk and size
One lot (65), defined risk (width 100-150 points, max loss about Rs 6,500-9,750 before the stop), margin well under
Rs 1 lakh. Stops keep a bad day near 1.5-2 % of capital; the weekly cap of 5 % is checked by the scorer.

## What would kill it
zL loses its coefficient once x_h is in the regression (the price already says it), or OOS flips sign.
