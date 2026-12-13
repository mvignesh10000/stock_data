# round4_swing_trend: Turtle-style Donchian breakout on daily closes, held for weeks as a rolled credit spread

## Why this is a new source of edge
Every strategy tested so far closes within a day or after one night. This one holds a direction for weeks, so the edge it needs is multi-week trend persistence in Nifty, not the expiry-day afternoon
move. One trade every month or two also keeps costs per trade small next to the move it is trying to catch, the failure
that sank Gap-and-Go and the Supertrend spread in round 2.

## Where it comes from
- The Turtle rules as IG summarises them: System 1 enters on "a simple 20-day breakout" and exits on "a 10-day low for
  long positions, and a 20-day high for shorts"; System 2 uses "a 55-day breakout" with a 20-day exit
  (https://www.ig.com/en/trading-opportunities/turtle-trading--what-is-it-and-what-are-the-rules--180904).
  This spec uses closes only and a symmetric exit (10 days for both sides in System 1), to avoid using today's high/low
  before 15:20.
- Indian traders run the same idea on Nifty options as positional Supertrend or breakout systems (TradingView scripts
  such as "NIFTY Options - Dual Supertrend Strategy", https://in.tradingview.com/script/uGBRC9VR-NIFTY-Options-Dual-Supertrend-Strategy/,
  whose page gives no rules or results). Donchian is used here because its rule has no tuning beyond two lengths.

## Rules (Nifty, decided and traded at 15:20 on the 15:19 close)
- (N, X) in {(20, 10), (55, 20)}. Long when today's close is above the highest of the previous N closes; exit when it is
  below the lowest of the previous X closes. Short mirrored. An exit and an opposite breakout on the same day flip.
- Structure, 1 lot, as in round4_rsi2_dip.md: long = ATM put credit spread 50 or 100 points wide (short = ATM call
  credit spread), or the 50-point spread one strike out of the money; nearest expiry that is not today; rolled at 15:15
  on the expiry day into next week's contract while the position is on. Each roll re-centres the short strike on the
  current ATM, so a trend keeps earning credit each week instead of the spread running fully into the money once.
- Trade stop: close when the trade's marked loss since entry, rolls included, reaches Rs 2,000; the system then waits
  for the next fresh breakout.

## How to run
Same script as round4_rsi2_dip.md (`research/hunt/round4_daily.py A` then `B`); this spec is the 6 "DON" rows.

## Pass bar (declared before any run)
Part A, index (no costs):
1. Mean trade return above the random-hold drift (`excess_pct` > 0) in both 2015-20 and 2021-26, for at least one (N, X).
2. Full-sample `t_excess` >= 2, or (with fewer than 40 trades) both halves positive and 2025-26 positive.
3. The short side's mean > 0 in at least one half; if only the long side works, the system is a disguised long-Nifty
   bet and Part B must beat a plain always-long put spread rolled weekly (report it from the same code with an always-on
   long signal if Part B is reached).
Part B, options, walk-forward split 2025-01-01: same as round4_rsi2_dip.md items 4-5 on the 6 DON cells.
Book: if both specs reach Part B, report the RSI2 pick plus the DON pick summed by day. A reversal system and a trend
system should rarely lose together; the book must still meet every limit.

## What I expect
Single-index trend following is usually weak; Nifty's 2021-26 rally may make the long side look good for the wrong
reason, which is why item 3 asks for the short side and the always-long control.
