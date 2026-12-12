# round2_sar_spread: Supertrend stop-and-reverse, one-sided credit spread

**Source.** Lemonn with Darshan Rathod, "Stupid Simple Options Selling Strategy — No Stop Loss, Just Stop & Reverse",
YouTube k3AtM-2gu90 (about Oct 2026, Hindi; rules read from the auto transcript, 12 Dec 2026).
The source's own backtest is a TradingView futures run, 1 Mar to Aug (6 months): "30 plus" % return, about 2.5 % drawdown,
58 of 105 trades profitable, profit factor 2.7. It says the options version "enhances" this, with no numbers. Unverified:
futures, one 6-month window, and likely Sensex ("best results in Sensex").

**Why it might fit Rs 1 lakh.** One short and one hedge (about Rs 45-55k margin), never naked, no stop orders to slip:
the exit is the opposite signal. It answers round 1's two failure causes: friction from many legs (2 legs, not 4-8)
and sizing (a defined-risk spread instead of 1 lot of premium buying with a far stop).

## Rules (source)
- Nifty (or Sensex) spot, 3-minute Heikin-Ashi candles, Supertrend ATR 10, factor 3.
- When Supertrend flips up, mark the flip level; go long once price trades 0.1 % above it. Flip down: short once price
  trades 0.1 % below it. No stop loss: each entry closes the opposite position (stop and reverse). Never take the same
  direction twice in a row; a flip that never reaches the buffer is ignored.
- Long = OTM put credit spread; short = OTM call credit spread. Monthly options only, strikes on the 100-point grid.
  Net credit 90-140 (source: outside that band "it becomes a loss-making strategy"). Hedge no more than 2.5 % of the
  index from the short (example: sell 24800 CE at 110, buy 25400 CE at 20, credit 90).
- Roll: from the 1st to the 15th trade the current monthly; after the 15th move to the next monthly, same strikes.
- Positions are held overnight.

## As coded (`research/hunt/round2_sim.py`, class SAR)
- HA and Supertrend built from 1-min spot into 3-min bars, state carried across days (Wilder ATR on HA ranges).
  Flip level = the band the HA close crossed. Trigger checked on 1-min closes up to 15:15; fills at that minute's close.
- The store has only this week (rank 0) and next week (rank 1), so the monthly is proxied by the weekly `rank`
  (default 1 = next week). `roll`: at 15:15, when the held expiry has `roll` trading days or fewer left, close and
  reopen the same direction in the next eligible week. Spread choice: short = the OTM 100-point strike whose net credit
  against a hedge `width` points further out is closest to `credit`.
- Also writes `results/hunt/round2_sar_signal.json`: the signal as 1 lot of spot points between flips, no costs.
  If that is not clearly positive on Nifty, the options version cannot be (stop there).

## Grid (17 configs)
rank {1, 0} x width {300, 600} x credit {60, 115} x buffer {0.1, 0.2} %, roll 1; plus r1 w600 c115 b0.1 roll3.
Credit 115 is the source's band; 60 is the same band scaled for a 1-2 week option instead of 2-4 weeks.

## Data window and test
- Wide next-week chains exist from 2024 (Breeze, then Upstox). 2021-23 is Dhan (next week ATM +/-3 only), where a
  600-point hedge on rank 1 is often missing and the spread is skipped. So: in-sample 2024-01..2024-12, out-of-sample
  2025-01..2026-11 for rank 1; the usual 2021-24 / 2025-26 split for rank 0 (current week ATM +/-10 covers 300-wide).
- Score with risk_overlay.py on Rs 1 lakh: day stop -3 %, week cap -5 %, margin <= 1 lakh.
- Pass bar: signal points PF > 1.3 in both windows, and the options version >= +2 %/month OOS with worst day > -3 %.

## Risk notes
- Max loss per spread is (width - credit) x 65: about Rs 15.6k at w300 c60, Rs 31k at w600 c115. A gap through the short
  overnight can take most of that before the next signal; the day stop cannot prevent a gap.
- On synthetic random-walk data (smoke test only) the signal flipped about twice a day; on real data expect fewer.
  Each flip is 4 fills; at 2 flips a day friction alone is about Rs 25-30k a month, so the flip count decides it.
