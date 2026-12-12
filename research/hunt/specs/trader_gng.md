# trader_gng: Gap-and-Go option buying, sized for ₹1 lakh

**Strategy.** Trade the opening-range break only in the direction of the morning gap, by buying a weekly NIFTY option.
This is the "Gap-and-Go" half of the Gap-and-Go → Williams chain. The Williams half is dropped: our own replication
(results/audit_v9/gap_williams.json, 2024-26) found it loses (149 trades, −₹21.9k) while Gap-and-Go alone made
₹87.9k on 1 lot, PF 1.36, every year positive (2024 +₹41.4k, 2025 +₹30.0k, 2026 +₹16.5k), DD ₹20.1k, correlation with
the expiry fly −0.02. It is the only buying idea in this repo that has survived a replication so far.

**Sources.**
- u/curioussharma-007, r/IndiaAlgoTrading, Nov 2026: rules post and live logs (reddit.com/r/IndiaAlgoTrading/comments/1xebjqi,
  /1y6pv24, /1xyd61u). Claims 2015-26 backtest, 1,396 trades, 45 % win rate; per-trade edge fell from ₹2,394 (2015-26) to ₹860
  (2023-26); walk-forward fit 2015-20 / test 2021-26 positive. Live: screenshots only, no verified P&L link. Not a seller,
  but promotes his own site. Rules decoded on faketrades.in (28 Nov 2026); FakeTrades' own re-test shows −264 %, which
  conflicts with ours and his: treat as a decode error, unconfirmed.
- Independent caution: u/thippesh7 and u/Finance__broski (r/IndiaAlgoTrading, 2026) report that most intraday buying setups
  die on costs; long ATM weeklies had no positive cell in a 5-year grid. Hence the cost stress below.

**Underlying.** NIFTY weekly options (current expiry, including expiry day unless `noexp1`).

**Entry.**
- Gap = NIFTY 09:15 open vs previous day's 15:15 close. Only the gap's direction is traded.
- Opening range = high and low of 1-minute closes 09:15-09:45; W = high − low.
- Trigger: first 1-minute close above high + 0.10W (buy CE) or below low − 0.10W (buy PE), checked 09:46-12:00. Enter at that close.
- Stand down for the day if the opposite band breaks first, if NIFTY touched the previous 15:15 close before the break, or if nothing breaks by 12:00.
- Optional skip (`skip1`): gaps of 0.2-0.5 % when the previous close is ≥ 2.5 % above its 20-day average (source says this band lost 34 of 35 trades since 2021).

**Strike.** `itm` points in the money from the ATM at the signal (CE = ATM − itm, PE = ATM + itm). Source uses 150.

**Exit.** Stop when a 1-minute close is at or below max(entry × (1 − sl%), entry − cap/65). Trail: once a close is above
entry × (1 + arm%), exit when a close is ≤ (1 − trail%) × highest close. Time exit 15:15. One trade a day.

**Sizing for ₹1 lakh.** 1 lot (65). Premium outlay about ₹8k (ATM) to ₹17k (ITM150). The source's 30 % stop on ITM150 risks
about ₹5k, more than the ₹3k day stop, so `cap2500` limits the planned loss to ₹2,500 a trade (gap-through can add to it).

**Margin.** Premium only (no SPAN for long options): ₹8-17k.

**Parameters swept (80 configs, pre-declared).** itm {150, 100, 50, 0} × sl {30, 20} × cap {0, 2500} × skip {0, 1} × noexp {0, 1};
plus itm {150, 50}, cap 2500 × trail {15, 30} × arm {5, 15}.

**Run (Strategy env, after the sim store is built: research/sim/store.py and features.py).**
```
python3 research/hunt/trader_sim.py GNG
python3 research/hunt/risk_overlay.py results/hunt/trader_sim.json --kill 4000
```

**Out-of-sample protocol.**
1. Report the source's own rules (`GNG itm150 sl30 cap0 skip0 noexp0`) on 2021-11..2026-11 first: those rules were fit by
   their author on 2015-20, so the whole period is out of sample for them.
2. For the ₹1 lakh adaptation, pick one config only on in-sample (< 2024-07-01): best %/month with worst day ≥ −3 %.
   Report its OOS (≥ 2024-07-01) once, plus the full table.
3. Cost stress for the pick and the source config: `python3 research/hunt/trader_sim.py GNG --slip2 --only "<name>" ...`
   (doubles slippage). If the edge disappears at 2× slippage, say so; if bid/ask recordings (upstox-bidask-1s-*) are
   restored, report the median ATM/ITM spread so we know which cost level is real.
4. Neighbour check: the pick's neighbours (adjacent itm, sl, trail) must also be positive OOS, or it's a lucky cell.
