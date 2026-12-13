# round5_straddle_momentum: does a window's straddle return carry over to the same window the next day?

## Source and hypothesis
Da, Filippou, Goyenko, Zhang, Zhou & Zhou, "Intraday Option Return Predictability" (working paper, 2026 version,
academicweb.nd.edu/~zda/IntraOption.pdf). In US stock options, a straddle's return in a given half hour predicts its return
in the same half hour the next day: buying the top decile and selling the bottom by the previous day's 09:35-10:00 return
earns 73 bp a day (t 21.96), and the 15:30-16:00 version 37 bp (t 13.96). The authors tie the open to slow reaction to
overnight volatility news and the close to market-maker inventory pressure. Their test is cross-sectional across stocks,
from mid-quotes and before costs; this spec asks the time-series version on one index, which is weaker by construction.
No round 1-4 spec used yesterday's option return as a signal.

## Rules (uses the "all" dte cells built by round5_tod.py, so no extra engine run)
- Signal: the buy-side P&L of the same cell (window x instrument, all dte) on the previous trading day.
- mom: buy the ATM straddle (or the single ATM leg) in that window today only if yesterday's same cell made money.
- long_short: after a winning day buy as above; after a losing day take the sell-side cell (credit spread or iron fly; the
  fly skips expiry days).
- Controls: ungated (buy every day) and rev (buy only after a losing day).
- Exit at the window end; MTM stop Rs 2,000; fixed 1 lot. Since every cell trades every eligible day and stops reset
  daily, gating the daily P&L series is identical to running a gated config.

## Pre-declared protocol
1. Primary cells, fixed before any data is seen: W1 SD (09:20-10:00) and W5 SD (14:30-15:15), the windows where Da et al.
   find the effect; NIFTY and SENSEX each. Every other window/instrument is exploratory and reported only.
2. Pre-check on IS days: the lag-1 regression t of the buy-side daily P&L must be > 2 for a primary cell. If not, the
   effect is absent on that index and the cell fails without looking at OOS.
3. The gate must add value IS and OOS: mom must beat ungated, and rev must be worse than ungated.
4. Pass bar on OOS (2025-01 on), mom or long_short as declared by its better IS result: >= +1.5 %/month, t > 2, no day below
   -3 %, no week below -5 %, peak margin <= Rs 1 L.

## How to run
After the round5_time_of_day runs: `python3 research/hunt/round5_tod.py score` (part_b of results/hunt/round5_tod.json).
