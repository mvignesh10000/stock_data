# round3_settle_nearmiss: check the settlement proxy, then hold round 2's two near-misses to settlement

## What round 2 showed (results/hunt/LEADERBOARD.md, Round 2)
- `round2_settle_hold`: holding to the 15:00-15:30 settlement average beat the 15:15 exit in **24 of 24** pairs in both
  halves. It saves exit costs; it isn't an edge by itself, and the credit-spread family underneath it has no edge
  (`round2_halffly_robust`: stop lifting it).
- Two candidates are left, both unproven:
  1. `round2_trend_buy_norm` dte0 pick `R2B nifty d0 t1230 z0.7 itm1 sl35`: buys the trend option at 12:30 on NIFTY
     expiry day. OOS +2.08 %/mo on 42 trades, 5/5 neighbours positive, but t 1.67 (< 2) and SENSEX -0.82 %/mo.
  2. `round2_two_expiry` put config `put w100 lsl30 sl1500 x15:15`, run on both NIFTY Tuesday and SENSEX Thursday: +2.35 %/mo
     joined, within every limit at ₹73k margin, but 1 of 4 fixed configs and 15 months of data.
- The settlement proxy (mean of the 15:00-15:29 spot bars) has never been checked against the real close, so every
  "hold to settlement" number so far is unverified.

## Rule and source
SEBI circular HO/47/11/11(3)2025-MRD-POD2/I/23843/2026 (15-Oct-2026), para 4.9.1, from 7-Dec-2026: expiring index derivatives
settle on the index value computed from constituents' VWAP over the last 30 minutes of trading. Before the closing auction
went live (3-Aug-2026), the NSE and BSE index closes that settled weekly options were already built from last-30-minute
weighted average prices. So the test window is expiries up to 2026-07-31 (and 2026-12-07 onwards when there is data).

## Step 1: proxy check (do this first; it decides whether steps 2-3 can be trusted)
Build the official daily closes from Upstox historical day candles. This is a read-only call, the token comes from the
environment, and the token is never written to a file or log:
```
mkdir -p data/official
for ix in "NSE_INDEX%7CNifty%2050:nifty" "BSE_INDEX%7CSENSEX:sensex"; do k=${ix%%:*}; n=${ix#*:}
  curl -s -H "Accept: application/json" -H "Authorization: Bearer $UPSTOX_ACCESS_TOKEN" \
    "https://api.upstox.com/v3/historical-candle/$k/days/1/2026-07-31/2021-11-01" \
  | jq -r '.data.candles[] | "\(.[0][0:10]),\(.[4])"' | sort > data/official/${n}_close.csv
  wc -l data/official/${n}_close.csv
done
```
If v3 refuses the 5-year range, request it one calendar year at a time and append; if v3 isn't available, use
`/v2/historical-candle/$k/day/<to>/<from>` the same way. Then:
```
opt_engine/target/release/opt_engine settle-study --cache data/cache/nifty_5y.bin  --date-to 20260731 --official data/official/nifty_close.csv  --out results/hunt/raw/r3_proxy_nifty.csv  > results/hunt/round3_proxy_nifty.json
opt_engine/target/release/opt_engine settle-study --cache data/cache/sensex_upx.bin --date-to 20260731 --official data/official/sensex_close.csv --out results/hunt/raw/r3_proxy_sensex.csv > results/hunt/round3_proxy_sensex.json
```
Report `proxy_check` for each: the median and 95th-percentile |proxy − official| on expiry days, and the same for the last
15:29 close. **Gate:** NIFTY median ≤ 3 points and p95 ≤ 10 (SENSEX ≤ 10 and ≤ 33). If it fails, mark every settle-hold
result as unverified, and treat `table_official_payoff` (settlement at the official close) as the reference. If it passes,
settle-hold numbers stand. (Before 3-Aug-2026 the official close for an expiry day is the settlement price, so this
compares the proxy with the real settlement.)

## Step 2: near-miss 1, trend buy held to settlement
The round-2 pick and its five reported neighbours, unchanged except for the exit (12 NIFTY configs), plus the pick's exact
parameters on SENSEX (2 configs):
- `xsettle`: `"hold_to_settlement": true`. On expiry day the long option isn't sold at 15:15; it settles at the proxy, minus
  0.15 % STT on intrinsic if ITM (`settle_expiry`), with no exit slippage or brokerage on an OTM leg. The 35/60 % premium stop
  stays live to 15:29.
- `x1515`: the round-2 exit, as the control on the same dates.
Why it can help a buyer more than a seller: the trend that triggered the entry has, on average, kept running into the
close (round-2 spec: NIFTY 09:20-12:00 move continues to 15:20, t 4.3). Holding keeps the part of the settlement average
after 15:15, and skips the exit spread on an ITM option, which is wider than on ATM.

## Step 3: near-miss 2, the two-expiry put spread held to settlement
`JN put w100 lsl30 sl1500 xsettle|x1515 @nifty|@sensex` (4 configs; NIFTY width 100 points, SENSEX 300, as in round 2).

## Run (Strategy environment)
```
(cd opt_engine && cargo build --release)
for ix in nifty:nifty_5y sensex:sensex_upx; do n=${ix%%:*}; c=${ix#*:}
  opt_engine/target/release/opt_engine batch-sweep --cache data/cache/$c.bin --batch-file configs/hunt/round3_settle_nearmiss_$n.jsonl --date-to 20260731 --out results/hunt/round3_settle_nearmiss_$n.json --with-daily
done
python3 research/r15/score.py results/hunt/round3_settle_nearmiss_nifty.json
python3 research/hunt/risk_overlay.py results/hunt/round3_settle_nearmiss_nifty.json results/hunt/round3_settle_nearmiss_sensex.json --from 20250901 --kill 4000 --out results/hunt/round3_two_expiry_settle.json
```
All configs carry `exec.eod_minute 375`. Everything stops at 2026-07-31 because Aug-Nov 2026 settled on the auction price.

## Out-of-sample protocol (declared before any result; nothing is chosen)
- IS 2021-11 → 2024-12, OOS 2025-01 → 2026-07 (NIFTY). SENSEX and the joined put account: 2025-09 → 2026-07 (11 months).
- Trend buy passes if: proxy gate passes; `xsettle` beats `x1515` OOS for the pick and for at least 4 of 6 configs; the pick
  with `xsettle` has OOS ≥ +1.5 %/mo, ≥ 35 OOS trades (the shorter window has fewer expiries), OOS t-stat ≥ 2, worst day
  ≥ −3 %, worst week ≥ −5 %. SENSEX is reported, not required.
- Put spread: report NIFTY alone, SENSEX alone and joined, for both exits. There's no pass bar, because one config on 11
  months can't pass anything. Paper-trade evidence only.
- Report gross (before costs) next to net for the pick, from the engine's charges, so we can see how much of any
  improvement is cost saving.

## Not tested (no data)
From 7-Dec-2026, non-expiring index options trade until 15:45, while cash stocks are in the 15:30-15:40 closing auction.
Futures and next-week options then trade for 15 minutes with no continuous cash index. The cache has no bars after 15:30,
so this can only be studied after a few weeks of recorded 15:30-15:45 option bars.
