# round11_youtube_hero_zero: expiry-day 14:00 ATM breakout buy, target twice the trigger

Owner: thread that read the math_trade_hub YouTube channel (2026-12-14). Status: spec only, not run. Sources and claims:
`round11_youtube_SOURCES.md`. Code to write: `research/hunt/round11_youtube.py hero A|B`.

## Source (as he says it in ZDonNIa5Ij4, 2026-11-19, translated from Tamil)
- Expiry day only: NIFTY on its expiry (Tuesday), SENSEX on Thursday.
- Input: the index's **14:00 5-minute candle open** (his SENSEX example 82564). The indicator then shows the nearest
  strike (82600), an **entry price** (192) and a **final target** (385, about twice the entry); a mid target is his own
  optional safe exit. He marks the entry and target lines on **both** the CE and the PE of that strike.
- Entry: whichever premium breaks above the entry line; he adds a buffer (SENSEX 10 points, NIFTY 3-5) because the
  price often touches the line and rejects. Example: line 192, filled at 202 on the next 5-minute candle.
- Exit: just under the final target (385 -> 375), "it often touches the target exactly and reverses".
- **No stop loss** ("there is no stop loss in this"). Only trade it when the day is already well in profit from the
  intraday trades; skip it if the day is in loss.
- Entry price formula: not stated.

## Assumptions
- Strike: nearest to the 14:00 open, rounded to 50 (NIFTY) / 100 (SENSEX).
- Entry line E per option: (e1) E = 1.25 x that option's 14:00 premium; (e2) E = 1.5 x; (e3) E = premium + 0.5 x the
  14:00 ATM straddle. (His example, about 192 against an estimated 14:00 premium of 130-160, is closer to e1/e3; the
  14:00 premium was not visible.) Target T = 2 x E. Buffer: NIFTY 4 points, SENSEX 10.
- Entry when a 1-minute close is above E + buffer, from 14:00 to 14:45, first side to trigger only (one trade a day).
- Exit at T - buffer, else **15:10** (the cache predates the 7 Dec 2026 change to settlement on the 15:00-15:30 VWAP,
  see trader_zero_hero; flat before 15:15 keeps the old and new rules comparable).
- The "only when the day is in profit" filter is report-only: it can be joined to round11_youtube_math_levels days.

## Why this is new / overlap with TESTED_FAMILIES
Close relatives failed: round 1 trader_zero_hero (cheap OTM buys at 13:00-14:00, trend/fade, 50 % stop: -0.1 %/mo
OOS) and B "time-of-day windows for straddle buy" and round 5 intraday_long_vol (an afternoon straddle needed Rs 440
gross and made -Rs 105). New: an **ATM** strike, a **stop-entry on either side** (a breakout buy, not a timed buy), a
target at twice the trigger and no stop. In effect it buys gamma only once the afternoon has started to move. Low prior.

## Part A, gate (no costs)
Data: NIFTY option cache (`data/cache/nifty_5y.bin`, expiry days 2021-11..2026-11, about 250 days); SENSEX cache
2025-09 on (OOS twin only). Mid prices.
1. Context (report): realised |NIFTY move| 14:00 -> 15:10 vs the 14:00 ATM straddle, by year.
2. Gate: for (e1, no stop), mean gross premium points per trade >= 2 x round-trip friction (2 x 2 x max(0.5 %, 0.10)
   of E, plus Rs 40 / lot size), IS 2021-11..2024-12 t >= 2; > 0 in OOS 2025-26.
3. Report the share of trades that reach T, that expire near zero, and the worst single trade in % of capital.
If gate 2 fails, stop and log; the family joins trader_zero_hero.

## Part B, options with costs (only if Part A passes)
Rs 1 lakh, 1 lot. Cells (6): entry {e1, e2, e3} x stop {none (his rule), 50 % of E}. Without a stop a NIFTY lot risks
about 65 x E (Rs 6-13k, 6-13 % of capital) and a SENSEX lot about 20 x E (Rs 3-4k): above the user's 1-2 % per trade,
so the no-stop cells are reported but cannot pass; the tradeable cells use the 50 % stop. Fills and costs as HANDOFF
section 1; 2x slippage rerun for the pick.

## Pass bar (declared before any run)
IS 2021-11..2024-12, OOS 2025-01 on. IS pick = best IS %/month among the 3 stopped cells with IS worst day >= -3 % and
>= 30 IS trades. OOS: >= 1 %/month on its own (it runs on one day a week, an add-on to an intraday strategy), t >= 2,
worst day >= -3 %, SENSEX twin not losing, positive at 2x slippage, SPA_c p <= 0.10 over the 6 cells.
