# round12_straddle_vwap: sell (or buy) the ATM straddle when its own price crosses its intraday average line

## Source
- AlgoTest blog, "How to Backtest Rolling Straddles with Indicators"
  (https://algotest.in/blog/how-to-backtest-rolling-straddles-with-indicators/): the "Straddle Chart" is the combined ATM call +
  put premium; the worked example sells the ATM straddle when a 5-minute candle of the combined premium closes below its VWAP
  and exits when one closes above it or at 15:15. The page gives no backtest numbers.
- TradingView "Straddle & Strangle Premium Chart" script (https://in.tradingview.com/script/LOc0KHHh-Straddle-Strangle-Premium-Chart/),
  one of several public tools Indian retail sellers use to chart the combined premium for this setup.
- It is a widely copied Indian intraday selling rule (project instructions: copy other traders' strategies), and nobody here has
  measured it.

## Why this is new
Every earlier selling cell entered at a fixed time (09:20, 12:30, 15:16 ...) or on an index or VIX signal (VIX level, VRP, term
slope, morning range, path efficiency). Straddle momentum (round 5) used yesterday's straddle return, and the trailing straddles
(round 1) only changed the exit. This spec conditions the **entry** on the option premium's own intraday path: sell only after
the straddle has started to lose value faster than its average for the day, and get out as soon as it stops. The buy arm (premium
crosses above the line) is the long-volatility mirror.

## Signal (minute index m, 0 = 09:15; 5-minute closes at m = 5j+4)
- Strike K = ATM at 09:20 from spot, nearest weekly expiry; chart S(m) = CE close + PE close at K (fixed for the day, so the
  chart is the position being traded).
- Line L(m) = running mean of the 1-minute closes of S from 09:15 (TWAP). The source uses VWAP; the sim store keeps no option
  volume, so this is a TWAP. If the session wants the VWAP version, the engine cache holds per-strike volume; report it as a
  second arm, not a replacement.
- Sell arm: first 5-minute close with S < L after a 5-minute close with S >= L, between 09:30 and 14:30; exit at the next
  5-minute close with S >= L, else 15:15. Up to 3 trades a day.
- Buy arm: the mirror (S crosses above L -> buy, exit on a close back below or 15:15).

## Part A (gross, mid closes; `round12_quant.py vwap`, sim store 2021-11 on)
- Per trade: gross points (sell: S_in - S_out; buy: S_out - S_in) and **matched-minute control** = the same arm on every other
  day with the same tdte (0, 1, 2, 3, 4+) and the same IS/OOS side, ATM straddle at that day's m_in held to the same m_out. Theta
  alone makes any intraday short straddle look profitable; the control removes that, so the test is whether the cross adds
  anything over "sell at that time of day".
- Friction per trade: 2 x (slip CE + slip PE) + 4 orders x Rs 20 / 65 (slip = max 0.5 %, Rs 0.10).
- Cells: arm (sell, buy) x tdte (all, 0, 1-4) = 6.
- **Gate (per cell):** IS excess over control >= 2.0 points with t >= 2.5, positive in 2021-22 and 2023-24, OOS excess >= half the
  IS excess, and net (gross - friction) > 0 in IS and OOS. With 6 cells, read t >= 2.64 as the clean bar.

## Part B (only for an arm with a Part A pass, or `--partb`; sim engine with costs, margin and stops)
- Sell arm as an **iron fly** so 1 lot fits Rs 1 lakh: sell CE/PE at K, buy wings 4 / 6 strikes out; overall stop Rs 1,500 /
  Rs 2,000 of open P&L, no re-entry after a stop that day (4 cells). Buy arm: long straddle, stop Rs 1,000 / 1,500 (2 cells).
- Report per cell (round7_quant `halves`): %/mo, t, worst day, worst week, peak margin, IS/OOS; SPA_c over the cells on IS.
- Pass bar as always: OOS >= +1.5 %/mo with t > 2, no day < -3 %, no week < -5 %, peak margin <= Rs 1 lakh, SPA_c p <= 0.10.

## How to run (Strategy environment)
```
python3 research/sim/store.py            # if data/sim is missing (HANDOFF section 2)
python3 research/hunt/round12_quant.py vwap          # results/hunt/round12_straddle_vwap.json; Part B runs itself if a cell passes
python3 research/hunt/round12_quant.py vwap --partb  # force Part B for the record (optional)
```
Per-trade rows go to results/hunt/raw/round12_vwap_trades.json. Tested on made-up data only: the entry minute matched a hand
check; on random-walk straddles the excess was +0.9 points (t 1.9, below the gate); a planted extra 10-point fall after the cross
came back as +5.0 points (t 6.9; part of the planted fall lands after the exit).
