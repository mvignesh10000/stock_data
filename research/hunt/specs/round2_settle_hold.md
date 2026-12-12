# round2_settle_hold: hold the expiry-day credit spread to the 15:00-15:30 settlement average

**Rule and source.** SEBI circular HO/47/11/11(3)2025-MRD-POD2/I/23843/2026 (15-Oct-2026), para 4.9.1, effective
7-Dec-2026: expiring index derivatives settle on the index value computed from the constituents' VWAP over the last 30 minutes
of continuous trading (15:00-15:30). Before the closing auction went live on 3-Aug-2026 the index closing price that settled
weekly options was also a last-30-minute average, so NIFTY expiries up to 2026-07-31 test the same mechanism; Aug-Nov 2026
(auction-price settlement) is excluded.

**Base strategy.** Round 1's best near-miss, `risk_halffly`: sell 1 lot ATM, buy 1 lot of the same type 100-200 points
further out, on the NIFTY expiry day, exit by time. Three of its 96 cells passed every limit in both halves
(+1.6-2.5 %/mo OOS), but the IS-picked cell collapsed OOS, so the edge is thin and noisy.

**Why holding can help.** On expiry day the near-miss exits at 14:45 or 15:15 by buying back the short and selling the wing.
1. It pays slippage, brokerage and GST on two more orders every day (about ₹80-150 a trade in the engine's cost model),
   even when both legs would expire worthless.
2. From 15:00 the settlement price is an average, so half of it is already fixed by 15:15. That leaves the short much less
   last-minute risk than its price shows. Round 1's settle study found quotes in this window roughly fair (seller edge 0-2
   points), so holding should save the exit costs without taking on extra risk.
3. STT: an ITM long wing is charged 0.15 % of intrinsic on exercise and 0.15 % of premium if sold, so the cost is the same
   either way (rates from 1-Apr-2026, secondary source). The engine charges exercise STT in `settle_expiry`.

**Rules (NIFTY, weekly expiry day only, `dte [0]`, one trade a day).**
- 09:20: sell 1 lot ATM PE (put side) or ATM CE (call side); buy 1 lot of the same type 100 / 150 / 200 points further out.
- Short leg stop 30 % or 50 % above entry premium (partial square-off: the wing stays, as in round 1).
- Overall MTM stop ₹1,500 or ₹2,500, checked every minute until 15:29; no new entry after 14:30.
- Exit: `settle` = no time exit on expiry day (`"hold_to_settlement": true`); whatever is still open settles at the
  settlement proxy (mean typical price of the 15:00-15:29 index bars, `settle::settlement_proxy`). Control `1515` = exit at 15:15.

**Sizing for ₹1 lakh.** 1 lot (65). Margin ₹73-80k on expiry day (exposure 1.92 % + expiry ELM 2 % on one short lot, plus
SPAN of the spread). Max structural loss (width − credit) × 65; the overall stop must keep a day above −₹3,000.

**Sweep (48 configs, `configs/hunt/round2_settle_hold.jsonl`).** side {put, call} × width {100, 150, 200} ×
leg SL {30, 50} × overall SL {1500, 2500} × exit {settle, 1515}. Every config carries `exec.eod_minute 375` so the engine
doesn't force a 15:15 square-off before the settlement.

**Engine support (added on this branch).** `AtConfig.hold_to_settlement` in `opt_engine/crates/strategy_api/src/algotest.rs`:
on trading-DTE-0 days the time exit is skipped and open legs settle via `VirtualOms::settle_expiry` at the proxy; other days
are unchanged. Unit test `hold_to_settlement_settles_on_expiry_only`.

**Run (Strategy environment).**
```
(cd opt_engine && cargo build --release)
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round2_settle_hold.jsonl --date-to 20260731 --out results/hunt/round2_settle_hold.json --with-daily
python3 research/r15/score.py results/hunt/round2_settle_hold.json
```

**Out-of-sample protocol.** Same as the leaderboard: choose on 2021-11 → 2024-12 only (best IS %/month with margin ≤ ₹1L,
IS worst day ≥ −3 %, worst week ≥ −5 %, ≥ 30 trades) and report that pick once for 2025-01 → 2026-07. Also report, for each
of the 24 pairs, `settle` minus `1515` in %/month IS and OOS and the change in worst day. Pass if `settle` beats `1515` in at
least 16 of 24 pairs in both halves; if it only helps some pairs, it isn't an edge.

**Known gap.** The proxy uses the NIFTY spot bars, not the constituents' VWAP. Round 1 couldn't check it against official
closes (no file). Before trusting the result, run the `rules_settle_study` proxy check with `data/official/nifty_close.csv`
(Upstox historical day candles, NSE_INDEX|Nifty 50, read-only). A median gap above 3 points matters at this size.
