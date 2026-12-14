# round10_vix_surprise (risk): does India VIX moving more than the Nifty move explains predict what comes next?

**Why this is new:** the closest past ideas are round6_vix_runs (runs of India VIX direction, predicting next-day VIX;
failed), round6_smirk_signal (option-skew level; failed at t 2.26) and round8_us_vol_spill (US VIX vs Nifty realised vol).
None used the same-day joint move of Nifty and India VIX. Here the signal is the part of India VIX's change that Nifty's
own move does not explain (residual from a rolling 60-session regression): fear rising on a calm or up day, or falling
on a down day. It is a measure of hedging demand net of price, not of VIX direction.

## Sources (and counter-evidence)
- RBI, "Is Implied Volatility Index (VIX) a Forward-Looking Indicator of Stock Market Returns?" (2022, rbi.org.in, page
  read): "during 2008-20, the Nifty 50 and IndVIX moved in the same direction only in 32 per cent of the number of days";
  negative returns raise implied vol more than positive returns lower it. So same-direction days are common in India,
  which is why a residual, not a raw same-direction flag, is the main test.
- Macroption, "VIX and S&P500 in the Same Direction" (page read): same direction on 22.2 % of days 1990-2013, 18.9 %
  2004-2013. VIX and More (blog, 2007 and 2012): "High Positive Correlation Between VIX and SPX Often Signals Market
  Weakness"; the 2012 post says a rerun gave a different answer (cut off in the excerpt). Blogs, US only: weak evidence.
- Kumar (DECISION, Springer 2015, abstract): Nifty returns are negatively related to India VIX changes, but on high
  upward moves the two "tend to move independently". Counter-evidence that up-up days are just noise.
- Aikins (Journal of Futures Markets 2025, abstract): in the US, stock returns cause implied-vol changes, not the reverse.
  Counter-evidence: if true here too, the residual carries no news.

## Data
`data/r13/idx_min.parquet` (Nifty 1-min 2015..2026-11) and India VIX 1-min: debashis `INDIA VIX_minute.csv` (2015..2026-05)
joined with `data/upstox/index/VIX_1min.parquet` (Upstox, 2022..). VIX readings start at 09:20 (the first minutes are
stale prints). IS 2015-2024, OOS 2025 on (about 10 years in-sample, much more power than the 2021-26 option window).

## Step 1: gate (same command as round10_volume_reversal; "vixsur" section)
beta = slope of (VIX points 09:20 -> 15:15) on (Nifty bps 09:20 -> 15:15) over the previous 60 sessions; z = (today's VIX
change minus beta x today's Nifty move) / residual SD.
1. z_am (09:20 -> 12:30 window) -> r_pm (12:31 -> 15:15), quintile spread bar 8 bps.
2. z_day (09:20 -> 15:15 window) -> r_next_sess (next 09:20 -> 15:15), bar 25 bps.
3. Flag upup (Nifty up >= 30 bps and VIX up, 09:20 -> 15:15) -> r_next_sess, mean bar 25 bps (report; few days expected).
**Pass:** in-sample |spread| (or |mean|) >= bar with |t| >= 2.5, OOS same sign and at least half the size. 3 tests;
`round3_snoop.py` on any pass. None: record "India VIX surprise carries no direction".

## Step 2: option trade (passing tests only)
`... --step2 vixsur`. Direction from the in-sample sign; top quintile one way, bottom quintile the other. 1 lot ATM long
option, first expiry after today: test 1 12:31 -> 15:15; tests 2-3 next session 09:20 -> 15:15. Stop ₹1,000 / ₹1,500.

## Risk limits (₹1 lakh)
As round10_volume_reversal: intraday only, one trade a day, premium only, stop 1-1.5 %, weekly cap -5 %, usual pass bar.
