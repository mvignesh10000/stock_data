# round5_intraday_long_vol: buy the straddle for the session only, where sellers have not been paid

Owner: risk specialist, round 5. Research only: no orders, no `main`, no pull request.

## Why this is a new source of edge
Every round so far sold volatility or bought direction. None bought volatility for the trading session alone.
Bhat 2024 (Journal of Futures Markets, 10.1002/fut.22512) finds that short Nifty option returns are positive overnight
and negative intraday, "robust across option categories and subsamples but weaker on days with significant jumps",
and concludes the sellers' premium "is mainly a reward for overnight risk". If that holds in our 2021-26 data, a
delta-neutral long straddle bought after the open and sold before the close collects the intraday half that sellers lose.
Our own results agree on the sign: non-expiry intraday selling lost in round 2, and the round-4 intraday event flies
lost on 37 of 37 days. The open question is costs: a straddle pays about four fills of slippage and charges a day.

## Step 1: pre-check (no trades, no costs): research/hunt/round5_risk_precheck.py
Gross P&L of 1 lot of the ATM straddle (and the 1-strike strangle) on the first expiry after today, bought 09:20 and
sold 15:15, on every non-expiry NIFTY session. The long-vol gate passes only if the straddle's gross mean per trade is
above Rs 440 (about four legs' round-trip cost) in both halves (split 2025-01-01) and its t >= 2 before 2025.
If it fails, Step 2 is not run.

## Step 2: the trade (opt_engine, configs/hunt/round5_risk_longvol_{nifty,sensex}.jsonl, 48 each)
On a non-expiry day (`dte` d14 or d24), at entry `e` buy 1 lot of the ATM CE and PE (straddle) or the 1-strike OTM
CE and PE (strangle1) on the nearest expiry. Exit at `x`. Whole-position stop `sl`. No re-entry.
Margin is the premium, about Rs 12-25k for Nifty. Grid: struct {straddle, strangle1} x dte {d14, d24} x
e {09:20, 09:30, 10:00} x x {14:30, 15:15} x sl {1000, 1500}.
    opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round5_risk_longvol_nifty.jsonl --out results/hunt/round5_risk_longvol_nifty.json --with-daily

## Pass bar
Same as round5_intraday_drift.md (fit to 2024-12, OOS from 2025-01, OOS >= +1.0 %/mo with t >= 2, limits, neighbours,
Sensex twin, SPA p <= 0.10 over the 48 Nifty cells).
If both specs pass, they are not separate edges until the long-vol cells are shown to earn on gap-up and gap-down days
alike (the pre-check's report-only split), because a straddle also profits from a falling session.
