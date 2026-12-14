# round12_youtube_orb: four improved versions of the round 11 5-minute ORB (5 cells), declared before any run

Owner: round 12 session, 2026-12-14. Status: spec only. Code: `research/hunt/round12_youtube.py orb`. Parent: `round11_youtube_orb_confirm`.

## What round 11 showed (the reason for every variant)
- Plain 5-minute ORB: no drift (IS +0.25 bps, t 0.10, n 771; OOS +0.13).
- Confirmed (retest) version on its 213 IS signals: +1.75 bps against +12.9 bps for the plain break on the same days. The days were good
  ones, but the confirmation made the entry later, so the move happened before the entry. The filter selected the move and then missed it.
- So the question is whether a filter known AT the break bar (no delay) or a different horizon finds days where the break has drift.

## Variants (all measured on the NIFTY index: signed move in bps from the next bar open after the break close; first break per day only)
| id | change | reason |
|---|---|---|
| o1a | **instant confirm, r1**: at the break bar close, the opposite ITM150 option already closes >= 5 % below its 09:15-09:20 low (up break; high for a down break) -> enter at once | confirmation without the retest wait that cost round 11 about 11 bps |
| o1b | instant confirm, **r2**: same with the line = that option's 09:20 close | the second reference of round 11 |
| o2 | **gap-aligned**: break direction = sign of the opening gap (09:15 open vs the previous close) | a break against the gap is a gap fill, not a trend; fixed rule, no threshold |
| o3 | **narrow range**: first 5-minute range in bps < median of the previous 20 days' first-5-minute ranges | compression before expansion; causal 20-day median, no fitted number |
| o4 | **exit at 12:30** instead of 15:15 | earlier rounds found morning trends continue into midday and fade after; the 12:30 horizon is the one the repo already uses for the paper trade |

## Gates (same as round 11 Part A; IS 2021-11..2024-12, OOS 2025-01 on)
1. IS mean signed move >= +15 bps with t >= 2 (the buying friction in TESTED_FAMILIES).
2. IS mean minus the plain ORB on **all** break days at the same horizon >= +5 bps, Welch t >= 1.5 (the filter must add something; round 11 paired on the same days, which is zero for a no-delay filter).
3. OOS mean > 0 (sign only).
Multiple tries: 5 cells here, 12 in the whole round; a pass counts as clean only with IS t >= 2.64 (Bonferroni over 12, two-sided 5 %). Options (Part B of round 11) only if all three gates pass.
