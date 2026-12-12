# round3_mbig: Strategy M's overnight signal, big-move days only, risk capped by the structure

**What round 2 taught (trader view).** Every practitioner idea we copied failed for one of three reasons:
1. **Friction beats a thin edge.** Gap-and-Go earns Rs 44-139 a trade at engine costs (round2_why); the SAR signal
   earns about Rs 120 a flip in spot points before any costs (round2_sar_signal, PF 1.36, 1,316 flips); the trailing
   straddle's profit is all exact fills and missing taxes. Practitioners on Reddit say the same (u/thippesh7: intraday
   option setups "almost all die on costs").
2. **Overnight shorts carry gaps that break -3 % a day / -5 % a week** (SAR spread day -12 %, strangle day -12 to -27 %).
3. **One Nifty lot is a big unit for Rs 1 lakh**, so "1-2 % risk per trade" only holds if the structure caps the loss.

So the next idea has to have (a) a large edge per trade, so few trades and friction matters less, (b) a loss capped by
the structure, near Rs 3k, not by a stop that a gap can jump, and (c) an effect that holds out of sample.

**The candidate.** The one effect this repo found in every year 2017-2026 on two option datasets and in 11 of 12 years of
index data: the day's direction carries overnight (STRATEGY_M_CARD.md, t = 3.5 on 2,912 index nights). The card also
says the edge **grows with the size of the day's move** (monotonic). Round 15 tested M as narrow overnight credit
spreads, but only at the 0.3 % threshold, where the edge per night (about 8 bp, ~2 points) is far below friction
(~4 points per round trip): -0.2 to -0.5 %/month. This spec asks whether trading **only the big-move days** lifts the
edge per night above friction while the spread caps the loss.

## Rules
- Signal at 15:19: r = spot(15:19) / spot(09:20) - 1. Trade only if |r| >= `thr` and the 5-day trend agrees (spot above
  the close 5 sessions ago for an up day, below for a down day). No trade on expiry-day evenings.
- Up day: sell the ATM put, buy the put `width` points lower. Down day: mirror with calls. Nearest weekly with >= 1 day
  left. Entry 15:20, exit 09:20 next session, no stops. 1 lot.
- Max loss per night = (width - credit) x 65: about Rs 1.6k at w50, Rs 3.5k at w100, Rs 5.5k at w150.
- Reference rows: the same signal with the 3 % wing (M-safe structure) and the round-15 0.3 % row.

## Code
`research/hunt/round3_mbig.py` (reuses `research/r13/mom.py` MOM, the class behind Strategy M and round 15).
- Part A, index only: overnight points in the signal's direction by |r| bucket (0.3-0.6, 0.6-0.8, 0.8-1.0, 1.0-1.5,
  1.5+), with and without the 5-day filter, expiry evenings excluded, split 2021-23 / 2024-26, with t-stat and worst
  night. Run this first: it costs no option assumptions.
- Part B: thr {0.6, 0.8, 1.0, 1.2} x width {50, 100, 150} plus the 3 % wing at each thr, plus the 0.3 % w100 reference
  (17 configs). Output results/hunt/round3_mbig.json for risk_overlay.py.

## Pass bar (declared before the run)
- Part A: mean overnight points rise with |r| and the bucket(s) traded average >= 8 points (2x friction) in both halves.
  If not, stop: Part B cannot work.
- Part B: walk-forward split 2025-01-01; the IS-picked config >= +1.5 %/month OOS, worst day > -3 %, worst week > -5 %
  (with the weekly kill switch), peak margin <= Rs 1 lakh, and at least 2 of its 3 neighbours (next thr, next width)
  positive OOS. Also report trades per month: expect 2-6, so even a pass will be a small monthly number.
- Wide wings before 2024 are sparse (Dhan data), so the 3 % wing rows are 2024-26 only; the w50-w150 spreads use ATM
  and near strikes, which Dhan's current-week ATM +/-10 covers.

## If it fails
Then the evidence across three rounds says no Nifty options strategy we can find meets all three limits at once on Rs
1 lakh: intraday edges are smaller than friction, and the overnight edge (the only robust one) only clears friction with a
structure whose worst night is beyond -3 %. That would be a finding to put to the user: which limit to relax (capital,
day stop, or the target), rather than more strategy hunting.
