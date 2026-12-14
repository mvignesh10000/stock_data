# round10_scout_jump_iv_drift (scout, round 10): after a sudden jump inside the day (in the Nifty, or in option IV alone), does option IV keep drifting, or snap back, over the next hour?

## Source
- Kanniainen & Magris, "Option market (in)efficiency and implied volatility dynamics after return jumps"
  (arXiv 1810.12200, https://ar5iv.labs.arxiv.org/html/1810.12200). S&P 500 options, minute data 2006-2010, jumps found
  with the Lee-Mykland test on 1-minute index returns (297 up-jump and 273 down-jump mornings vs 398 jump-free).
  Their finding (as summarised from the paper's text): IV does **not** settle at once. After a down-jump ATM and OTM-put IV
  keep rising (ATM IV a further +0.218 vol points over 60 minutes); after an up-jump IV keeps falling, gone within about
  60 minutes. OTM-call IV adjusts at once. In SPX the drift did not pay after bid-ask spreads. Nifty weekly options are
  far more liquid near the money and our friction model is per fill, so the size is the open question.
- **Why this is new:** closest past ideas are round6_vix_runs (fade a run of *daily* India VIX rises) and round5
  time_of_day / straddle_momentum (fixed clock windows). None used **event time**: the minutes after a statistically
  detected price jump. This spec trades the IV *adjustment path* after a jump, not a VIX level, a clock window or a run.
  round10_vix_surprise (risk, same round) uses the day's or morning's VIX residual to predict the Nifty's **direction**;
  arm B here is minute-level and predicts **IV itself**, so they do not overlap.

## Data (all already in the Strategy env)
- Nifty 1-min `data/r13/idx_min.parquet` (2015-01-09..2026-11-06).
- India VIX 1-min: debashis `INDIA VIX_minute.csv` (2015..2026-05-15) joined with `data/upstox/index/VIX_1min.parquet`.
- Weekly ATM IV 2021-11..2026-11 from the sim store (`research/sim/store.py`), Black-Scholes r = 0 as in
  `round4_gates.py ivol`, nearest weekly with tdte >= 1, and separately tdte 0. India VIX is built from monthly options,
  so the gate uses the weekly ATM IV; VIX (from 2015) is the longer sign check.

## Jump detection (known at the end of the jump minute)
- r_t = 1-min log return of Nifty, 09:21..14:15 (skip the first 5 minutes: opening prints).
- Lee-Mykland: L_t = r_t / sigma_t, sigma_t^2 = bipower variation over the previous 120 minutes (carry into the
  previous session's last minutes when needed) divided by a minute-of-day factor fitted on IS days only (median |r| by
  minute-of-day / overall median). Jump if |L_t| exceeds the 1 % Gumbel critical value for n = 375 per day
  (beta* = -ln(-ln 0.99) = 4.60, with the usual c_n, S_n constants).
- Keep the **first** jump of the day only. Report the count per year (expect a few hundred jump days in 11 years).

## Arm B: IV-only shocks (2021-11 on, weekly ATM IV; VIX 2015 on as the sign check)
- Event: the 5-minute change in weekly ATM IV is beyond +/- 3 sd of its own IS distribution for that minute-of-day while
  the 5-minute Nifty return is inside +/- 0.5 sd (an option-price move with no price move: a burst of option buying or
  selling, not news in the index). Earliest 09:30, latest 14:15, first event of the day.
- Hypothesis: the IV move reverts over 30-60 minutes (liquidity, not information). Excess vs the same minute-of-day on
  days with no event, as in arm A.

## Pre-check (no trades; new script `research/hunt/round10_scout.py jump`)
- Response: dIV(h) = IV(t+1+h) - IV(t+1) in vol points for h = 15, 30, 60 minutes, starting one minute **after** the
  jump minute (the immediate reaction is excluded, as in a real order sent after the signal).
- Control: the same quantity at the same minute-of-day on jump-free days of the same tdte; excess = jump minus control.
- Arm A and arm B (up and down shocks) are reported separately. Arm A: split by jump sign. Hypothesis from the source: up-jump -> excess < 0 (IV keeps falling), down-jump -> excess > 0.
- Periods: IS < 2025-01-01 (ATM-IV arm 2021-11..2024-12; VIX arm 2015-2020 and 2021-2024), OOS 2025 on.
- **Gate (one sign of one arm must pass):** ATM-IV excess at h = 30 or 60 of at least **0.4 vol points** in the hypothesis
  direction with |t| >= 2.5 on IS, the VIX arm the same sign in 2015-20 and 2021-24, and OOS the same sign with at least
  half the IS size; for arm B the drift must be toward reversal. (0.4 vol points on a 1-3 DTE weekly ATM straddle is about Rs 450 a lot, above the ~Rs 160-400
  round-trip friction.) 12 tests (2 arms x 2 signs x 3 horizons): a lone pass needs the options stage and SPA to stand. Stop here
  if nothing passes.

## Options stage (only for a sign that passed; Python sim `research/sim/engine.py`, signal-driven entry)
- Arm B: two minutes after the event, sell the ATM iron fly after an IV spike up, buy the ATM straddle after an IV drop,
  same exits and stops as below.
- Arm A, up-jump: at t+2 minutes sell the ATM iron fly on the nearest weekly (wings 4 or 6 strikes out), exit after h
  (30 / 60) or 15:15, overall stop Rs 1,000 / 1,500. Down-jump arm: buy the ATM straddle, same exits, stop Rs 1,000.
- Cells: arm x h (2) x stop (2) x day group (tdte 0, tdte 1-4) = 8 per arm. SPA_c over every cell run.
- Twin: same entry at the same minute-of-day on jump-free days (the jump must add something).
- IS pick = best IS %/mo among cells with margin <= Rs 1L, IS worst day >= -3 %, week >= -5 %, >= 30 IS trades.

## Pass bar
- OOS >= +1.5 %/mo, OOS t >= 2, no day < -3 %, no week < -5 %, peak margin <= Rs 1 lakh, SPA_c p <= 0.10, the jump-free
  twin clearly worse, 2x-slippage rerun still positive. SENSEX (2025-09 on) reported, must not lose.
- Likely outcome: Nifty IV adjusts within 1-2 minutes (weekly options are the most traded contracts in the world), so
  the excess at h >= 15 is near zero and the spec fails at the gate.

## How to run (Strategy environment)
```
python3 research/hunt/round10_scout.py jump --deb <clean debashis dir>   # results/hunt/round10_scout_jump.json
# only if gate.pass:
python3 research/hunt/round10_scout.py jump-opt                          # results/hunt/round10_scout_jump_options.json
```
The script does not exist yet; the backtest session writes it from this spec.
