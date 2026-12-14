# round12_youtube_levels: four improved versions of the round 11 premium-level strategy, declared before any run

Owner: round 12 session, 2026-12-14. Status: spec only. Code: `research/hunt/round12_youtube.py levels`. Parent: `round11_youtube_math_levels`.

## What round 11 showed
- Hit rate of the real grid 0.518 vs placebo grid 0.525 IS (OOS 0.518 vs 0.510): the levels carry no information.
- Gross -0.65 points a trade IS (t -1.06, 1,367 trades), friction 3.44; the wrong-side control was not worse (+0.30), so the "side above the key level" rule adds nothing.
- Target (next half-step, +17 to +26 points) is smaller than the minimum stop (22 points): a payoff under 1:1 needs a hit rate above 50 %.

## Variants (base = round 11 main cell: K = average ATM premium at 09:20, step 0.45 K, buffer 4, min stop 22, max 3 trades, flat 15:15; each also run on the half-step-shifted placebo grid)
| id | change | reason |
|---|---|---|
| l1 | **side by spot direction**: CE if spot at 09:30 is above the 09:15 open, PE if below (skip if equal) | replaces the premium-above-K side rule that the wrong-side control showed carries nothing |
| l2 | **index-level grid**: K = 09:15 spot open, step s = 0.25 x the 09:20 ATM straddle (the market's expected move), trade the spot break of a level in the break direction through the ATM option; target next level, stop the level below (1:1); placebo shifted by s/2 | a different level estimate: expected-move bands on the index instead of premium bands; measured on the spot in points, friction converted at delta 0.5 |
| l3 | **exit = hold to 15:15** (no next-level target) on l1 | level target capped winners below the stop size; momentum, if any, lives in the tail; hit = trade > 0 |
| l4 | **morning only**: l1 with entries before 11:30 | afternoon long options pay theta without gamma; morning breakouts have the most time value and the strongest trending days (earlier rounds) |

## Gates (same as round 11; IS 2021-11..2024-12, OOS 2025-01 on)
1. Hit rate real minus placebo >= +5 points with two-proportion z >= 2 IS, and real > placebo OOS.
2. IS mean gross >= mean friction (l2: friction at delta 0.5, in index points), t >= 2, and OOS mean gross > 0.
12 cells in the whole round: a pass is clean only with IS t >= 2.64. Part B (options with costs, SPA) only if both gates pass.
