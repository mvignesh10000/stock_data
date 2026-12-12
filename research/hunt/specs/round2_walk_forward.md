# round2_walk_forward: let a fixed rule pick the config each month, so the result has no hindsight

## Why
Round 1's best numbers came from cells picked after seeing 2025-26 (risk_halffly call w150 lsl30: +1.6-1.8 %/mo OOS, but its
IS-best sibling made +0.05). A pre-declared monthly re-selection gives an honest track record of "the system", and it lets
several day types run side by side (expiry day, day before, SENSEX Thursday) for more trades a month.

## Mathematical basis
Rolling-origin (walk-forward) evaluation: every monthly pick uses only data before that month, so the joined series is a true
out-of-sample sample. Selecting by t-stat (mean / sd x sqrt n) rather than total P&L penalises configs whose profit came from a
few lucky days, which was the failure in round 1 (Angarkhe: 5 weeks erased 64 % of straddle gains).

## Rules (research/hunt/round2_wf.py)
- Each month, for each slot, pick the config with the best t-stat of daily P&L over the previous W months (W = 18 declared,
  24 as a check), eligible only with >= 15 traded days, worst day >= -3 % and margin <= Rs 1 lakh inside the window.
- Slots (different days, so margin never stacks): `nifty_d0` = NIFTY expiry-day configs, `nifty_d1` = day-before configs.
- Candidate pool, declared now: round2_trend_buy_nifty (all 72), round2_regime (all), quant_trend_spread_nifty and risk_halffly
  (round 1 raw series). Nothing is removed after seeing results.

## How to run
```
python3 research/hunt/round2_wf.py results/hunt/raw/round2_trend_buy_nifty.json results/hunt/raw/round2_regime.json \
  results/hunt/raw/quant_trend_spread_nifty.json results/hunt/raw/risk_halffly.json \
  --slot nifty_d0='( d0 |^RG |^QT |^HF )' --slot nifty_d1=' d1 ' --window 18 --out results/hunt/round2_wf_w18.json
# repeat with --window 24 --out results/hunt/round2_wf_w24.json
```
(Use the raw file names the round 1 run wrote under results/hunt/raw.)

## Out-of-sample protocol and pass bar
1. The joined series from 2025-01 (`score_from_2025`) is the headline. It must hold >= +1.5 %/mo, >= 70 trades, worst day
   >= -3 %, worst week >= -5 %, >= 60 % profitable months, at both W = 18 and W = 24.
2. Report how often the pick changes; a pick that flips every month means the pool has no stable edge.
3. Report the same selector with the pool reduced to round 1 only, to show what round 2 adds.
