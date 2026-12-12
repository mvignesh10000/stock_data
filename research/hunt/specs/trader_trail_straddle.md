# trader_trail_straddle: 11:00 straddle with step-trailed leg stops, as a hedged fly

**Strategy.** Replicate the best intraday option-selling listing in Quantsapp's public backtest library under this repo's
costs and stop slippage, and in a form that fits ₹1 lakh. Sell the ATM straddle at 11:00; each leg has its own stop that
trails down as its premium decays; close what's left at 14:30.

**Sources.**
- Quantsapp backtesting library, "straddle-per-leg-trailing-sl" (quantsapp.com/backtesting/strategies/straddle-per-leg-trailing-sl,
  read 12 Dec 2026). NIFTY, 1 Oct 2025 to 30 Sep 2026, 246 trades, 1 lot naked: +₹1,33,792 before costs, ₹84,258 after
  ₹20/order and bid-ask slippage, max DD −₹7,004, win rate 61 %, PF 2.34, worst trade −₹5,370. The page itself warns that
  stops are filled exactly at their level, which flatters trailing stops on fast moves; statutory charges are excluded;
  one year only. Treat as unverified.
- Close relatives already rejected here: round 10 (09:20/10:00 straddles with wings, leg SL 30/50 %, trail: PF 0.57-0.89 in
  every block). New elements: 11:00 entry, 14:30 exit, the 5-for-5 step trail. Quantsapp's staggered 09:40-10:30
  straddles (+₹3.06L before costs, ₹1.02L after, DD ₹1.32L after costs) were not taken: four naked straddles need far
  more than ₹1 lakh.

**Underlying.** NIFTY weekly (nearest expiry). Default non-expiry days only, since two shorts on expiry day need about
₹1.3 lakh after the 2 % ELM; an `all` variant keeps the source's every-day version for comparison.

**Entry.** At `entry`: buy CE at ATM + w and PE at ATM − w, sell ATM CE and ATM PE (1 lot each).

**Stops.** Each short starts with a stop at entry × (1 + sl%). For every `step` points its premium falls below entry, the
stop moves down `step` points (whole steps only; it never moves up). A stopped short closes its own wing.

**Exit.** 14:30 for everything still open. No target, no re-entry.

**Sizing for ₹1 lakh.** 1 lot. Simulator margin on synthetic data: ₹76k (w 200) to ₹84k (w 300) on non-expiry days;
`all` days reach ₹1.3L+ and don't fit (kept only as the replication check).

**Parameters swept (33 configs).** entry {11:00, 10:00} × sl {30, 40} % × step {5, 10} pts × w {200, 300} × days {nonexp, all},
plus `TS 11:00 sl30 st5 w600 all` as the closest to the source's naked straddle.

**Run.** `python3 research/hunt/trader_sim.py TS` (appends to results/hunt/trader_sim.json), then
`python3 research/hunt/risk_overlay.py results/hunt/trader_sim.json --kill 4000 --out results/hunt/trader_sim_overlay.json`.

**Out-of-sample protocol.** First report the source row (`TS 11:00 sl30 st5 w600 all`) on 2025-10-01..2026-09-30 next to
Quantsapp's numbers, then on the whole 2021-26 store: that tells whether the listing survives realistic stop fills. Pick
any nonexp config on dates < 2024-07-01 only, report it once from 2024-07-01, rerun the pick with `--slip2 --only NAME`,
and show its neighbours (one parameter changed at a time).
