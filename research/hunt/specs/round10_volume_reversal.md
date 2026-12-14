# round10_volume_reversal (risk): do Nifty moves made on unusually heavy stock turnover reverse?

**Why this is new:** no round in 1-9 used equity trading volume. The closest past ideas are round4_rsi2_dip and
round6_turtle_soup (price-only reversal, both failed) and round5_option_flow (option OI/volume). This one conditions the
index move on the rupee turnover of the 50 Nifty stocks: the same move is expected to reverse when it came with heavy
turnover (liquidity selling or buying that market makers absorb) and to carry on when it came with light turnover.
A plain reversal or momentum effect does not pass: each arm must also beat its own other-volume twin.

## Families already tested in rounds 1-9 (so not repeated here)
Expiry-day selling (half-fly, capped spread, put skew, settle hold, two-expiry, 1dte fly, hedged condor, ufly, zero hero,
ORB sell); trend and breakout buying (12:30 trend buy, gap-and-go, trail straddle, SuperTrend/ADX, EMA100, Donchian,
NR7/NR4, turtle soup, RSI2); overnight flies and strangles, SAR spread, priced-vs-realised, credit momentum/lag/avg/pin;
option-chain signals (synthetic lead, carry level, smirk, term slope, dealer gamma, OI/PCR, option flow, static arb,
cross expiry); calendar (TOM, pre-holiday, expiry cycle, event crush, calendar spreads, time-of-day map); positioning
(FII/client OI); vol (VIX runs, straddle momentum, intraday long vol, vol-managed filter, US VIX spill); cross-market
(US cue gap, Europe open, Bank Nifty lead, heavyweight lead, sector dispersion, rule regimes).

## Sources (and counter-evidence)
- Campbell, Grossman and Wang (1993), "Trading volume and serial correlation in stock returns", QJE 108, 905-939: the
  model where market makers absorb non-informational selling, so high-volume price changes revert. Cited, not read; the
  summary is from the Saudi paper below and from Avramov, Chordia and Goyal (2006), "Liquidity and Autocorrelations in
  Individual Stock Returns", Journal of Finance: "price changes accompanied by high (low) trading volume should (should
  not) revert" (page excerpt read). The same page notes Cooper (1999) found the opposite for large NYSE stocks.
- "Abnormal trading volume and autoregressive behavior in weekly stock returns in the Saudi stock market" (ScienceDirect
  S1566014109000247, 2009): "We find a reversal in weekly stock returns when conditioned on the change in lagged volume".
  Abstract only; stocks, weekly, another market.
- "Abnormal trading volume, news and market efficiency: Evidence from the Jamaica Stock Exchange" (2023, abstract):
  negative abnormal returns on high-volume days, offset the next day.
- Counter-evidence for India: "Order Imbalances and Market Efficiency: Evidence from a Pure Order-Driven Market", Journal
  of Prediction Markets (2026, 196 NSE stocks, abstract): hourly returns are not serially correlated, and an
  order-imbalance strategy's returns "vanish once the trading costs are factored". Sampath and Gopalaswamy (2020, NSE tick
  data, abstract): a positive intraday volume-price relationship, nothing on reversal.
No study found tests this on the Nifty index intraday. Hence the gate first.

## Data
- Index: `data/r13/idx_min.parquet` (debashis + Upstox, 2015..2026-11).
- Stocks: Kaggle `shreyashautomation/nifty50-1min-data` (all Nifty 50, `<SYM>-EQ_1min.csv`, timestamp/open/high/low/
  close/volume, 2021-06-21..2026-06-19). Turnover = sum of close x volume over all files per minute. Today's members are
  used for the whole window (small survivorship tilt; turnover is dominated by the large names that stayed in).
- Abnormal turnover v = ln(turnover in the window) minus the mean of the same window's ln turnover over the previous 20
  sessions (no look-ahead).

## Step 1: gate (no trades, no costs)
```
python3 research/hunt/round10_risk_study.py --vix-csv "<debashis dir>/INDIA VIX_minute.csv" --stocks <shreyash dir>
```
(one run covers all three round-10 risk specs; writes `results/hunt/round10_risk_study.json`).
Tests (in-sample before 2025-01-01, so 2021-07..2024-12; OOS 2025-01..2026-06):
1. v_am (09:15-12:29 turnover) with r_am (09:20 -> 12:30) -> r_pm (12:31 -> 15:15), bar 8 bps.
2. v_day (09:15-15:14 turnover) with r_day (previous 15:15 -> 15:15) -> r_next_sess (next 09:20 -> 15:15), bar 25 bps.
Only days with |move| >= 30 bps. Volume terciles cut on in-sample days. Arms: rev_hi (top tercile, trade against the move)
and cont_lo (bottom tercile, trade with it).
**Pass (per arm):** in-sample mean signed return >= bar with t >= 2.5; OOS mean >= half the in-sample mean; and in-sample
the arm beats its other-volume control by >= half the bar. 4 arms; any pass goes through `round3_snoop.py` with all 4
counted. None passes: record "turnover does not condition Nifty reversal".

## Step 2: option trade (passing arms only)
`... --step2 volume` -> `results/hunt/round10_risk_sim.json`. 1 lot ATM CE/PE on the first expiry after today, in the arm's
direction: test 1 enters 12:31 and exits 15:15; test 2 enters the next session 09:20 and exits 15:15. Stop ₹1,000 / ₹1,500.

## Risk limits (₹1 lakh)
Intraday only, no overnight hold. One trade a day, premium only (about ₹6-12k), stop 1-1.5 % per trade, so the 2-3 %
daily stop cannot be hit by this strategy alone; weekly cap -5 % via risk_overlay.py. Usual pass bar: OOS >= +1 %/month,
t >= 2, no day < -3 %, no week < -5 %, both stops positive, SPA p <= 0.10.
