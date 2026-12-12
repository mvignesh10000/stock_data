# round2_halffly_robust: is the call-side expiry spread robust, or was round 1 lucky?

Owner: risk specialist, round 2. Research only: no orders, no `main`, no pull request.

## Why this test
Round 1 (risk_halffly, LEADERBOARD.md at bc2f000): the in-sample pick (call w150 lsl50 sl2500 x1445) collapsed out of
sample (+0.05 %/mo, worst day -3.86 %). Three cells chosen in hindsight (call w150 lsl30 sl1500, exits 14:45/15:15) fit every
limit at +1.6 to +1.8 %/mo OOS and +1.2 to +1.5 % in sample on 98 OOS trades. With ~98 trades the standard error of a
month's mean is about 0.65 %/mo, so the lsl30-vs-lsl50 swing of ~2 %/mo can be noise. This spec asks a yes/no question
before any lifting: does the *family* earn money when the cell is chosen without hindsight?

Pre-declared economic reason for the call side (written before the test): Nifty's unconditional 09:20->15:20 drift is
-2.6 bp (EXPERIMENT_LOG), and SSRN 7722539 finds expiry-day implied variance ~1.37x realised. A short ATM call on expiry
day collects that premium and also leans with the small down drift; a short put leans against it.

## Strategy (one cell)
Expiry day only (Nifty Tuesday, `dte [0]`). At `entry` sell 1 lot ATM CE (or PE for the put side) with leg SL `lsl` % of
entry premium, buy 1 lot of the wing on the same side. Overall stop `sl` rupees MTM. Exit everything at `x`. No re-entry.
`square_off partial`, `trail_to_breakeven sl_legs` (as round 1). Margin ~Rs 73-80k on expiry day (2 % ELM included), so
1 lot only.

## Grid (configs/hunt/round2_risk_robust_{nifty,sensex}.jsonl, 2,880 each, from research/hunt/round2_risk_grid.py)
side {call, put} x wing {w100, w150, w200, w250, prem3, prem6} x lsl {20, 30, 40, 50, none} x sl {1000, 1500, 2000, 2500}
x exit {14:30, 14:45, 15:00, 15:15} x entry {09:20, 09:30, 09:45}.
Sensex twin: same rules, lot 20, wings scaled by % (w150 -> 5 strikes of 100, prem3 -> Rs 10). Sensex is the held-out
instrument: its cache starts 2025-09, so it is never used to choose anything.
Plus configs/hunt/round2_risk_slip2x.jsonl: the five round-1 cells with slippage doubled (entry 1 %, SL 2 %, min 0.2 pt).

## Tests (research/hunt/round2_risk_robust.py) and pass bar, fixed now
1. Rolling walk-forward: train 18 months, test next 3, step 3. In each train window keep cells that fit the limits there
   (margin <= Rs 1L, worst day >= -3 %, worst week >= -5 %, >= 25 trades) and pick the best *plateau* (mean %/mo of the cell
   and its one-step neighbours on wing, lsl, sl, exit, entry). Stitch the test windows. Run on both sides and call-only.
2. Neighbour stability at splits 2024-07-01 and 2025-01-01: share of a cell's neighbours positive in both halves.
3. Yearly %/mo of the stitched series and of the reference cell (call w150 lsl30 sl1500 x15:15 e09:20).
4. Monthly bootstrap of the stitched series: P(mean month <= 0), 10,000 draws.
5. Sensex twins of every walk-forward pick, scored on 2025-09..2026-11.
6. Slippage x2 on the five round-1 cells.

**PASS (all of):** stitched walk-forward >= +1.0 %/mo, fits all limits, bootstrap P <= 0.10, picks' neighbour share
>= 0.60, Sensex twins mean > 0, and the reference cell stays > 0 with slippage x2.
**FAIL** means the round-1 cells were selection luck; stop lifting this family and say so on the leaderboard.

## How to run (Strategy environment)
```
python3 research/hunt/round2_risk_grid.py
(cd opt_engine && cargo build --release)
E=opt_engine/target/release/opt_engine; R=results/hunt/raw
$E batch-sweep --cache data/cache/nifty_5y.bin   --batch-file configs/hunt/round2_risk_robust_nifty.jsonl  --out $R/round2_risk_robust_nifty.json  --with-daily
$E batch-sweep --cache data/cache/sensex_upx.bin --batch-file configs/hunt/round2_risk_robust_sensex.jsonl --out $R/round2_risk_robust_sensex.json --with-daily
$E batch-sweep --cache data/cache/nifty_5y.bin   --batch-file configs/hunt/round2_risk_slip2x.jsonl        --out $R/round2_risk_slip2x.json        --with-daily
python3 research/hunt/round2_risk_robust.py $R/round2_risk_robust_nifty.json $R/round2_risk_robust_sensex.json $R/round2_risk_slip2x.json --json results/hunt/round2_risk_robust.json
```
Cross-check with the quant specialist's selector (a different rule, so agreement means more):
```
python3 research/hunt/round2_wf.py $R/round2_risk_robust_nifty.json --slot exp='R2\|ix=nifty' --window 18 --out results/hunt/round2_risk_wf_check.json
```
Expect ~4 minutes for the Python step on 5,760 cells. Commit results/hunt/round2_risk_robust.json and the printed summary.
