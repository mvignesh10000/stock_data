# round11_youtube_math_levels: buy the ATM option when its premium breaks a "math" level, target the next level

Owner: thread that read the math_trade_hub YouTube channel (2026-12-14). Status: spec only, not run. Sources and claims:
`round11_youtube_SOURCES.md`. Code to write: `research/hunt/round11_youtube.py levels A|B`.

## Source (as he says it in ZDonNIa5Ij4, 2026-11-19, translated from Tamil)
- Inputs: today's date, the nearest expiry, the index (NIFTY or SENSEX). "Show daily spot levels" gives one strike,
  the **09:15 at-the-money strike** (25200 in the example). He trades that strike's CE and PE all day ("only the 9:15
  ATM strike"; deep ITM traders can use it as a reference).
- On each premium chart the indicator draws a **key level** (the same number on CE and PE: 156 in the example), three
  levels above (H1, H2, H3; e.g. CE H1 226) and three below (L1, L2, L3), and dotted **mid-levels** halfway between
  levels. "Hard-coded to three levels; the market rarely goes beyond three in a day."
- Side: "first find which side is above the key level"; trade that option (the one whose premium is above the key
  level). Rare case both are below: "a different entry" (not explained; skip those days).
- No trades in the first 15 minutes ("market must settle").
- Entry: when the premium breaks a level or mid-level with a 5-minute close above it, or breaks the higher high made
  after reaching a level, or on a retest of the level from above. Buffer: Nifty 3-5 points, Sensex 10 points above.
- Target: the next level or mid-level up (his example entries: 209 -> 226, +17; 238 -> 264, +26; 279 -> about 300, +20).
- Stop: the low of the breakout candle, or the level below (the grey line), with a **minimum of 20-25 points**.
  On trending days, trail by 20-30 points after the first target, or move the stop to cost.
- No new entries after 15:00 ("volatile, it behaves like hero zero").
- The formula for the key level and the level spacing is never stated ("my mathematical calculation").

## Assumptions (to fill the unknown formula; each is a cell, not a hidden choice)
- Key level K = average of the ATM CE and ATM PE closes of the 09:15-09:20 bar (fits "the same number on CE and PE"
  and a key level near the opening ATM premium). Alternative K2 = the ATM CE (or PE) 09:15 open itself.
- Level step s: (a) s = c x K with c in {0.30, 0.45} (example: H1 226 vs K 156 is 0.45 K); (b) s = delta 0.5 x one
  daily sigma of the index from India VIX at 09:15, i.e. 0.5 x spot x VIX/100 / sqrt(252), scaled by sqrt of the
  fraction of the session left (falls back to the previous day's close VIX if the minute VIX is missing).
  Levels H_n = K + n s, L_n = K - n s (n = 1..3), mid-levels at half steps.
- Breakout rule used: first 5-minute close (09:30 bar on) above the next level or mid-level above the current
  premium, by the buffer (Nifty 4 points, Sensex 10). Retest entries are left out (not mechanical enough).

## Why this is new / overlap with TESTED_FAMILIES
New: levels are drawn on the **option premium** from the 09:15 ATM premium, and the side is chosen by which premium is
above its key level; the trade is a long option, level to level, all day with several entries. Nearest tested families:
round numbers on the index (C, round_levels, fail), CPR / value area / pivots (round 10, fail), ORB (C, fail). Those
use index price levels; none used premium-based levels or the "which side is above the key" rule. If the levels are
just a fixed fraction of the opening premium, then in index terms they are a volatility-scaled grid around the open,
so a pass would have to come from momentum through those grid lines; that is what Part A tests.

## Part A, gate (no costs; decide before Part B)
Data: NIFTY option 1-minute cache (`data/cache/nifty_5y.bin`, 2021-11..2026-11) through `research/sim/engine.py`
(`ctx.px`, `ctx.atm`) as `trader_sim.py` does; SENSEX cache 2025-09 on as the twin.
For every signal (each cell): mid-price premium path after entry, to the target (next level), stop (the level below
or 20 points, whichever is further) or 15:15.
1. **Level-to-level hit rate vs a placebo.** Hit = target before stop. Compute the same on a placebo grid shifted by
   half a step (same s, levels at K + (n+0.5) s). The claim "levels are respected" says real > placebo.
   Gate: in IS 2021-11..2024-12, real hit rate minus placebo >= 5 points with a two-proportion z >= 2 for the main
   cell (K, s = 0.45 K), and real > placebo in OOS 2025-26 (sign only).
2. **Gross expectancy.** Mean gross points per trade (target/stop/15:15 exits, mid prices) >= 2 x round-trip
   friction in points (2 x (2 x max(0.5 % premium, 0.10)) plus Rs 40 / lot size), IS t >= 2, and > 0 OOS.
3. Side rule check: the same breakout rule on the option **below** its key level (the side he says to avoid) must do
   worse than the chosen side in IS; if it does as well, the side rule adds nothing (report, not a gate).
If gate 1 or 2 fails, stop and log: the levels carry no information beyond a premium breakout.

## Part B, options with costs (only if Part A passes)
Rs 1 lakh, 1 lot (65 NIFTY, 20 SENSEX), long options only (margin = premium paid, about Rs 6-15k).
Cells (12): K {avg, own open} x step {0.30 K, 0.45 K, VIX sigma} x exit {fixed next level, trail 20 points after first
target}. Max 3 entries a day, no entry after 15:00, flat by 15:15, skip days when both premiums are below K at 09:30.
Daily stop: stop trading for the day after Rs 2,000 loss (2 %); the per-trade stop is the level below with a 20-point
minimum, so per-trade risk is about Rs 1,300-1,600 on NIFTY (1.3-1.6 %, inside the user's 1-2 %).
Fills and costs as HANDOFF section 1. 2x slippage rerun for the pick.

## Pass bar (declared before any run)
Walk-forward: IS 2021-11..2024-12, OOS 2025-01 on. IS pick = best IS %/month among the 12 cells with IS worst day
>= -3 %, worst week >= -5 %, >= 100 IS trades. OOS: >= 3 %/month, t >= 2, worst day >= -3 %, no week below -5 %,
2 of its 3 neighbours positive OOS, SENSEX twin not losing (2025-09 on), still positive at 2x slippage, SPA_c p <= 0.10
over the 12 cells (`round3_snoop.py`).

## What a result means
A Part A fail says his levels behave like any half-step-shifted grid: the "maths" adds nothing a chart line would not.
A pass with a Part B fail says the levels are real but premium buying friction eats them (as in rounds 5 and 9).
