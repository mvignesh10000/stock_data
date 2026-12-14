# round11_youtube_orb_confirm: 5-minute ORB on NIFTY, confirmed by the opposite option breaking down, buy the ITM option

Owner: thread that read the math_trade_hub YouTube channel (2026-12-14). Status: spec only, not run. Sources and claims:
`round11_youtube_SOURCES.md`. Code to write: `research/hunt/round11_youtube.py orb A|B`.

## Source (as he says it in 8o5eO5-e0lo, 2026-07-13, "MTH-Options V2", translated from Tamil)
- Indicator setting: pick the NIFTY weekly expiry. It prints two strikes with a reference premium each (his example:
  a 23900 CE with value 100 and a 24200 PE with value 155, i.e. a call and a put each about 150 points in the money
  around a spot near 24050). How the values are computed is not stated.
- Range: the first 5-minute candle of NIFTY spot, 09:15-09:20.
- Upside case: spot breaks the 5-minute high. Then watch the **opposite** option (the put). Mark its reference line.
  Confirmation: the put's premium closes clearly below the line (e.g. 140 vs 155), comes back up to retest the line
  from below and is rejected. Entry: when the put breaks its recent swing low with a candle close, **buy the call** at
  the next candle's open (his example about 260).
- Exit: the previous swing high of spot, or trail; his example captured about 80 premium points.
- Mirror for a downside break (watch the call, buy the put).
- "Works best on Monday and Tuesday" (NIFTY weekly expiry is Tuesday from Sep 2025).

## Assumptions (unknown parts; each is a cell or a named choice)
- Strikes: the call and the put 150 points in the money from the 09:20 spot, rounded to 50 (`ITM150`); also ATM as a
  cell (`ATM`).
- Reference line of the opposite option: (r1) the low of its own 09:15-09:20 bar for an upside break (high for a
  downside break, on the call), or (r2) its 09:20 close. "Closes clearly below" = a **5-minute close**
  at least 5 % below the line.
- Retest = a later 5-minute high within 2 % of the line (or above it) that closes back below it; then entry when a
  5-minute close is below the lowest close since the confirmation (the "swing low"). Window: signals from 09:20 to
  13:30, one trade a day, first break only.
- Stop: the opposite option closing back above the reference line (equivalently, spot back inside the range), or a
  premium stop of 25 % on the bought option, whichever first. Exits: target = 2 x the initial risk in premium, or a
  trail of 20 premium points once in profit by 20, else 15:15.

## Why this is new / overlap with TESTED_FAMILIES
Overlaps C (opening-range breakout: pre-hunt R10/R11, round 9 orb_sell: the break drifts about +4-5 bps, short of the
8-15 needed) and C (morning trend -> afternoon, the near miss). New here: a **5-minute** range (the round 9 test used
15 and 30 minutes) and a **break-retest-continue confirmation read off the opposite option's premium**, which adds
the put's IV move to the spot move. If confirmation adds nothing, this reduces to a plain 5-minute ORB, which is the
control arm below.

## Part A, gate (no option costs; outcome measured on the index)
Data: NIFTY 1-minute spot (`data/r13/idx_min.parquet`) for the outcome and the plain-ORB control; option premiums from
`data/cache/nifty_5y.bin` (2021-11..2026-11) via `research/sim/engine.py` for the confirmation. SENSEX twin 2025-09 on.
For every signal: index move from the entry bar's open to 15:15, signed in the trade's direction, in bps; and the
same to the first of stop / target, converting the premium stop and target to their spot times.
Control: plain 5-minute ORB (first 5-minute close beyond the 09:15-09:20 range, enter next bar, same exits).
Gates, IS 2021-11..2024-12:
1. Confirmed signals: mean signed move to 15:15 >= +15 bps (the buying friction in TESTED_FAMILIES) with t >= 2, for
   the main cell (ITM150, r1, all days) or its Mon/Tue cell, counting both as tried.
2. Confirmed minus control >= +5 bps (paired on days with both signals, t >= 1.5): the confirmation must add something.
3. OOS 2025-26: confirmed mean > 0 (sign only).
If 1 or 2 fails, stop and log: the setup is the ORB family again.

## Part B, options with costs (only if Part A passes)
Rs 1 lakh, 1 lot (65 NIFTY, 20 SENSEX), long options only (an ITM150 NIFTY option costs about Rs 13-20k; margin is the
premium). Cells (16): strike {ITM150, ATM} x reference {r1, r2} x days {all, Mon/Tue (DTE 0-1)} x exit {2R target,
20-point trail}. Per-trade loss capped by the 25 % premium stop (about Rs 1,000-2,000 a lot, 1-2 % of capital).
Fills and costs as HANDOFF section 1; 2x slippage rerun for the pick.

## Pass bar (declared before any run)
Walk-forward IS 2021-11..2024-12, OOS 2025-01 on. IS pick = best IS %/month among the 16 cells with IS worst day
>= -3 %, worst week >= -5 %, >= 40 IS trades. OOS: >= 3 %/month, t >= 2, worst day >= -3 %, no week below -5 %,
2 of 3 neighbours positive OOS, SENSEX twin not losing, positive at 2x slippage, SPA_c p <= 0.10 over 16 cells.

## What a result means
A gate-2 fail closes this channel's ORB indicator as a re-skin of the opening-range breakout already tested.
