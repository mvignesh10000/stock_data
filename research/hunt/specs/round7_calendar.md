# round7_calendar: sell this week's straddle, buy next week's at the same strike (the front of the variance curve)

## Source and why it is new
- Dew-Becker, Giglio, Le & Rodriguez, "The price of variance risk", Journal of Financial Economics 123(2), 2017, 225-250
  (abstract, pure.psu.edu): "it was costless on average to hedge news about future variance"; "Only unexpected, transitory
  realized variance was significantly priced." US data 1996-2014.
- So the premium sits in near-dated variance; a later-dated option mostly carries the unpriced part. A calendar (short near,
  long next weekly, same strike) keeps the near premium and offsets much of the market-wide vol repricing that hurt every
  naked short in rounds 1-6 (round-6 vix_runs and round-5 straddle studies show IV level moves are where sellers lose).
- Rounds 1-6 always used one expiry per position (round2_two_expiry traded NIFTY and SENSEX expiries, not a time spread).
  No calendar or diagonal spread has been tested.
- Bhat et al. (JFM 2024, round 5) put the sellers' premium overnight, so the primary cell holds overnight.

## Rules (research/hunt/round7_quant.py calendar, Python simulator, NIFTY, 1 lot each leg)
- At entry: ATM strike k; buy CE k and PE k on the next weekly, then sell CE k and PE k on the nearest weekly.
- Cells (hold x near tdte at entry): night 15:15 -> next session 09:20 with tdte 2, 3, 4; day 15:15 -> next 15:15 with
  tdte 2, 3; session 09:20 -> 15:15 with tdte 1, 2, 3. The near short is never open on its expiry day (that day adds 2 % ELM
  per short lot and would break Rs 1 lakh).
- Stop: whole position open P&L <= -Rs 2,000 (checked each minute; an overnight gap fills at the first bar).
- Margin (simulator's approximate SPAN + 2 % exposure on both shorts): about Rs 60k at NIFTY 20,000 in the synthetic test,
  so about Rs 75-80k at today's level. A cell whose peak margin exceeds Rs 1 lakh fails.

## Pre-declared protocol
1. Primary cell, fixed now: night tdte 2. The other 7 are reported; a non-primary cell can pass only through step 2.
2. SPA_c (stationary bootstrap, block 4) over the 8 cells on IS days (to 2024-12) must give p < 0.10 for any cell other
   than the primary to be considered; the primary needs IS t >= 2 on its own.
3. OOS (2025-01 on) bar: >= +1.5 %/month, t > 2, no day below -3 %, no week below -5 %, peak margin <= Rs 1 lakh.
4. Context (no pass/fail): per-trade mean IS and OOS for every cell in results/hunt/round7_calendar_summary.json.
5. NIFTY only (the SENSEX cache starts 2025-09, so it has no IS period).

## How to run
`python3 research/hunt/round7_quant.py calendar` (needs data/sim). Tested end to end on made-up data only.
