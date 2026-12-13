# round6_nr_expansion: Crabel narrow-range days (NR7, NR4, inside-day NR4), next-day straddle or range break

**Idea.** After the quietest day of the last 7 (NR7) or 4 (NR4), traders expect the range to expand the next day and
trade the break of the quiet day's high or low. It is one of the oldest day-trader setups and was never tried in rounds
1-5 (no spec mentions NR, inside days or Crabel; `grep -il "nr7\|inside day\|crabel" research/hunt/specs` is empty).
Round 1's trader_gng and the old ORB tests used the *same morning's* range; this uses the *previous day's* range and
only trades after compression.

## Sources (what they claim; not verified)
- Toby Crabel, *Day Trading with Short Term Price Patterns and Opening Range Breakout* (1990): the origin of NR4/NR7.
  Quantified Strategies says Crabel developed it "around 1990", calls it a volatility strategy that "complements
  mean-reverting strategies", and says it improved it with "one simple parameter" (paywalled; no figures visible):
  https://quantifiedstrategies.substack.com/p/we-improved-the-nr7-trading-strategy
- Unofficed (Indian F&O stocks, "since 2015", published 2023-09-19), NR7 + inside bar, entry on the break:
  intraday sell side +1,057,878 net points over 2,238 trades, buy side +278,052; next-day buy +626,661; 5-day buy
  +1,087,522. Implied win rates are only about 24-31 % and the positive/negative counts do not add up to the totals,
  so the table is shaky: https://unofficed.com/courses/backtesting-buddha/lessons/backtesting-narrow-range-inside-bar-strategy-using-python/
- TradingView idea "NIFTY fall expected after consecutive NR7 candles" (a single chart call, no statistics):
  https://www.tradingview.com/chart/NIFTY/ImlRzFmV-NIFTY-Fall-Expected-after-Consecutive-NR7-Candles (Thai mirror seen)
- LuxAlgo's NR4/NR7 explainer (definitions only): https://www.luxalgo.com/library/concept/nr4-nr7-narrow-range-bars.md

## Signals (signal day s, traded day n = next trading day)
- Range = full-day high - low (09:15-15:29), from `data/r13/idx_min.parquet` (Nifty 1-min, 2015 on).
- NR7: range(s) <= every range of the 6 days before. NR4: same with 3 days. IDNR4: NR4 and high(s) < high(s-1) and
  low(s) > low(s-1).
- ATR20 = mean range of the 20 days ending on s.

## Part A, index only (2015-26; halves 2015-20 / 2021-26, plus 2025-26)
1. Range ratio on day n: range(n) / ATR20, after a signal vs on all other days (Welch t of the difference).
2. Move ratio: |close 15:19 - close 09:20| / ATR20 on day n, same comparison. This is what a 09:20 straddle can catch.
3. Break follow-through: first 1-minute close on day n between 09:20 and 12:59 beyond high(s) (up) or low(s) (down);
   % return in that direction from that close to 15:14. Control: the same rule on all other days with the previous
   day's high and low.

## Part B, options (Python sim research/sim, 1 lot of 65, nearest expiry including expiry day; data 2021-11 on)
- `sd`: buy the ATM call and put at 09:20 on day n, exit 15:15, Rs 2,000 stop on marked P&L (2 % of capital).
- `buy`: on the break (09:20-13:00), buy the ATM call (up) or put (down), exit 15:15, Rs 1,500 stop.
- `ds100`: on the break, buy ATM and sell the strike 100 points further out (debit spread), exit 15:15, Rs 1,500 stop.
- 3 signals x 3 structures = 9 cells. Margin is the premium paid (about Rs 10-25k).

## How to run (Strategy env)
```
python3 research/r13/idx.py <folder with the debashis CSVs>    # only if data/r13/idx_min.parquet is missing
python3 research/hunt/round6_trader.py A    # -> results/hunt/round6_trader_index.json (key "nr")
python3 research/hunt/round6_trader.py B    # -> results/hunt/round6_trader.json ("NR ..." series), resumable
```
Part B also runs the Turtle Soup cells (round6_turtle_soup.md); score both with risk_overlay.py / research/r15/score.py
as in round 4.

## Pass bar (declared before any run)
Part A gate, per signal:
- `sd` goes on only if the move ratio after the signal beats other days with diff t >= 2 in both halves and 2025-26 is
  not lower than other days.
- `buy` / `ds100` go on only if the break return beats the control with diff t >= 2 in both halves and is positive in
  2025-26.
Part B, walk-forward split 2025-01-01 (IS 2021-11..2024-12): IS pick by Rs/month among cells whose gate passed; OOS
>= +1.5 %/month, worst day > -3 %, worst week > -5 %, peak margin <= Rs 1 lakh, at least 2 neighbouring cells
positive OOS, and round3_snoop.py over all 21 round-6 trader option cells (this spec and round6_turtle_soup.md) before
calling it a pass.

## What I expect
Indexes mean-revert intraday more than single stocks, and round 5 found the unconditional 09:20 straddle loses about
Rs 105 a trade before any filter. NR7 has to lift the next day's move by roughly a third over normal days to pay for
it. If the move ratio barely differs, the setup is folklore on Nifty, whatever it does on stocks.
