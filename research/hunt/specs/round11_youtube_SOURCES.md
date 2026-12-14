# round11_youtube sources: math_trade_hub (YouTube), read 2026-12-14

Channel: math_trade_hub, "MTH", https://www.youtube.com/channel/UCQ_Jdi297L1q7Dx_ZOn5Q0Q (handle @math_trade_hub),
about 1.05k subscribers, 99 videos, spoken in Tamil. The user asked for this channel's maths-based setups to be
extracted and backtested (2026-12-14).

How it was read: the channel's video list in a browser (Latest and Oldest), the descriptions, and YouTube's
auto-generated Tamil transcripts of two videos, translated here. Playback itself showed "Video unavailable" in the cloud
browser, so the charts on screen were **not** seen; levels and numbers below come from what he says aloud.
The indicators are his own TradingView scripts; their code and formulas are not public (no source, no write-up in the
descriptions). The channel links a private Telegram group, which was not joined. Everything a spec needs from the
formula is therefore an assumption, named in each spec.

## Two indicators, three setups
1. **"MTH first 5 min ORB (Options)" indicator** (videos Jul..Nov 2026; e.g. 8o5eO5-e0lo 2026-07-13 "MTH-Options V2",
   0PMWOIdJv00 2026-08-03 "Explained", 9iL1fbX5R2Q 2026-08-04 expiry, _tQB_tdXiUY 2026-08-18, qsfMLXGYmXw 2026-10-06
   "5 mins ORB Explained"). Transcript of 8o5eO5-e0lo read. -> `round11_youtube_orb_confirm.md`.
2. **"MTH Math Indicator", intraday levels** (from 2026-11-19; ZDonNIa5Ij4 "Math Indicator for Intraday & Hero Zero",
   19:53, about 1.4k views, transcript read in full; later daily videos IZP-LMLFPE4, mQrormh6UjU, 1q69h2BPwJY,
   oMoQ8TcUudM "sideways entry", b6x1yqudakY "performance"). -> `round11_youtube_math_levels.md`.
3. **"MTH Math Indicator", Hero Zero** (expiry day after 14:00; same video ZDonNIa5Ij4; CbVZCqSuTKM 2026-11-23
   "No Hero Zero entry"). -> `round11_youtube_hero_zero.md`.

## What he claims (unverified)
- Video titles report daily results such as 42-320 "points" captured, including expiry days, and one losing day of
  -34 points. No trade log, no costs, no account size, no win rate over time. These are hand-picked chart walk-throughs.
- ZDonNIa5Ij4 (Thursday 2026-11-19): three NIFTY intraday entries of 17, 26 and 20 premium points (63 in all); one
  SENSEX Hero Zero buy at about 202, exited about 375 ("about 172 points, around 90 %").
- 8o5eO5-e0lo: one ORB entry, call bought about 260, about 80 points captured; "works best on Monday and Tuesday"
  (NIFTY weekly expiry is Tuesday).

## Testability ranking (most testable first)
1. math_levels: daily, intraday, many trades; entry/exit/stop stated; only the level formula is unknown.
2. orb_confirm: stated rules, about one trade a day at most; the reference premium line is unknown; close to the
   ORB family that has failed before (TESTED_FAMILIES C), with a new confirmation step.
3. hero_zero: expiry days only (about 50 NIFTY a year, SENSEX OOS only), the entry price formula is unknown, no stop,
   and it overlaps round 1 trader_zero_hero (failed). Lowest prior.
