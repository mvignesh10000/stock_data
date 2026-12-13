# round6_round_levels: do round Nifty levels (every 100 points) stop or speed up the index?

Owner: risk specialist, round 6. Research only: no orders, no `main`, no pull request.

## Why this is a new source of edge
No round has used price levels. Many traders put orders at round numbers: limit orders and stops cluster at levels
like 26,000 or 26,100, and the option strikes with the most open interest sit at multiples of 100. Two effects follow
in the FX literature (Osler 2000 and 2003, Federal Reserve Bank of New York; from memory, not re-read this round):
prices tend to stall or bounce at round levels more often than at other levels, and when a round level breaks, stop
orders behind it make the move run further. Nifty is heavily traded by retail clients, who are likelier to use round
levels. If the effect exists here, it is a source unrelated to time of day, calendars, volatility premium or positioning.

## Data: only what the Strategy env already has
NIFTY 1-min spot from the research/sim store, 2021-11..2026-11. No option data is needed for Step 1.

## Step 1: pre-check (no trades, no costs): research/hunt/round6_risk_study.py
Event rules (fixed before any result), 09:30-14:45 only:
- touch: the 1-min close comes within 3 points of a level L (a multiple of 100), having been at least 30 points away
  30 minutes earlier; only the first touch of each level each day. Side = the side it came from.
- break: within 30 minutes after a touch, the close goes 10 points through L.
- Forward move after 15, 30 and 60 minutes, in bps, signed as a bounce (away from L) for touches and as a continuation
  (through L) for breaks.
- Control: the same rules at off-round levels (100n + 37 and 100n + 63), on the same days.
Gate for each kind x horizon (6 cells): round minus control, averaged per day, >= 8 bps with t >= 3 before 2025 and
> 0 from 2025 on. Levels at multiples of 500 are reported apart (report-only).

## Step 2 (only cells that passed): `round6_risk_study.py --step2 levels`
The same rules run live (each minute sees only data up to that minute). At the event minute, buy 1 lot of the ATM CE or
PE in the bounce (touch) or continuation (break) direction, on the first expiry after today. Exit after the cell's
horizon or at a whole-position stop of Rs 1,000 or Rs 1,500. Levels: every 100, or only every 500. Long options only;
margin is the premium. Output results/hunt/round6_risk_sim.json, cells "R6L <kind> h<min> l100|l500 sl<sl>".
Costs matter here: one ATM buy and sell costs about Rs 110 round trip, roughly 3-4 bps of Nifty for a 0.5 delta lot,
so a cell needs a move well above the 8 bps gate to survive.

## Pass bar (the hunt's usual bar)
Fit 2021-11..2024-12, OOS from 2025-01. PASS needs OOS >= +1.0 %/mo with t >= 2, limits held (margin <= Rs 1L, no day
below -3 %, no week below -5 %), the neighbour stop or level setting also positive OOS, and Hansen SPA p <= 0.10 over all
R6L cells (research/hunt/round3_snoop.py).
