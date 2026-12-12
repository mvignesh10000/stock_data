# round2_why_failed: why Gap-and-Go and the trailing straddle lost here but not in their sources

A diagnostic, not a strategy. Run it before anyone re-tunes either family.

## What is already known (from files in this repo, no new run)
**Gap-and-Go (trader_gng).**
- The repo's own earlier audit of the same rules (results/audit_v9/gap_williams.json, research/gap_williams.py; 2024-01..2026-11,
  ITM150, 1 lot, 0.1 %/side slippage + all charges) made +₹87,938 on 182 trades: 2024 +₹41.4k, 2025 +₹30.0k, 2026 +₹16.5k.
- Even there, at 1 lot: worst trade −₹6,743, worst week −₹9,567, average loss −₹2,367 against average entry premium ₹222.
  So on ₹1 lakh one lot breaks the −3 % day and −5 % week limits whatever the edge is: the limit failure is sizing.
- Engine slippage is 0.5 %/side, not 0.1 %. On the audit's own trades that costs ₹21.4k more over 2024-26 (+₹66.6k left).
- Still unexplained: the hunt run of the source config loses in 2025-26, where the audit made about +₹46.6k. Signals, fills
  (audit: stop/trail on closes, filled at the next bar's open; sim: filled at the signal bar's close) or data (audit skips
  options with fewer than 300 bars) must differ. Part A finds out which.

**Trailing straddle (trader_trail_straddle).**
- Quantsapp's +₹84k/yr is naked (4 fills a day), fills stops exactly at the level, leaves out STT and statutory charges, and
  covers one year (Oct 2025 to Sep 2026) including expiry days.
- The hunt version adds wings (8 fills a day). At engine costs that friction is about ₹350-430 per day (brokerage ₹20 per
  order plus GST, 0.5 % slippage per fill, STT 0.15 % on sells), roughly ₹6-7k a month at 16 trades: about the −5 %/month
  the hunt measured. Part B splits the gap into legs, days, costs and stop fills.

## Bug fixed in this round
trader_sim.py TS and ZH closed positions only at the exact exit minute; when that 1-min bar is missing the legs were carried
overnight (the KeyError the backtest session hit). Both now close at the first minute at or after the exit time. TS results
in LEADERBOARD.md may include a few such overnight carries; rerun TS when Part B runs.

## Run
`python3 research/hunt/round2_why.py` (Parts A and B, writes results/hunt/round2_why.json; `A` or `B` runs one part).
research/sim/engine.py now has `STOP_SLIP` (default 0.01, the old hard-coded value; results unchanged unless a script sets it).

## What to report
- Part A: matched / audit-only / sim-only trade counts, side and strike agreement, gross on matched trades vs audit net, and the
  20 audit-only and sim-only dates. If most gap is on matched trades, it's fills or prices; if it's unmatched trades, it's the signal.
  Then source config net by window at light and engine costs.
- Part B: one table, rows = legs × days × costs × stop fill, columns = 2021-23, 2024-26 and the Quantsapp window, net and
  per trade. The naked, all-days, no-cost, at-level row in the Quantsapp window should land near Quantsapp's +₹1.34L; each
  step back to our setting shows what each difference costs.

## Round-2 leads checked and not specced (12 Dec 2026)
- Quantsapp library "Overnight credit spread 15:20-09:20" (sell the richer side's 0.20-delta Nifty weekly, wing 4 strikes
  out, no stop): its own page shows 1 Oct 2025-30 Sep 2026, 242 trades, -Rs 9,066 before costs and -Rs 32,969 after
  Rs 20/order and slippage (statutory charges not even included), PF 0.89. Agrees with the repo's finding that narrow
  overnight spreads lose; nothing to add.
- Quantsapp "Turn-of-month long futures": same window, 13 trades, -Rs 73,254 before costs, worst trade -Rs 52,260.
  Dropped (loses, and 1 lot of futures needs well over Rs 1 lakh).
- Quantsapp "Post-large-down-day rebound" (buy futures after a -2 % day, hold 5 sessions): +Rs 59,351 on 3 trades, one
  of them +Rs 59,911. Too few trades to judge, and futures margin exceeds Rs 1 lakh.
- Lemonn "Simple option selling, only 3 losing months since 2024" (YouTube rgqt2-EHtgw): naked Nifty OTM2 strangle
  09:30-10:30 and ATM straddle 13:30-14:30 with 60 % leg stops, Sensex ATM straddle 13:30-14:30 with 35 % stops. Intraday
  naked selling: needs about 2+ lakh margin and is the family rounds 9-11 found dies on costs. Not specced.
- Reddit r/IndiaAlgoTrading, u/thippesh7 (tested 150+ Indian strategies on real costs): "Intraday option buying and
  selling setups almost all die on costs" and exact-fill platform backtests "flatter almost everything". Matches what
  this note found for Gap-and-Go and the trailing straddle.
