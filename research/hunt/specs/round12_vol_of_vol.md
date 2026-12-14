# round12_vol_of_vol: does India VIX's own volatility tell option sellers when they are paid?

## Why this is new
Closest past ideas: India VIX level/regime (pre-hunt v8, R6 filter), India VIX runs (round 6 vix_runs), US VIX spill
(round 8 us_vol_spill) and the VIX surprise (round 10 vix_surprise). All of those used the **level** or the **change** of a
volatility index. None used how much the volatility index itself has been moving (the volatility of volatility, "VOV"), and
the signal here is taken net of the VIX level so it is not the VIX regime again. It also times volatility *selling*, which
TESTED_FAMILIES.md names as the only kind of idea worth testing.

## Sources (claims as the authors make them; all on US data)
- Huang, Schlag, Shaliastovich & Thimsen, "Volatility-of-volatility risk", JFQA 2019: VOV is a priced risk; they "consider a
  predictive role of our volatility measures for future option returns".
- Cao, Vasquez, Xiao & Zhan, "Volatility uncertainty and the cross-section of option returns" (2019 draft, HEC Montreal):
  "delta-hedged option returns consistently decrease in uncertainty of volatility", read by the authors as dealers charging
  more for options that are harder to hedge. That is single stocks in the cross-section, not one index over time.
- Garg & Vipul, J. Futures Markets 2015, "Volatility risk premium in Indian options prices": there is a volatility premium in
  Nifty options (the reason selling is the default side).
- **Counter-evidence:** Neumann & Skiadopoulos, JFQA 2013: higher option moments "can be statistically forecasted" but the one
  forecast with economic value "vanishes once we incorporate transaction costs". Round 7 vol_managed and round 8 us_vol_spill
  both found index-level effects that did not survive option costs. Expect the same unless gate 2 is clearly met.

## Signal (known before 09:20)
- VOV(D) = sd of the 20 daily log changes of India VIX (15:15 closes) ending the session before D.
- z(D) = ln VOV minus its in-sample fit on ln VIX(09:20 of D) (slope and intercept fitted on IS only, then frozen).
- Terciles of z from IS days.

## Step 1 (no option trading; `round12_risk_study.py`)
- Gate 1 (index, 2015-2026): q = ln(realised Nifty vol 09:20-15:15 from 1-min closes / move implied by VIX at 09:20), the
  same target as round 8 us_vol_spill. Top-minus-bottom tercile of z on q: IS |diff| >= 0.06 with |t| >= 2.5, and the same sign
  in 2015-20, 2021-24 and OOS (2025 on).
- Gate 2 (chains, 2021-11 on, days with 1-4 trading days to the nearest expiry): gross short ATM straddle 09:20 -> 15:15 in
  bps of spot. The side comes from gate 1's IS sign (lower q on the top tercile -> sell on top; higher -> buy a straddle on
  top). The traded tercile must earn >= 4 bps gross IS, beat the other tercile by >= 4 bps with t >= 2, and beat it in both IS
  halves (split 2023-07) and OOS.

## Step 2 (only if both gates pass; `--step2 vov`)
- Sell side: 1-lot NIFTY iron fly (sell ATM call and put, buy wings 200 or 300 points out) 09:20 -> 15:15, nearest expiry,
  only on days with 1-4 trading days to expiry (no 2 % expiry-day ELM; Rs 35-50k by the simulator's SPAN proxy on made-up data), overall stop Rs 1,500 or
  Rs 2,000. Buy side: 1-lot ATM straddle, stop Rs 1,000 or 1,500. Each cell has an all-days twin.
- IS pick = best IS %/mo among signal cells with margin <= Rs 1L, worst day >= -3 %, worst week >= -5 %, >= 30 trades.

## Pass bar
OOS >= +1 %/mo with t >= 2, no day < -3 %, no week < -5 %, peak margin <= Rs 1 lakh, the pick clearly better than its
all-days twin in IS and OOS, SPA_c p <= 0.10 over the 8 cells (`round3_snoop.py`).

## Risk limits (Rs 1 lakh)
One trade a day, 1 lot. Fly stop Rs 1,500-2,000 = 1.5-2 % of capital; straddle stop 1-1.5 %. The worst case of the fly is
capped by the wings (200-300 points x 65 less the credit) even if the stop slips.

## Data and how to run
`data/r13/idx_min.parquet`, `data/upstox/index/VIX_1min.parquet` plus the debashis `INDIA VIX_minute.csv` for 2015-21, the
`data/sim` store for gate 2 and step 2.
```
python3 research/hunt/round12_risk_study.py --vix-csv "<dir>/INDIA VIX_minute.csv"          # gates
python3 research/hunt/round12_risk_study.py --vix-csv "<dir>/INDIA VIX_minute.csv" --step2 vov
```
Outputs `results/hunt/round12_risk_study.json`, `results/hunt/round12_risk_sim.json`. Tested on made-up data only: a planted
VOV effect (realised vol 25 % under VIX in high-VOV spells) came back at gate 1 as -0.17 (t -23); its gross straddle edge
(+3.6 bps, t 1.4) correctly failed gate 2.

## Dropped from the risk round 12 set
A third spec on wing prices against a flat smile (long strangle when wings are cheap, condor when rich) duplicated the
trader's `round12_tail_ratio` (same signal, pushed first), so it was withdrawn. One lesson for that spec: build the flat-smile
reference from the same strikes, because the plain wings/straddle ratio picks up the 50-point strike rounding (on made-up
flat-smile data it gave a false +22 % rich-minus-cheap spread, t 2.9).
