# round17_ideas (session-designed, round 17): three ideas from families not in TESTED_FAMILIES.md, gated against the option's own price

Written 2026-12-15 before any round-17 number was computed. No `round17_*` spec existed on the branch (checked at the start of the session).

## What round 16 changed in the method (so this is not "the same gate again")
Round 16 decomposed the calm-morning seller with a frictionless run (slippage 0, all costs 0, engine D0): in-sample the calm days earn about the same gross
per trade as busy and unconditional days (fly n4 Rs 36-155 vs 65-102 vs 46-101). The +0.33..+0.38 gap against India VIX is therefore already in the
option's own implied vol: a q measured against VIX can pass while the option market has priced the same thing. Every index gate in rounds 8-15 used VIX as the
benchmark. From here an idea has two gates:
- Gate Q (as before): q = ln(realised 09:20..15:15 / VIX-implied) tercile gap >= 0.06, t >= 2.5, Newey-West t >= 2.5, same sign in both IS halves and OOS; or signed return gap >= 15 bps.
- Gate F (new, primary): engine frictionless short fly n4 (sell ATM CE+PE, buy otm4 wings, exit 15:15, MTM stop Rs 1,500, 1 lot of 65, slippage 0 and costs 0)
  entered at 09:20 and at 12:30. On the side of the signal that IS data calls calm (lower mean q), mean gross Rs per trade >= Rs 400 in IS and in OOS, Welch t of that side
  against the other side >= 3.0 in IS, same sign in OOS. Rs 400 is the measured round-trip friction of this fly (D1 minus D0 divided by trades, about Rs 222 statutory
  plus Rs 165 slippage in round 16); gross below it cannot be traded whatever the t-stat.
An idea passes only if Gate F passes (Gate Q alone has been shown to be insufficient). Margin of the 4-leg fly in the engine is about Rs 1.39 lakh, so even a Gate F pass
needs a margin-feasible structure (two legs, Rs 76k) before it counts against the Rs 1 lakh limit; that is the next spec, not this one.

## Ideas
**A. leverage_state (drawdown / trend state as a volatility timer).** Signals known before the open: A1 = ln(close of D-1 / highest close of the previous 252 sessions);
A2 = 20-session return to D-1. Terciles from IS days only. Why this is new: TESTED_FAMILIES has VIX level/regime, EMA100/200 as a *direction* filter and realised-vol managed
sizing, but never the price-level state itself (distance from the 52-week high, the leverage effect: volatility rises when prices fall) as a timer for *own-price* option
selling. Prior: low, because VIX already carries the leverage effect; this tests whether the option's own price under- or over-reacts.

**B. last_half_hour (closing-session momentum).** Signal = ln(close 15:00 / close 14:30); targets = signed return 15:00 -> 15:29 of the same session and the next session's
overnight gap. Why this is new: TESTED_FAMILIES covers first-hour and morning-to-afternoon continuation, ORB and overnight momentum from the full-day move, but not the
penultimate-half-hour -> last-half-hour continuation documented for index ETFs and futures (Gao, Han, Li and Zhou 2018, "Market intraday momentum", J. Financial Economics;
cited from memory, not re-read this session). Prior: low (directional signals on Nifty give 2-9 bps against about 15 bps of friction); included because it is cheap and a
different horizon, with the 15 bps bar.

**C. geomagnetic (Kp/Ap).** Signal = ln(1 + Ap of the previous calendar day) from GFZ Potsdam (`kp.gfz.de`, daily Ap since 1932, public), terciles from IS. Why this is new: not in
the list; the lunar calendar (round 12), cricket mood (round 10) and Wikipedia attention (round 13) were the "mood" family, and a geomagnetic-mood link to equity returns/volatility
is published (Krivelyova and Robotti 2003, "Playing the field: geomagnetic storms and the stock market", Federal Reserve Bank of Atlanta WP 2003-5b; cited from memory, not re-read).
Prior: very low; included as a cheap coverage item with an exogenous, un-gameable signal, and counted in the multiplicity.

Rejected in design, with the reason: a "busy-morning long straddle" (the mirror of round 15) is not a new family and round 16's frictionless rows give it no support (IS busy short-fly
gross Rs 37-150 per trade, the same as unconditional, so a long has no frictionless edge to start from); an overnight calm-day strategy needs the Python overnight simulator and its
store (not restored here) and will be a separate spec if the user wants it.

## Tests counted and bars
Gate Q targets per signal: q, r_day, r_cc for A1, A2, C (9 tests) and r_last, r_gap for B (2) = 11. Gate F: 3 signals (A1, A2, C) x 2 entries = 6. Total 17 tests, Bonferroni two-sided 5 %
-> **clean bar |t| >= 3.2** (Gate F already uses 3.0 for IS and a sign check in OOS; a pass needs t >= 3.2 in IS). IS = ..2024-12, halves 2021-01 split as in rounds 12-15, OOS = 2025-01 on.
Controls for q as in rounds 13-15 (ln VIX 09:20, ln yesterday's realised, |gap|, Newey-West 5 lags).
Data: NIFTY 1-minute index and VIX to 2026-12-14; engine cache of NIFTY weeklies to the 2026-12-08 expiry; GFZ Ap file; no stock data needed.
