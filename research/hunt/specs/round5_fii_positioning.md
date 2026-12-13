# round5_fii_positioning: trade what foreign institutions hold in index futures (NSE participant-wise OI)

## Why this is a new source
Rounds 1-4 used only Nifty prices, the option chain (premiums, OI, IV, skew) and the calendar. None used **who**
holds the positions. NSE publishes, after every session, index-futures contracts held long and short by four groups
(Client, DII, FII, Pro): `fao_participant_oi_DDMMYYYY.csv` on its derivatives reports page (as AlgoTest describes it,
https://algotest.in/blog/participant-wise-open-interest.md). Indian traders and brokers quote the FII long/short
numbers every day; this spec tests the three rules they actually state.

## What practitioners claim (their words, not verified)
- HDFC Securities' Nandish Shah, in Business Standard (Aug 2025): in four cases since March 2020 when the FII long-short
  ratio in index futures fell below 0.15 at the start of an F&O series (29-Sep-2022, 29-Mar-2023, 26-Oct-2023,
  30-May-2024), "the Nifty had moved higher on all four occasions", averaging more than 7 % over the series
  (https://www.business-standard.com/amp/markets/news/fiis-hold-10-short-bets-for-every-long-trade-in-index-futures-125080700077_1.html).
- Marketcalls (Sep 2016 to Sep 2026, 2,476 sessions): Nifty annualised about 6 % after FII net-short days and about 17 %
  after net-long days, and it rose over the next 30 sessions "more than 90 %" of the time after FIIs flipped back to net
  long. The article itself calls its observations "observational, not a statistical test" and warns that most FII shorts
  hedge cash holdings (https://www.marketcalls.in/futures-and-options/what-do-we-actually-know-about-fii-index-futures-shorts.html).
- AlgoTest's guide says the report shows "positions, not evidence of a profitable trading signal". Four cases and a
  claim without a sample size are why this needs a real test.

## Rules (signal from day t's file, published after the close; trade at 15:20 on day t+1)
- FII_EXT: FII long % = long / (long + short) index-futures contracts, 5-day mean. When it is at or below the 10th
  percentile of its trailing 250 trading days, go long for 5 or 20 trading days. No short arm, because the sources
  disagree on what a crowded FII long means.
- FII_FLIP: FII net contracts (long - short) cross from <= 0 to > 0: long for 5 or 20 days; from >= 0 to < 0: short.
- FII_SER: on the first trading day of a monthly F&O series (the day after the monthly expiry: last Thursday of the
  month until Aug 2025, last Tuesday from Sep 2025, earlier when a holiday), if FII long / short < 0.15, go long until
  that series' expiry.
- One trade at a time per rule. Options as in round4_rsi2_dip.md: nearest non-today expiry, ATM put credit spread
  (long signal) or ATM call credit spread (short signal), 50 or 100 points wide or 50 wide one strike out of the money;
  rolled at 15:15 on the weekly expiry day while the hold lasts; Rs 2,000 trade stop.

## How to run
```
python3 research/hunt/round5_participant.py fetch   # one CSV per trading day since 2016 into data/hunt/participant_oi/
python3 research/hunt/round5_participant.py A       # index check -> results/hunt/round5_participant_index.json
python3 research/hunt/round5_participant.py B       # only if Part A passes -> results/hunt/round5_participant.json
```
The fetch reads `nsearchives.nseindia.com` (free, about 2,600 small files, 0.4 s apart). This session could not reach
that host (the proxy refused it), so the data step has not been tried. If the backtest environment cannot reach it
either, report that and stop; do not substitute a third-party mirror without the user's word, since several of the
sites that republish this data are paid.

## Pass bar (declared before any run)
Part A, index, 2016-26 (seven rule/hold cells shared with round5_client_crowding.md):
1. Excess return over the random-hold drift (`excess_pct`) > 0 in both 2016-20 and 2021-26.
2. Full-sample `t_excess` >= 2.5 (stricter than 2 because seven cells are tried), and 2025-26 not negative.
3. FII_SER has only a handful of trades; it can pass only as a sign check (all halves positive) and goes to Part B
   only alongside another rule that passes 1-2.
Part B, options, walk-forward split 2025-01-01: as round4_rsi2_dip.md item 4 (IS pick by Rs/month; OOS >= +1.5 %/month,
worst day > -3 %, worst week > -5 %, margin <= Rs 1 lakh, >= 2 neighbours positive OOS). If a cell passes, run
round3_snoop.py over all 21 option cells of both round-5 specs before calling it a pass.

## What I expect
Most FII shorts are hedges, so the level alone is probably noise; the flip and the extreme are the parts with a story
(short covering). A pass on 2016-20 that fails on 2021-26 means the crowd has learned the signal, like the round-4
calendar effects.
