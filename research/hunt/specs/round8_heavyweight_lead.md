# round8_heavyweight_lead (risk specialist; written for round 7, run in round 8): do Nifty's biggest stocks tell us where the index goes next, within the day?

## Why this is a new source of edge
Every round so far used the index (or its options) alone. Nifty is cap-weighted and a few stocks drive it: on 6 July
2026 Nifty rose 0.66 % while only 42.1 % of NSE stocks advanced, and HDFC Bank alone was an estimated 61 % of the gain
(MarketOwl, "Nifty 50 vs Market Breadth", 14 Aug 2026, 132 sessions studied). When a move is carried by one or two
names and the other heavyweights do not follow, the move may not last; when the heavyweights as a group move before the
index catches up, the index may follow. This spec tests both, intraday, on the 15 largest Nifty stocks.

## Sources (and counter-evidence)
- "Intraday Market Predictability: A Machine Learning Approach", Journal of Financial Econometrics 21(2) (Oxford): lagged
  5-minute returns of index constituents predict the US market's next 5-minute return, Sharpe 0.98 after costs, strongest
  mid-day and on volatile days. Abstract only; US data; an index trader, not an option buyer.
- Counter-evidence for daily breadth in India: Raghavan, "What breadth can and can't tell you: tests on Indian stocks,
  2015-2026" (markets.ashwinraghavan.com/research.html): "0 of 41 breadth measures tested" forecast direction over
  weeks, and "single days are noise". Patel, Journal of Finance Issues (jfi-aof.org), NSE advance-decline 2000-2013:
  lagged ratios did not predict returns. Adam Grimes (adamhgrimes.com, "The Breadth Myth"): no significant difference
  after strong or weak breadth in the US.
So this spec does NOT test daily breadth. It tests only the intraday horizon (15 minutes to the close) that the JFEC
paper found and the daily studies did not cover.

## Data
- Index and options: `research/sim` store (NIFTY 2021-11..2026-11).
- Stocks: 1-minute closes of HDFCBANK, RELIANCE, ICICIBANK, INFY, BHARTIARTL, TCS, LT, ITC, KOTAKBANK, AXISBANK, SBIN,
  HINDUNILVR, BAJFINANCE, M&M, SUNPHARMA from Upstox historical candles v3 (read-only GET, Jan 2022 onwards, one month per
  request; the instrument keys come from Upstox's public NSE instrument file):
  ```
  python3 research/hunt/round8_risk_study.py --fetch     # -> data/hunt/stocks1m/*.csv (not committed)
  ```
  It sends `UPSTOX_ACCESS_TOKEN` as a bearer header if that variable is set, and never writes it anywhere. If Upstox
  refuses, a Kaggle copy with the same 15 stocks at 1 minute covering 2022..2026 works too (columns ts, close in the same
  folder). If no source covers both 2022-24 and 2025-26, record "lead: data-blocked" and stop.
- Using today's 15 largest names for 2022 adds a small survivorship tilt; all 15 were large-weight members through the
  whole window.

## Step 1: gate (no trades, no costs)
```
python3 research/hunt/round8_risk_study.py     # writes results/hunt/round8_risk_study.json ("lead" section)
```
At each checkpoint 10:00, 10:30, ..., 14:30 (10 a day), with at least 12 stocks priced:
- div = equal-weight return of the stocks since 09:15 minus the index return since 09:15 (bps)
- lead15 = equal-weight stock return over the last 15 minutes minus the index's (bps)
Targets: index return from the minute after the checkpoint over 15 minutes (t15), 30 minutes (t30), or to 15:15 (t_eod).
Tests: div -> t30, div -> t_eod, lead15 -> t15, lead15 -> t30.
**Pass:** quintile cuts from in-sample readings (before 2025-01-01); per-day mean target of top-quintile readings minus
bottom-quintile readings (so a day counts once, not ten times) >= 8 bps with |t| >= 2.5 in-sample, and out-of-sample of
the same sign and at least half the size. 8 bps is about twice the ~3.5 bps an ATM option buyer needs to cover costs.
If none passes, stop and record "heavyweights do not lead Nifty intraday".

## Step 2: option trade (only for a passing test)
```
python3 research/hunt/round8_risk_study.py --step2 lead   # writes results/hunt/round8_risk_sim.json
```
The first qualifying checkpoint of the day only: the minute after it, buy 1 lot ATM CE (or PE) on the first expiry after
today, in the in-sample direction. Exit after 15 or 30 minutes (matching the target), or at 15:15 for t_eod, or at the
whole-position stop of ₹1,000 / ₹1,500. Intraday only, premium only (margin about ₹6-12k).

## Risk limits (₹1 lakh)
- One trade a day, stop ₹1,000-1,500 (1-1.5 %), so the 2-3 % daily stop is never reached.
- Weekly cap -5 % (₹5,000) via risk_overlay.py: no new trades for the rest of the week once hit.
- Pass bar as for every round: OOS >= +1 %/month with t >= 2, no day < -3 %, no week < -5 %, neighbouring stop sizes
  positive, SPA p <= 0.10 with all 4 tests counted.
