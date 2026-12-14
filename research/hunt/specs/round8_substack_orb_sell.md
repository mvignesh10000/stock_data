# round8_substack_orb_sell: sell the ATM option against a 30-minute opening-range break, expiry day and the day before

Owner: thread from the Quantinuous Substack read (2026-12-14). Status: spec only, not run. Code to write:
`research/hunt/round8_substack.py orb A|B`.

## Source (claims, unverified)
Quantinuous.net, "Nifty Opening Range Breakout (ORB) Strategy That Actually Works | 6+ Years", 2026-12-13,
https://quantinuous.substack.com/p/nifty-opening-range-breakoutorb-strategy . Rs 10 lakh account, Dec 2020 to 2026,
after costs, as stated in the post:
- Futures, 15-min range: 1,451 trades, -Rs 5.45 lakh. Futures, 30-min range: -Rs 2.95 lakh, win rate 46.2 %.
- ATM option buying, 30-min range, 30 % premium stop: 1,411 trades, -Rs 1.96 lakh, win rate 29 %.
- ATM option **selling**, 30-min range, 50 % premium stop, all days: 1,411 trades, +Rs 12.16 lakh, PF 1.12, Sharpe 0.72,
  max DD Rs 5.21 lakh (21.8 %).
- Same, **0 DTE and 1 DTE only**: 596 trades, +Rs 12.48 lakh, PF 1.37, Sharpe 2.03, max DD 9.8 %.
The post gives no profit target, no exit time and no rule for a second break on the same day. The 0/1 DTE filter was
chosen after the all-days run, so it is a hindsight cell and is counted as one of the cells tried here.

## Overlap with earlier work
Pre-hunt: ORB buying and ORB credit spreads lost after costs in every block (EXPERIMENT_LOG v16: "ORB 0.57-1.02 /
0.61-0.97 / 0.60-0.90"; gross PF 1.15-1.29 with zero costs). An expiry-day ORB directional hedged spread made Rs 43k,
PF 1.42 at Rs 3 lakh (WINNING_STRATEGIES.md). Round 1 trader_gng used the same 09:15-09:45 range with 1-minute closes and
the gap's direction. New here: the 5-minute close trigger, selling the ATM option on the side the break protects, the
0/1 DTE filter, and sizing for Rs 1 lakh.

## Rules (as the source states them; gaps filled and named)
- Underlying NIFTY spot (SENSEX as the twin, 2025-09 on only). Range R = high and low of 09:15 up to 09:45 (R30) or
  09:30 (R15), from 1-minute high/low.
- Signal: the first 5-minute bar (09:45-09:50, 09:50-09:55, ...; for R15 from 09:30) whose close is above R high
  (bullish) or below R low (bearish). Checked up to the 14:30 bar; no signal after that (gap filled: the source gives
  no cut-off).
- Trade at that bar's close: bullish -> sell the ATM put; bearish -> sell the ATM call. Nearest expiry (on a 0 DTE day,
  the contract expiring today).
- Stop: buy back when the short option's 1-minute close is >= 1.5 x the entry premium (50 % stop).
- Exit: 15:15 (gap filled: the source gives none). One trade a day; no re-entry after a stop (gap filled).
- DTE counts trading days to the contract's real expiry from the cache (expiry moved from Thursday to Tuesday in
  Sep 2025; holidays shift it). 0 DTE = expiry day, 1 DTE = the trading day before.

## Part A, index pre-check (gate; no options, no costs)
On NIFTY 1-minute spot (data/r13/idx_min.parquet, 2015 on), for every signal: the index move from the signal bar's close
to 15:15, signed in the break's direction, in bps; and the adverse excursion (worst signed move before 15:15).
Report by range {R15, R30} x days {all, 0/1 DTE}, for 2015-20, 2021-24 (IS) and 2025-26 (OOS). Before 2021-11 the DTE
filter uses the weekly Thursday expiry with holidays inferred from gaps in the minute file.
Short ATM pays when the index does not reverse through the strike, so the gate is on continuation:
1. In IS 2021-24, mean signed move >= +8 bps with t >= 2 for R30 0/1 DTE (the source's pick), and > 0 in 2015-20.
2. The signed move is > 0 in OOS 2025-26 (sign only).
3. Share of signals that end (15:15) on the wrong side of the entry by more than 0.3 % <= 25 % (a 0.3 % reversal on an
   ATM short on expiry day is about a 50 % premium stop).
If gate 1 fails, stop and log: the break carries no drift, and the source's profit, if real, came from premium decay
alone, which earlier rounds already found does not survive costs intraday (HANDOFF section 5e).

## Part B, options (only if Part A passes)
Rs 1 lakh, 1 lot (65 NIFTY, 20 SENSEX). A naked ATM short on expiry day needs about Rs 1.1-1.5 lakh margin with the 2 %
expiry ELM, so the source's naked version is reported but cannot pass; the tradeable cells add a wing.
Cells (16): range {R30, R15} x days {0/1 DTE, all} x structure {naked (report only), wing 100, wing 200, wing 100 +
Rs 2,000 trade cap}. Wing = long option of the same type `w` points further out of the money, bought and sold with the
short. The 50 % stop is on the short leg's premium; the cap closes both legs when marked loss reaches Rs 2,000.
Run in the Python sim (`research/sim/engine.py`, as trader_sim.py does) or the engine if it can take a 5-minute
trigger; fills and costs as HANDOFF section 1. SENSEX twin for every cell, 2025-09 on.

## Pass bar (declared before any run)
Walk-forward: IS 2021-11..2024-12, OOS 2025-01 on. IS pick = best IS %/month among the 12 tradeable cells with margin
<= Rs 1 lakh, IS worst day >= -3 %, worst week >= -5 %, >= 30 IS trades. The pick must, out of sample:
OOS >= 3 %/month (the user's target), OOS t >= 2, worst day >= -3 %, no week below -5 %, peak margin <= Rs 1 lakh,
2 of its 3 neighbours (other wing, other range) positive OOS, SENSEX twin not losing, still positive at 2x slippage,
and SPA_c p <= 0.10 over all 16 cells (`round3_snoop.py`).

## What a result means
A pass at wing 100 would say the source's edge survives the hedge and the costs it reported. A Part A fail or a
negative wing-100 cell joins the pre-hunt ORB results: the family is closed.
