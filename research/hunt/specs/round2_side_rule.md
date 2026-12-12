# round2_side_rule: choose call or put side without hindsight

Owner: risk specialist, round 2. Research only.

## Why
Round 1's top five in-sample cells were all call side, and the round-1 pick rules (gap/prev-day trend/fade) had no
in-sample-eligible config. A rule that picks the side from information known before the trade is needed, or the side
choice itself is hindsight.

## Rules (both computed by research/hunt/round2_risk_robust.py from the round2_risk_robust grid, no new engine run)
1. **Trailing-performance switch (`switch6`, `switch12`).** On the first expiry of each month, trade the side whose
   same-parameter cell (wing, lsl, sl, exit, entry identical) made more over the previous 6 or 12 calendar months of that
   backtest. Ties go to call. Uses only closed months, so it is hindsight-free given the grid.
2. **Drift switch (`drift`).** Trade the call side when Nifty's trailing 60-session return, known at the previous close,
   is negative; otherwise the put side. Needs data/sim/features.parquet (pyarrow); the script skips it if that fails to load.
3. **Fixed call side** is the baseline, justified up front by the negative intraday drift (see round2_halffly_robust.md).

## Pass bar
A rule is kept only if, at the 2025-01-01 split, at least 50 % of its cells are positive in both halves and its median
OOS cell beats the fixed call side's median OOS cell. Otherwise use the fixed call side and drop side switching.
