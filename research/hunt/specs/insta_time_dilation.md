# insta_time_dilation: "Time Dilation Theory" candle count (Instagram xaxis_9), sized for ₹1 lakh

**Strategy.** Count candles from a fresh swing extreme and fade the leg when it prints a new extreme exactly on candle 7, 9
or 13. Traded by buying one ATM weekly NIFTY option against the leg. Per-video notes: `results/hunt/insta_xaxis9_notes.md`.

**Sources.** Instagram xaxis_9, 40 reels, Nov-Dec 2026 (Tamil). Chart examples only, mostly forex/NAS100/gold, one NIFTY 4H.
No entry, stop, target, sizing or trade log is given; the full method is sold via Telegram DM. One unverified $4,107 prop-firm
payout screenshot. The rules below are our closest testable reading, not the seller's.

**Pre-check (2026-12-12, Yahoo index bars, no costs).** On NIFTY/BANKNIFTY daily, 60m, 15m and 5m, leg lengths fall smoothly
with no bump at 13, and the fade at N = 7/9/13 is no better than at N = 6/8/10/11/12/14. Expect this spec to fail; it exists so
the claim is settled on our 1-minute data with real option costs.

**Underlying.** NIFTY spot 1-minute, resampled to 5m, 15m and 60m (09:15-anchored). Weekly options, current expiry.

**Signal (causal).**
- Swing low at bar i: Low[i] is the lowest of bars i-2..i+2 (known at the close of bar i+2). Swing high mirrors it.
- Candle 1 = first bar at or after i with Close > Open (after a swing low) or Close < Open (after a swing high). Doji counts
  for neither (the reels don't say; `doji` flag below lets it count for both).
- Candle N = candle 1 + N - 1, all bars counted (variant `skipopp`: opposite-colour bars are not counted, as in the public TDT notes).
- Signal at the close of candle N if N is in the set, candle N is past i+2, and its High (up-leg) is the highest since i, or
  its Low (down-leg) the lowest since i.
- Up-leg signal → buy ATM PE; down-leg signal → buy ATM CE. One position at a time; no new entry after 14:45; flat by 15:15.

**Exit.**
- Stop: NIFTY trades beyond the high (PE) or low (CE) of candle N, checked on 1-minute closes.
- Time exit after H bars of the signal timeframe, or 15:15.
- Option leg stop cap: exit if premium falls 40 % from entry (gap protection).

**Sizing for ₹1 lakh.** 1 lot (65). Premium outlay ~₹8-15k; planned loss per trade capped at ₹2,000 via `cap2000`
(exit when the option is down ₹2,000 for the lot). Margin = premium only.

**Costs.** Repo engine defaults: brokerage ₹20/order, STT 0.15 % on option sale premium (from 1 Apr 2026), exchange and
SEBI fees, GST, stamp duty, slippage model. Run once more with 2× slippage.

**Parameters (pre-declared).**
- tf {5m, 15m, 60m} × N set {`tdt` = {7,9,13}, `c13` = {13}, `c9` = {9}, `ctrl` = {6,8,10,11,12,14}} × H {3, 5, 13} ×
  count {all, skipopp} = 72 cells, plus `doji` on the IS pick.
- The `ctrl` cells are the control: TDT only has an edge if `tdt`/`c9`/`c13` beat `ctrl` at the same tf/H/count.

**Out-of-sample protocol.** As the leaderboard: pick on 2021-11..2024-12, report 2025-01..2026-11.
1. Primary question: do the `tdt` cells beat the matching `ctrl` cells OOS, in %/month and per trade? Report the paired difference.
2. IS pick = best IS %/month among cells with worst day ≥ -3 %, worst week ≥ -5 %, ≥ 30 IS trades; report its OOS once.
3. 2× slippage on the pick. Neighbour check: adjacent H and tf must also be positive OOS.
4. Pass only if the pick earns ≥ 1.5 %/month OOS on ≥ 40 trades **and** beats its `ctrl` twin; otherwise Tier 3.
