# round10_realized_skew (risk): does the shape of today's 1-minute Nifty returns, net of their direction, predict the next move?

**Why this is new:** every past intraday signal used direction (trend buy, ORB, SuperTrend, momentum, time-of-day), range
(NR7/NR4) or volume of options. None used the third moment of the returns. Realised skewness (a few big up minutes vs
many small down minutes, or the reverse) and signed semivariance (up-minute variance minus down-minute variance) measure
how the day moved, not how far. Skewness moves with the window's own return, so the tests that decide use the part of
skewness not explained by that return (x_ signals). A pass on raw skewness alone counts as plain momentum or reversal,
already tested, and gets no trade.

## Sources (and counter-evidence)
- Amaya, Christoffersen, Jacobs and Vasquez, "Does realized skewness predict the cross-section of equity returns?",
  JFE (2015, abstract): stocks in the lowest weekly realised-skewness decile beat the highest by 19 bps the next week
  (t 3.70). Cross-section of US stocks, not an index.
- Liu, Wang and Liu, "Realized skewness at high frequency and link to conditional market premium" (ISI conference paper,
  2013, abstract): high-frequency realised skewness of the S&P 500 index forecasts the equity premium in and out of sample,
  1990-2011. Index level, but a conference paper.
- Emerging-market cross-section (Romanian Journal of Economic Forecasting 2021, excerpt): weekly realised-skewness spread
  significant. US industries (Review of Accounting and Finance 2021, abstract): past skewness relates POSITIVELY to later
  returns, the opposite sign to Amaya et al. Mixed signs, so the direction is picked in-sample and frozen.
No source tests the Nifty intraday or next session. Hence the gate first.

## Data
`data/r13/idx_min.parquet` only (Nifty 1-min, 2015..2026-11). IS 2015-2024, OOS 2025 on.

## Step 1: gate (same command as round10_volume_reversal; "skew" section)
From 1-min log returns 09:20 -> 12:30 (am) and 09:20 -> 15:15 (day), needing 80 % of minutes:
rsk = sqrt(N) x sum(r^3) / (sum(r^2))^1.5; rsj = (sum of r^2 over up minutes - over down minutes) / sum(r^2).
x_ versions subtract b x the window's own return (am: 09:20 -> 12:30; day: 09:15 -> 15:15), b fitted on in-sample days only.
Tests: {rsk, rsj, x_rsk, x_rsj} am -> r_pm (bar 8 bps); day -> r_next_sess (bar 25 bps). 8 tests reported.
**Pass:** an x_ test with in-sample |quintile spread| >= bar, |t| >= 2.5, OOS same sign and at least half the size.
`round3_snoop.py` counts all 8. None: record "realised skewness adds nothing beyond direction".

## Step 2: option trade (passing x_ tests only)
`... --step2 skew`. As round10_vix_surprise: 1 lot ATM long option, first expiry after today, am tests 12:31 -> 15:15,
day tests next session 09:20 -> 15:15, stop ₹1,000 / ₹1,500, direction frozen from the in-sample sign.

## Risk limits (₹1 lakh)
Intraday only, one trade a day, premium only, stop 1-1.5 %, weekly cap -5 %, usual pass bar.
