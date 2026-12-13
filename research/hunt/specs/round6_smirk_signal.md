# round6_smirk_signal: does the shape of the Nifty option smile say where the index goes next?

Owner: risk specialist, round 6. Research only: no orders, no `main`, no pull request.

## Why this is a new source of edge
Rounds 1-5 used option prices to sell premium (skew premium in quant_expiry_put_skew, VRP filters, term slope) and used
option positioning as a signal (OI flow, PCR, dealer gamma, FII/client OI). None used the implied-volatility smile as a
directional signal. This spec reads the smile's tilt: how much more the market pays for downside than upside protection.
- Pathak & Mitra 2019, "Predictability and predictors of volatility smirk: a study on index options" (Business: Theory
  and Practice, Indian index options): "Smirk predicts marginal returns and the predictability is robust to the control
  of major" factors. That is their claim; the sign and size are not checked by us.
- What we already know against it: VRP does not predict next-month Nifty returns (youngmoon8 India VRP study,
  2016-2024: beta 0.145, p 0.32, 66 months), so the slower, level-based version has failed elsewhere. This spec tests
  short horizons (rest of day, next session, close to close), where the smirk's information would act if it exists.

## Data: only what the Strategy env already has
NIFTY research/sim store (1-min spot and option chains, 2021-11..2026-11) and research/sim features (expiry, tdte).
IVs come from option closes by Black-Scholes, r = 0 (research/hunt/round4_gates.py `ivol`), on the nearest weekly with
1+ trading days left (expiry days are skipped: a 0DTE smile is mostly noise).
- rr = IV(put nearest 1.5 % OTM) - IV(call nearest 1.5 % OTM)   (risk reversal)
- sk = IV(put nearest 1.5 % OTM) - IV(ATM, from the OTM side)     (put smirk)
Read at 09:20, 11:00 and 15:15.

## Step 1: pre-check (no trades, no costs): research/hunt/round6_risk_study.py
Signals, all built from data up to the reading time:
- z_rr, z_sk: the 15:15 value as a z-score against the previous 60 sessions -> targets r_c2c (15:15 to next 15:15) and
  r_next_sess (next session 09:20 -> 15:15). Gate 25 bps.
- d_rr, d_sk: change in the 15:15 value from the day before -> same two targets. Gate 25 bps.
- i_rr, i_sk: change from 09:20 to 11:00 the same day -> r_am_pm (11:00 -> 15:15). Gate 8 bps.
For each of the 10 signal/target pairs: quintile cuts from 2021-11..2024-12 only; spread = mean target in the top
quintile minus the bottom quintile. PASS needs |IS spread| >= its gate with |t| >= 2.5, the same sign from 2025-01 on,
and the OOS spread at least half the IS spread. The direction (which quintile to buy) comes from the IS sign only.
10 pairs tested, so expect one false |t| >= 2.5 about 1 time in 8 by luck: a lone pass needs Step 2 and SPA to stand.

## Step 2 (only pairs that passed): `round6_risk_study.py --step2 smirk`
On a signal day (top or bottom IS quintile), buy 1 lot of the ATM CE (expected up) or PE (expected down) on the first
expiry after the exit day: r_c2c enters 15:15 and exits 15:15 next session (overnight hold, Python sim);
r_next_sess enters 09:20 next session, exits 15:15; r_am_pm enters 11:00, exits 15:15. Whole-position stop Rs 1,000 or
Rs 1,500. Long options only: margin is the premium (about Rs 6-13k), and the stop keeps a day near -1 to -1.5 %.
Output results/hunt/round6_risk_sim.json, cells "R6S <signal> <target> sl<sl>".

## Pass bar (the hunt's usual bar)
Fit 2021-11..2024-12, OOS from 2025-01. PASS needs OOS >= +1.0 %/mo with t >= 2, limits (margin <= Rs 1L, no day below
-3 %, no week below -5 %), the neighbour stop setting also positive OOS, and Hansen SPA p <= 0.10 over all R6S cells
(research/hunt/round3_snoop.py). Sensex is context only (no data before 2025-09).
