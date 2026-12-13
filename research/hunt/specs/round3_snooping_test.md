# round3_snooping_test: is the expiry-day trend buy real, or the best of many lucky cells?

## Why this test
Every round so far ranked dozens of cells and looked at the best. A plain t-stat on the best of 72-144 cells overstates the
evidence; a cell with true mean zero can reach t ~ 2.5 by chance when that many are tried. The round-2 trend buy missed its
own bar at t 1.67 OOS, but the family was positive in both halves and across neighbours, so the right question is a
family-wide one: does the best cell beat zero after accounting for all the cells tried?

## Method (research/hunt/round3_snoop.py)
- White's Reality Check (Econometrica 2000) and Hansen's SPA test, consistent version (JBES 2005), with the Politis-Romano
  stationary bootstrap (mean block 4 expiry days, 5,000 draws). Null: no config in the family has a positive mean.
- Run on the whole 2021-11..2026-11 sample. The test needs no IS/OOS split because it prices in the selection itself.
- Families (declared now, nothing dropped afterwards):
  A. NIFTY dte 0 trend buy: round2_trend_buy_nifty cells matching ` d0 ` (36) + round3_trend_delta_nifty (64) = 100 cells.
  B. Control, same test on the NIFTY dte 1 cells (` d1 `, 36): round 2 found nothing there, so B should NOT reject.
  C. Control, the round-1 one-sided seller family risk_halffly (96 cells): round 2 called its cells selection luck, so C
     should NOT reject either. If B or C reject, the test is too loose and A's result is not trusted.
- Power: for the best cell, the per-trade Sharpe and the number of further trades (and months at its trade rate) needed for
  t = 2. This sets how long a paper-trading check must run before real money.

## How to run
```
python3 research/hunt/round3_snoop.py results/hunt/raw/round2_trend_buy_nifty.json results/hunt/raw/round3_trend_delta_nifty.json --match '( d0 |^R3D nifty)' --out results/hunt/round3_snoop_A.json
python3 research/hunt/round3_snoop.py results/hunt/raw/round2_trend_buy_nifty.json --match ' d1 ' --out results/hunt/round3_snoop_B.json
python3 research/hunt/round3_snoop.py results/hunt/raw/risk_halffly.json --match '^HF ' --out results/hunt/round3_snoop_C.json
```
(Use the raw file names the earlier runs wrote under results/hunt/raw.)

## Decision rule
- A: SPA p <= 0.10 and B, C not rejected -> the expiry-day trend buy has a real edge; paper-trade the round3_trend_delta pick
  for the number of months the power line gives before any real order.
- A: SPA p > 0.10 -> no evidence beyond selection luck; stop this family.
