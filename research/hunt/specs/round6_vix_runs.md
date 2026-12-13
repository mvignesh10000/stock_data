# round6_vix_runs: fade a run of India VIX rises with a hedged overnight fly, buy the straddle after a run of falls

## Source and why it is new
Poteshman, "Underreaction, overreaction, and increasing misreaction to information in the options market", Journal of
Finance 56(3), 2001, 851-876 (S&P 500 index options). From the abstract: options investors "underreact to individual daily
changes in instantaneous variance" but "overreact to periods of mostly increasing or mostly decreasing daily changes".
So after several days of rising implied vol, implied vol should fall back; after several days of falling vol, it should rise.
No round 1-5 spec used the path of implied vol over the last few days (round 4 term slope was one day's shape; round 2 used
realised vs implied moves). Bhat et al. 2024 (round 5) put the sellers' premium overnight, so both trades hold overnight.

## Rules (NIFTY, research/hunt/round6_quant.py, Python simulator)
- run = signed count of consecutive same-sign India VIX changes, each measured 15:15 to 15:15 (VIX 1-min bars), ending today.
- Sell arm, run >= +3 (three rises in a row): at 15:15 sell the ATM CE and PE and buy the CE and PE 2 strikes (100 pts) out, on
  the first expiry after tomorrow (so no short is open on its expiry day). Skip if (wing - credit) x 65 > Rs 3,000.
  Exit tomorrow 15:15. Stop: open P&L <= -Rs 2,000.
- Buy arm, run <= -3: at 15:15 buy the ATM CE and PE on the same kind of expiry, exit tomorrow 15:15, same stop.
- Controls: the same fly and the same straddle on every day (whenever flat).

## Pre-check (no options, IS days < 2025-01-01): results/hunt/round6_precheck.json, vix_runs
- Sell arm passes if the next day's VIX change after up3 days has mean <= -0.3 points with t <= -2.
- Buy arm passes if after down3 days the mean is >= +0.2 points with t >= 2. Runs of 2 and 4 are reported only.
- An arm that fails the pre-check is not judged on its option results, whatever they show.

## Pass bar (an arm that passed the pre-check)
- It must beat its every-day control IS and OOS (per trade, from results/hunt/round6_summary.json).
- OOS (2025-01 on): >= +1.5 %/month, t > 2, no day below -3 %, no week below -5 %, peak margin <= Rs 1 lakh.
  Score with research/r15/score.py or research/hunt/risk_overlay.py on results/hunt/round6_sim.json.
- VIX 1-min data starts in 2022, so IS is 2022-24 only; say so next to the result.

## How to run
`python3 research/hunt/round6_quant.py sim` (pre-check, then the four simulations: both arms and both controls; needs
data/sim and data/upstox/index/VIX_1min.parquet). Tested end to end on made-up data only.
(A quant smirk-direction spec was dropped before pushing: the risk specialist's round6_smirk_signal covers the same paper.)
