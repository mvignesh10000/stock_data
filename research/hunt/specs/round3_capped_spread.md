# round3_capped_spread: the expiry-day credit spread with its limits built in, not chosen afterwards

Owner: risk specialist, round 3. Research only: no orders, no `main`, no pull request.

## What round 2 showed (results/hunt/round2_risk_robust.json, LEADERBOARD.md at 50fd612)
The hindsight-free walk-forward made +1.08 %/mo, but it failed on limits, not only on edge:
- 5 days below -3 % (worst -3.49 %). Every limit-breaking fold picked an overall stop of Rs 2,000-2,500 or no leg stop.
  Stops on expiry day slip: the Rs 1,500-stop cells' worst day was -2.48 %, about 1.65x the stop.
- Peak margin Rs 1.04L, from folds that picked premium-based wings (prem3/prem6). A wing chosen by premium sits far out
  on calm days, so SPAN and margin move with the market.
- Bootstrap P(mean <= 0) 0.146 and Sensex twins -0.80 %/mo: the edge is thin and not confirmed.
One useful fact: the walk-forward picked the **call side in 15 of 15 folds**, each time from training data only. So for
Nifty, the call side is a choice the data made without hindsight. It isn't from the round-1 picks.

## The change: shrink the menu to cells that cannot break the limits, then re-run the same test
Eligible cells are fixed before any result, from the limits alone:
- Overall stop <= Rs 1,500 (half the Rs 3,000 day stop, leaving room for ~1.7x slippage on a fast expiry move).
- Fixed-width wings only, 1-3 strikes (`k1..k3`): Nifty 50/100/150 points, Sensex 100/200/300 points. The width caps the
  loss even if every stop fails: Nifty k1 (50 x 65 - credit) is about Rs 2,000-2,500, and Sensex k1 (100 x 20 - credit)
  is about Rs 1,200-1,500. Margin stays flat at ~Rs 70-76k (one short lot on expiry day, 2 % ELM included).
- New exit option `settle` (hold to the 15:00-15:30 settlement proxy). Round 2's settle_hold beat the 15:15 exit in
  24/24 pairs, because it saves the exit costs.

Rules of one cell: on expiry day (Nifty Tuesday, Sensex Thursday), at entry sell 1 lot ATM CE (or PE) with leg stop
`lsl` %, buy the `k`-strike wing on the same side. Overall stop `sl`. Exit at `x` or hold to settlement. No re-entry.

## Grid (configs/hunt/round3_risk_capped_{nifty,sensex}.jsonl, 576 each, from research/hunt/round3_risk_grid.py)
side {call, put} x wing {k1, k2, k3} x lsl {20, 30, 40, none} x sl {1000, 1500} x exit {14:30, 14:45, 15:15, settle}
x entry {09:20, 09:30, 09:45}.

## Test and pass bar (unchanged from round2_halffly_robust, not loosened)
research/hunt/round2_risk_robust.py: 18-month train / 3-month test walk-forward with plateau pick, neighbour share,
bootstrap, yearly table, Sensex twins of the Nifty picks. PASS needs all of: stitched walk-forward >= +1.0 %/mo, fits all
limits (margin <= Rs 1L, no day below -3 %, no week below -5 %), bootstrap P <= 0.10, picks' neighbour share >= 0.60,
Sensex twins mean > 0.
Also report, per cell, the largest single-day loss as a multiple of `sl`, to check the cap holds in practice.

**Honesty note.** The stop and wing caps come from reading round 2's failures, so Nifty's 2021-26 history is no longer a
clean test of them. The clean checks are the Sensex twins (never used to choose anything) and the forward paper test in
round3_forward_test.md. Don't count a Nifty-only pass as proof.

## How to run (Strategy environment)
```
python3 research/hunt/round2_grid.py && python3 research/hunt/round3_risk_grid.py
(cd opt_engine && cargo build --release)
E=opt_engine/target/release/opt_engine; R=results/hunt/raw
$E batch-sweep --cache data/cache/nifty_5y.bin   --batch-file configs/hunt/round3_risk_capped_nifty.jsonl  --out $R/round3_risk_capped_nifty.json  --with-daily
$E batch-sweep --cache data/cache/sensex_upx.bin --batch-file configs/hunt/round3_risk_capped_sensex.jsonl --out $R/round3_risk_capped_sensex.json --with-daily
python3 research/hunt/round2_risk_robust.py $R/round3_risk_capped_nifty.json $R/round3_risk_capped_sensex.json --json results/hunt/round3_risk_capped.json
python3 research/hunt/round2_wf.py $R/round3_risk_capped_nifty.json --slot exp='R2\|ix=nifty' --window 18 --out results/hunt/round3_risk_capped_wf_check.json
```
