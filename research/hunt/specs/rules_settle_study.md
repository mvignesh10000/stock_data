# rules_settle_study: do last-hour expiry quotes price the 15:00-15:30 settlement average? (run first)

**Rule exploited.** Expiring index options settle on the index value computed from the constituents' VWAP over the last
30 minutes of continuous trading, 15:00-15:30, and stop trading at 15:30 (SEBI circular
HO/47/11/11(3)2025-MRD-POD2/I/23843/2026, 15-Oct-2026, paras 4.2.4 and 4.9.1, effective 7-Dec-2026). Before the closing
auction went live on 3-Aug-2026 the index close was also built from 30-minute VWAP closes (NSE Clearing settlement-price
page; Kotak/goodreturns summaries of SEBI's Sept-2026 consultation). So expiries from Nov-2021 to Jul-2026 in our data
follow the same mechanism as live trading after 7-Dec-2026. Aug-Dec 2026 (settled on the auction price) must be excluded.

**Why it can be an edge.** From 15:00 a growing share of the settlement value is already fixed. At 15:00 the average has
about 1/√3 (58 %) of the uncertainty of a 30-minute European payoff; halfway (15:15) about 32 % of its 15:00 value. A quote
priced off the live spot over-states the remaining risk, and when spot has moved away from the running average, the quote
sits on the wrong side of the projected settlement. Counter-evidence: traders on Zerodha's Q&A say quotes after 15:15
"usually factor in the implied closing price", so the edge may already be priced. This study measures it before any strategy
is trusted.

**What it computes** (`opt_engine settle-study`, Rust): for every expiry day, at 14:45, 14:50, 14:55, 15:00, 15:05, 15:10, 15:15,
15:20, 15:25, 15:28 and every strike within 8 steps of spot, both sides: option close vs payoff at the settlement proxy
(mean 1-minute typical index price of the 15:00-15:29 bars). Buckets by moneyness against the projected settlement in units
of its remaining sd. `seller_edge` = mean(close − payoff) points per option, before costs, with a t-stat; IS (< 2024-07-01) and OOS.

**Proxy check (needed).** Put the index's official daily close for expiry days in `data/official/nifty_close.csv`
(`yyyymmdd,close`; Upstox historical candle API, day interval, `NSE_INDEX|Nifty 50`, read-only). The study reports
|proxy − official| median and p95, and the same for the last 1-minute close. If the proxy p95 is above ~5 points, report it:
the strategy results then carry that error.

**Run:**
```
cargo build --release --manifest-path opt_engine/Cargo.toml
opt_engine/target/release/opt_engine settle-study --cache data/cache/nifty_5y.bin --date-to 20260731 \
  --official data/official/nifty_close.csv --out data/hunt/settle_rows.csv > results/hunt/rules_settle_study.json
```
(rows CSV is large, keep it out of git). If a SENSEX cache can be built from the `upstox-nifty-sensex-1min` dataset
(`opt_engine build-cache --instrument SENSEX --step 100 ...`), run the same with `--official data/official/sensex_close.csv`.

**Read-out to report.** Per time bucket: `seller_edge` and t for buckets (0,0.5], (0.5,1], (1,2] (OTM vs projection) and
(−0.5,0]. An edge worth trading needs seller_edge above about 1.5 points (round-trip slippage 0.5 % + charges on a 2-leg spread)
with |t| > 2 in-sample AND same sign out-of-sample. Also report the same table when the payoff uses the official close.
