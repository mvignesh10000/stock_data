# round4_event_crush: sell the volatility that scheduled announcements inflate, measured against a matched non-event day

Owner: risk specialist, round 4. Research only: no orders, no `main`, no pull request.

## Why this is a new source of edge
Rounds 1-3 sold premium on ordinary days and expiry days, and bought the 12:30 trend. All of those draw on the same
daily pattern. This spec draws on a different one: option prices rise into a known announcement and fall right after it
(an "IV crush"), whatever the direction of the move.
Evidence read on 2026-12-13 (published figures, not checked by us):
- EzyOptions, 2019-2026: on RBI policy days (48) India VIX fell on 69 % of them (median -1.68 %), average Nifty move 0.71 %.
  On Fed decisions (63) VIX fell on 59 % (median -0.72 %), average move 0.90 %. On Budget days (8) VIX fell on all 8
  (median -8.18 %), average move 1.06 %.
- Budget 2026: India VIX went 13.63 -> about 15.2 -> 11.94 within a week (RupeeCase and OIData reports).
The open question is whether the crush is bigger than the move it pays for, after costs, at our size. A matched control
day answers that: if the same trade earns as much on an ordinary day, the event adds nothing.

## Event dates: research/hunt/round4_events.csv
RBI policy (10:00 IST, 36 dates 2021-2026; the 4 May 2022 surprise hike is marked `rbi_unscheduled` and not traded),
FOMC decision dates (48; US evening, so India reacts the next session), Union Budgets (6) and the 2024 election result.
Dates come from rbi.org.in press releases, strota.in and federalreserve.gov. The 2025 Saturday and 2026 Sunday Budget
sessions may be missing from the data store; they are then skipped, not moved.

## Rules (NIFTY, 1 lot = 65; Sensex is left out because its data starts in Sep 2025)
Structure: iron fly. Sell ATM CE and ATM PE, buy CE at ATM + `w` and PE at ATM - `w` (buys placed first), all on the
first expiry after the exit day, so no short is open on its own expiry day and the 2 % expiry ELM never applies.
Skip the trade if its maximum loss, (w - net credit) x 65, is above Rs 2,800. Optional overall stop `sl` on the
open P&L. One trade per event. No re-entry.
- India arm (RBI, Budget, election): enter at `e` on the event session, exit at `x` the same day.
- FOMC arm: enter 15:15 on the last session on or before the US decision date, exit at `x` on the next session.
- Control for every trade: the same rules 5 sessions earlier (or 5 later if that clashes), on a session at least 3
  sessions from any event in the file.

Margin: two shorts on a non-expiry day, width-capped, about Rs 75k (round 2 estimate), so the trade fits Rs 1L alone.
It does not fit alongside another short position on the same day.

## Grid (research/hunt/round4_risk_sim.py, 132 runs with the TOM spec, controls included)
India: w {100, 150, 200} x e {09:25, 09:45} x x {10:30, 11:30, 15:15} x sl {none, 1500}  (36 + 36 controls)
FOMC: w {100, 150, 200} x x {09:20, 09:45, 10:30} x sl {none, 1500}  (18 + 18 controls)
The skip rule will drop many w150/w200 trades; the run reports trades per cell, so that is visible.

## Run
    python3 research/hunt/round4_risk_sim.py            # needs data/sim (research/sim/store.py)
Writes results/hunt/round4_risk_sim.json ({name: [[date, pnl, margin], ...]}, for research/hunt/risk_overlay.py) and
results/hunt/round4_risk_summary.json (per trade: n, mean, t, worst, control mean, event minus control; all / before
2025 / from 2025).

## Pass bar (fixed before any result)
A cell passes only if all hold:
1. Mean net P&L per trade > 0 and event minus control > 0 in both halves (split at 2025-01-01).
2. t-stat of per-trade P&L >= 2.0 over all trades, and at least 20 trades.
3. Its neighbours (one step in w, e or x) are also positive in both halves in at least 60 % of cases.
4. Limits: no trade below -Rs 3,000, peak margin <= Rs 1L.
With only about 40 trades per arm, one cell passing in a 54-cell grid is weak; also report the White reality check
p-value with research/hunt/round3_snoop.py over the 54 event cells.
If it passes, it is a sleeve, not a whole book: about 1.2 trades a month. Its money goes into the sleeve calendar with the
expiry-day trend buy and the turn-of-month spread, on days that don't overlap.
