# round4_turn_of_month: a small bullish spread over the month's turn, where Indian index returns cluster

Owner: risk specialist, round 4. Research only: no orders, no `main`, no pull request.

## Why this is a new source of edge
Nothing in rounds 1-3 used the calendar month. Published work says Indian index returns are not spread evenly across it:
- IJMEC 2026, "Day of the month effect in NIFTY50 and Sensex": the first trading day of the month has a coefficient of
  0.3547 % (t 2.33, p 0.0199), the second 0.258 % (t 1.66).
- International Review of Financial Analysis 2013 (ScienceDirect): India's turn-of-the-month effect comes from foreign
  and domestic institutions buying at month end.
- QuantifiedStrategies (2024) reports a positive end-of-month effect in the Nifty 50.
These are other people's tests on their own date ranges. Step 1 re-checks the effect on our own long history before any
option is traded. The religious pre-holiday effect is reported to be fading (Emerald 2025), so it is not used.

## Step 1: is the effect still there? (index only, no options)
Input: daily NIFTY 50 closes from 2000 or earlier (date,close CSV, e.g. the historical data download on niftyindices.com).
    python3 research/hunt/round4_risk_sim.py --index <nifty50_daily.csv>
Window: close of the last session of the month (T-1) to the close 1 session later (h1) and 3 sessions later (h3).
Step 1 passes only if, for h3 or h1, in both 2000-2012 and 2013-latest: mean > 0, t >= 2, and mean at least 0.2 % above
the average of all windows of the same length. If step 1 fails, step 2 is not worth trusting and is reported only.

## Step 2: the option trade (NIFTY, 1 lot = 65, overnight, research/hunt/round4_risk_sim.py)
Enter at 15:15 on T-1, exit at 15:15 `h` sessions later, on the first expiry after the exit day.
- `pcs` (put credit spread): sell the PE `off` points below ATM, buy the PE `width` points lower.
- `cds` (call debit spread): buy the ATM CE, sell the CE `width` points higher.
Skip if the maximum loss is above Rs 2,800 (pcs: (width - credit) x 65; cds: debit x 65).
Control: the same trade entered 10 sessions after T-1 (mid-month).
Grid: pcs width {50, 100} x off {0, 100} x h {1, 3}; cds width {50, 100} x h {1, 3}  (12 + 12 controls).
Margin: one short leg, about Rs 40k; the debit spread needs only its premium. Both fit Rs 1L with room left.

## Pass bar (fixed before any result)
1. Step 1 passes.
2. Mean per trade > 0 and TOM minus control > 0 in both halves of the option data (split at 2025-01-01).
3. t-stat >= 2.0 over about 60 trades, and the neighbour cells (one step in width, off or h) positive in both halves in
   at least 60 % of cases.
4. No trade below -Rs 3,000; worst calendar week of the stitched sleeve above -5 %.
It trades once a month, so even a pass gives about 1 %/month at best; it is meant to sit beside the event sleeve and the
expiry-day trend buy on days they don't use, not to reach the target alone.
