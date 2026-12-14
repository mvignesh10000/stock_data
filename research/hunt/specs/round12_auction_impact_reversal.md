# round12_auction_impact_reversal: does the closing-price push reverse over the next 1-3 sessions?

Owner: rules specialist. Status: spec + engine support (`opt_engine cas-study`, cells `rev_h1/*`, `rev_h3/*`).

## Why this is new
Checked TESTED_FAMILIES.md and HANDOFF.md through 6e. Closest tested families: overnight momentum (day move to next
open), gap follow/fade, straddle momentum, round10_volume_reversal (heavy turnover moves reverse) and
round10_cas_auction_drift (the 15:14-15:29 move itself, same day). None conditions on the part of the day's move made
by the close mechanism alone (the closing VWAP window before Aug 2026, the closing auction after) and asks whether
that part, and only that part, comes back. The day's move from 09:15 to 15:14 is excluded on purpose.

## Source
Jegadeesh and Wu, "Closing auctions: Nasdaq versus NYSE", Journal of Financial Economics 143(3), 2022, pp. 1120-1139.
Abstract: "it takes about 3-5 days for the temporary component of the price impact to fully dissipate" and "Trading
strategies that exploit this price impact and its reversals are significantly profitable." That is US single stocks;
Indian indices may differ, and arbitrage across 50 stocks may already remove it. This spec tests that.

## Definitions (engine)
- J = close C over the index at 15:14 on day t, in bps. C = official close if `--official` is given, else the 15:14
  index plus the 15:14-15:29 move of the options-implied (synthetic) index.
- y_h = ln(index at 15:14 on day t+h / C) in bps, h = 1 and 3 sessions. Index, not synthetic, because the synthetic
  carries a different expiry's carry across days.
- Cells `rev_h1/pre`, `rev_h1/post`, `rev_h3/pre`, `rev_h3/post`: n, OLS beta of y on J, Newey-West t with lag h, and
  the top-minus-bottom quintile (by J) mean of y with a Welch t. A reversal shows as beta < 0 and a negative quintile spread.

## Step 1: run
Same commands as round12_cas_condor_confirm (one run gives both). Use `--ctrl-from 20211101` in an extra NIFTY run so
`pre` covers Nov 2021 to Jul 2026 (output `results/hunt/round12_rev_nifty_long.json`).

## Gate (index level, before any option trade)
- NIFTY `rev_h1/pre` or `rev_h3/pre`: beta < 0 with NW t ≤ -2.5, and quintile spread ≤ -15 bps (round trip cost of
  an overnight debit spread is about 10-15 bps of index).
- Same sign in `post` (small n, sign only).
- SENSEX same sign in `pre`.
If it fails, stop: log it as "closing-push reversal: no".

## Step 2 (only if the gate passes)
Overnight debit spread against J: if J in the top quintile, buy an ATM put spread (2 strikes wide) at 15:29 on day t,
exit 15:14 on day t+h; bottom quintile, call spread. 1 lot, ₹1 lakh account, risk = debit. Run with
research/sim/engine.py and the usual pass bar (OOS ≥ 3%/month, t ≥ 2, worst day ≥ -3%, SPA p ≤ 0.10).
Quintile cut-offs from the in-sample half only.
