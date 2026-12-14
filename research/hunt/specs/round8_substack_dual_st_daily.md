# round8_substack_dual_st_daily: weekly SuperTrend filter, daily SuperTrend flip, buy-stop above the flip bar

Owner: thread from the Quantinuous Substack read (2026-12-14). Status: spec only, not run. Code to write:
`research/hunt/round8_substack.py stday A|B` (Part B can reuse the `Daily` class in round4_daily.py).

## Source (claims, unverified)
Quantinuous.net, "Gold -35%, Silver -65%: Buy, Sell, or Short? Let the Rules Decide", 2026-11-29,
https://quantinuous.substack.com/p/gold-35-silver-65-buy-sell-or-short . MCX Gold and Silver, 2018 to now:
Gold 30 trades, win rate 50 %, average winner 5,600 vs loser 1,800 points, PF 3.09, recovery after max DD over 780
trading days; Silver 26 trades, PF 10.42, Sharpe 0.78, longest drawdown 1,273 days. The same weekly/daily rule is used
on sector ETFs in "The Only SuperTrend ETF Strategy You Need" (2026-11-01), with no backtest. The post's short-side text
has copy errors ("we only take long setups", "buy order below the low", stop "trails upward"); the mirror below is my
reading. Fills on gap opens are not described (a reader asked; no answer).

## Overlap with earlier work
round4_swing_trend tested multi-week Donchian breakouts on Nifty closes as rolled credit spreads: t_excess -0.75 and
-0.1, both halves weak; it cited a TradingView "NIFTY Options - Dual Supertrend Strategy" with no rules. This spec is
the same family (slow trend following on Nifty), so its gate also asks it to beat the round-4 Donchian numbers.
Commodities trend far more than Nifty; the source's profit factors on gold/silver say little about Nifty.

## Rules (Nifty, daily bars from data/r13/idx_daily.parquet o/h/l/c, weekly bars Monday-Friday from the same)
- SuperTrend(10, 3) on weekly and daily bars (Wilder ATR). Weekly state = last completed week's (no peeking at the
  current week).
- Long setup: weekly bullish and the daily SuperTrend flips from bearish to bullish on day d. Buy-stop at high(d):
  enter on the first later day whose high trades through it, filled at max(open, high(d)) (gap opens fill at the open;
  this is my fill rule). The setup is cancelled if the daily SuperTrend flips back first.
- Stop and exit: daily SuperTrend level, trailing; exit at the close of the day whose close is below it (decided on the
  15:19 close, traded 15:20, as round 4).
- Short mirrored: weekly bearish, daily flip to bearish, sell-stop at low(d), exit on a close above daily SuperTrend.
- Variant `noweekly`: drop the weekly filter (control for what the filter adds).

## Part A, index pre-check (gate; no options, no costs)
Per trade: points in the trade's direction, holding days, and the drift a random hold of the same length would earn
(same method as round4_daily.py `part_a`). Report for 2015-20, 2021-26, by side, and for `noweekly`.
1. Mean excess > 0 in both 2015-20 and 2021-26; full-sample t_excess >= 2 (or, with fewer than 40 trades, both halves
   positive and 2025-26 positive).
2. Short side mean > 0 in at least one half (else it is a long-Nifty bet in disguise).
3. The weekly filter helps: mean excess with it >= without it.
4. Beats round4_swing_trend's best Donchian t_excess (-0.1) by at least 1.0.
Fail any: stop and log.

## Part B, options (only if Part A passes)
Same trades as rolled credit spreads, the three round-4 structures (ps50, ps100, ps50otm1: sell ATM on the protected
side, buy 50/100 points out; nearest expiry not today; re-centred and rolled at 15:15 on expiry day), Rs 2,000 trade
stop, 1 lot. Plus the always-long control from round4_swing_trend's item 3 if only the long side worked.

## Pass bar (declared before any run)
Walk-forward 2025-01-01. IS pick of the 3 cells by IS Rs/month with the usual IS limits; OOS >= 3 %/month (expect few
trades, so also report trades), t >= 2 or, below 30 OOS trades, all 3 cells positive OOS; worst day >= -3 %, no week
below -5 %, margin <= Rs 1 lakh, positive at 2x slippage, SENSEX twin not losing (2025-09 on, report only if fewer than
5 trades).
