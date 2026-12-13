# round6_turtle_soup: fade failed 10- and 20-day breakouts (Raschke's Turtle Soup), as Nifty credit spreads

**Idea.** Round 4 (round4_swing_trend) found Donchian breakouts on Nifty earn less than drift since 2021 (DON 55/20
excess -1.13 % over 2021-26, DON 20/10 excess t -0.75). If breakouts fail more often than they run, the trade is the
fade: buy when a new N-day low is made and immediately rejected, sell when a new N-day high is rejected. That is Linda
Raschke's "Turtle Soup", built to prey on Turtle-style breakout buyers. No earlier spec fades breakouts (round 4's
RSI2 dip buys short-term weakness inside an uptrend; this needs a failed N-day extreme and has no trend filter).

## Sources (what they claim; not verified)
- Laurence Connors and Linda Bradford Raschke, *Street Smarts: High Probability Short-Term Trading Strategies* (1995),
  as summarised by New Trader U: a new 20-day low, "the previous 20 day low in price must have happened a minimum of
  four days ago", buy back above the old low, "only valid for one day", stop just under the day's low; mirror for
  highs: https://newtraderu.com/2020/08/15/turtle-soup-trading-strategy
- Oxford Capital Strategies tested Turtle Soup on 42 futures markets, 1980-2011, channels 10-100 and time exits 1-40
  days, and rated it **"D"** (its lowest grade; figures only in images): https://oxfordstrat.com/?p=5614. So the
  prior is weak; the reason to test it here is our own round-4 finding that Nifty breakouts fail.

## Rules (close version, one Nifty close per day at 15:19, trade at 15:20)
- Long setup on day i: the low up to 15:19 breaks the lowest full-day low of the previous N days (N = 20 or 10), that
  old low is at least 4 trading days old, and the 15:19 close is back above it. Enter long at 15:20.
- Short setup: mirror with highs.
- Exit at 15:20 after `hold` trading days (3 or 5), or earlier at 15:20 on the first close beyond day i's low (long)
  or high (short). One trade at a time.
- Cells: TS20 h3, TS20 h5, TS10 h3, TS10 h5.
- Options (Part B): round4_daily.Daily structures, nearest non-today expiry, ATM put credit spread for a long signal or
  call credit spread for a short, 50 or 100 points wide, or 50 wide one strike out of the money (ps50, ps100,
  ps50otm1); rolled at 15:15 on the weekly expiry day while the hold lasts; Rs 2,000 trade stop. 12 cells. Margin for a
  one-lot 50-100 point spread is about Rs 30-70k.

## How to run (Strategy env)
```
python3 research/hunt/round6_trader.py A    # index check -> results/hunt/round6_trader_index.json (key "ts")
python3 research/hunt/round6_trader.py B    # options -> results/hunt/round6_trader.json ("TS..." series), resumable
```
Needs `data/r13/idx_min.parquet` (built by research/r13/idx.py from the debashis Kaggle CSVs plus the Upstox lake).

## Pass bar (declared before any run)
Part A, index, 2015-26 (4 cells): excess over the random-hold drift > 0 in both 2015-20 and 2021-26, full-sample
t_excess >= 2.5, and 2025-26 not negative. Only cells that pass go to Part B.
Part B, walk-forward split 2025-01-01: as round6_nr_expansion.md (IS pick; OOS >= +1.5 %/month, worst day > -3 %,
worst week > -5 %, margin <= Rs 1 lakh, >= 2 neighbours positive OOS; round3_snoop.py over all 21 round-6 trader cells).

## What I expect
Signals are rare (a 20-day extreme rejected the same day), maybe 10-20 a year per side, so even a real edge may not
reach t 2.5. The 10-day version trades more. If the round-4 breakout failure was luck, this fails too, and that is
worth knowing before anyone builds on "fade the breakout".
