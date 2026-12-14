# round13_monthly_expiry: is the monthly-expiry day (last expiry of the month) different from a plain weekly expiry for a seller?

Owner: round 13 session. Code: `research/hunt/round13_ideas.py monthly`.

## Why this is new
Round 8 expiry_cycle and round 6 cross_expiry looked at the day-of-cycle (T-1 dip, T+1 bounce) and SENSEX versus NIFTY; the expiry-day fly and straddle (Strategy B, round 1-3) were tested over all weekly
expiries together. The monthly expiry carries the contracts that carry most positions (monthly futures and options expire with it), so the closing 15:15-15:30 and the day's realised/implied ratio could differ. Nobody has split the
expiry-day sample by monthly versus weekly.

## Source
None cited; an exchange-structure idea and an inference. The contrary expectation is that the split is noise.

## Signal and gate
Expiry days 2021-11 to 2026-11 (the nearest expiry equals the session date, from the sim store); monthly = the last expiry of its calendar month.
Targets: q (09:20-15:15 realised over VIX-implied) and the gross short ATM straddle 09:20 -> 15:15 in bps of spot (mid closes).
Gate: monthly minus weekly q |diff| >= 0.10 with |t| >= 2.5 and the straddle gross diff >= 4 bps with |t| >= 2 (the traded side makes >= 4 bps gross), same sign in both IS halves (split 2023-07) and OOS.
n is small (about 38 monthly days IS), so a pass would need a large effect.
