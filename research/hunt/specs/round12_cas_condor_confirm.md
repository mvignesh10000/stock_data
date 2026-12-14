# round12_cas_condor_confirm: confirm (or kill) the one positive round 10 cell, the 15:16 expiry condor

Owner: rules specialist. Status: spec + engine support (`opt_engine cas-study`, extended in this commit).
This is an improvement and confirmation of the last near-miss, not a new family. It adds no new parameter.

## Why this is new
Round 10's only positive cell, NIFTY `condor1_settle/exp/post` (sell 1-strike-out call and put at 15:16 on expiry
day, buy 3-strike-out wings, hold to settlement), made +₹684 per trade (n 15, t 1.75, 80% winners, worst -₹1,791,
SPA p 0.062; +₹828, t 2.12 without the first CAS week). It was never tested properly, for three reasons now fixed:
1. Settlement was a proxy (the 15:29 synthetic). Real settlement is the official auction close. The engine now
   takes `--official CLOSES.csv` and settles on it, and prints `proxy_err_bps` (proxy minus official).
2. SENSEX had no condor cells: the SENSEX cache is built on a 50-point grid but SENSEX strikes are 100 apart, so
   "1 strike out" pointed at strikes that do not exist. The engine now finds the listed spacing per day (`mult`).
3. Half the CAS expiries showed a frozen printed index and half did not (frozen share 0.55). The regime is now split
   into `post_fz` and `post_lv`, so we see whether the edge lives only in frozen sessions.

## Step 1: official closes (data/ is git-ignored; never write the token anywhere tracked)
Daily index candles from Upstox v3 with curl (Python's user agent gets a Cloudflare 403):
```
curl -s -H "Authorization: Bearer $UPSTOX_TOKEN" -H "Accept: application/json" \
  "https://api.upstox.com/v3/historical-candle/NSE_INDEX%7CNifty%2050/days/1/2026-12-31/2026-07-01" \
  | jq -r '.data.candles[] | "\(.[0][0:10]),\(.[4])"' > data/official_nifty.csv
```
Same for `BSE_INDEX%7CSENSEX` into `data/official_sensex.csv`. Check a few rows against nseindia.com / bseindia.com
closing values if reachable; if not, say so.

## Step 2: run
```
opt_engine cas-study --cache data/cache/nifty_5y.bin   --ctrl-from 20250101 --half 20261001 --lot 65 --official data/official_nifty.csv  --daily-out results/hunt/raw/round12_cas_nifty_daily.json  > results/hunt/round12_cas_nifty.json
opt_engine cas-study --cache data/cache/sensex_upx.bin --ctrl-from 20250901 --half 20261001 --lot 20 --official data/official_sensex.csv --daily-out results/hunt/raw/round12_cas_sensex_daily.json > results/hunt/round12_cas_sensex.json
```
If the cache ends before December 2026, extend it with the newest expiries you can get (expired option candles
need Upstox Plus; say so if they can't be had). Do not change strikes, entry time or wings.

## Pre-registered decision (one arm, no search)
Arm: `condor1_settle`, group `exp`. Report regimes `post`, `post_x1w`, `post_fz`, `post_lv`, and `proxy_err_bps/exp/post`.
- PASS to paper trade only if: NIFTY `post_x1w` mean > 0 with t ≥ 2.0 on official settlement; SENSEX `post`
  mean > 0 (any t, n is small); worst trade ≥ -₹3,000 per lot; `long_condor1_settle` negative (mirror check).
- If `proxy_err_bps` has |mean| > 5 bps, the round 10 numbers were a proxy artefact: say so.
- If the edge sits only in `post_fz` or only in `post_lv`, report it; it is not a pass unless NIFTY `post` passes too.
A pass is not a live strategy: with ~1 expiry a week the sample stays small, so the next step is paper trading
from the next expiry, ₹1 lakh account, 1 lot, max loss per trade = wing width minus credit (about ₹2,000-3,000).

## Expected sizing (if it ever passes)
Margin for a defined-risk NIFTY condor 1 lot is roughly wing risk plus exposure, well inside ₹1 lakh.
At +₹684 per weekly expiry and ~4.3 expiries a month that is about 2.9% a month: below the 3% target, so even a
pass is a component, not the whole answer.
