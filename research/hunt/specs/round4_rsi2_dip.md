# round4_rsi2_dip: Connors RSI(2) daily reversal, held 1-5 days as a 50/100-point credit spread

## Why this is a new source of edge
Three rounds of near-misses are one family: intraday or overnight continuation of a move (12:30 expiry trend buy,
Strategy M at 15:20). This spec bets the other way and on another clock: a short-term daily **reversal** inside the
long-term trend, held for days. It trades on any weekday, not on expiry day, and its P&L comes from Nifty's daily
closes, not from the expiry-day afternoon.

## Where it comes from
- Larry Connors' 2-period RSI rules, as StockCharts ChartSchool summarises them: trade with the 200-day SMA, buy when
  RSI(2) dips below 5 or 10, short above 95 or 90, "exiting long positions on a move above the 5-day SMA", and Connors
  "does not advocate using stops" (https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/rsi-2).
- An Indian practitioner version for NSE stocks and index futures uses the same long rules with RSI(2) < 10, held
  "for one to five trading days", with a hard stop added (https://onetradejournal.com/strategies/rsi-2-strategy).
  That page gives no Nifty backtest, and I found no published Nifty test; Part A is that test.

## Rules (Nifty, decided and traded at 15:20 on the 15:19 close)
- Close = Nifty spot at 15:19 each day; SMA200, SMA5 and Wilder RSI(2) on those closes (today's included).
- Long: close > SMA200 and RSI(2) < thr. Short: close < SMA200 and RSI(2) > 100 - thr. thr in {5, 10}.
- Exit at 15:20 on the first later day whose close is above SMA5 (long) or below SMA5 (short), or on day 5, whichever
  comes first. One trade at a time; a new entry can come the day after an exit.
- Structure, 1 lot, nearest expiry that is not today: long = sell the ATM put, buy the put 50 or 100 points lower;
  short = sell the ATM call, buy the call 50 or 100 points higher. Neighbour: the 50-point spread with the short strike
  one strike out of the money. On the expiry day, at 15:15, close and reopen the same structure in next week's contract
  if the trade is still on.
- Trade stop: close everything when the trade's marked loss reaches Rs 2,000. Gaps are capped by the width: about
  Rs 3,250 (50) and Rs 6,500 (100) before credit.

## How to run
```
python3 research/hunt/round4_daily.py A   # index check -> results/hunt/round4_daily_index.json
python3 research/hunt/round4_daily.py B   # 12 option cells (this spec: the 6 "RSI2" rows) -> results/hunt/round4_daily.json
```
Part A uses data/r13/idx_daily.parquet (Nifty closes from 2015). If it is missing the script falls back to the option
store and says so; then SMA200 starts in 2022-09 and Part A has far fewer trades. Score Part B with risk_overlay.py as in
round 3; `_meta` in the JSON holds trade, stop, roll and stale-quote counts per cell.

## Pass bar (declared before any run)
Part A, index (no costs), must pass before Part B is read:
1. Mean trade return > 0 in both 2015-20 and 2021-26, and above the drift a random hold of the same length would earn
   (`excess_pct` > 0) in both.
2. Full-sample t >= 2 on trade returns for at least one thr, and at least 60 % of years positive.
3. Mean trade >= 0.25 % (about 60 Nifty points): a 50-point spread keeps at most its credit (about 25 points), and the
   round-3 lesson was that thin edges die in friction.
Part B, options, walk-forward split 2025-01-01:
4. Pick the best of the 6 RSI2 cells by in-sample Rs per month; out of sample it must earn >= +1.5 %/month on Rs 1 lakh,
   worst day > -3 %, worst week > -5 % (with the weekly kill switch), peak margin <= Rs 1 lakh, and at least 2 of its
   neighbours (same thr other structures, same structure other thr) positive out of sample.
5. Stale quotes: if `stale_marks` is large in a cell, read its 2021-24 rows as less reliable (Dhan's chain is ATM +-10
   strikes; legs that fall outside are marked at intrinsic value or clipped to the spread's 0..width range).

## What I expect, so a pass or fail means something
Reversal edges on US indices have been strong since the 1990s; on Nifty 2021-26 the trend-buy near-misses say short-term
continuation, not reversal, has paid intraday. If Part A fails on 2021-26 while 2015-20 passes, the daily reversal has
gone the same way and the family should be dropped, not tuned.
