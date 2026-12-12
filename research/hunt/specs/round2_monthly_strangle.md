# round2_monthly_strangle: 15-delta hedged strangle with two adjustments

**Source.** Lemonn with Darshan Rathod, "₹1 Lakh Option Selling Strategy That Works", YouTube eljZrAZB0-A (about Sep 2026,
Hindi; rules read from the auto transcript, 12 Dec 2026). The source shows yearly profit on its own backtest: about
+51k, +63k, +27k (three earlier years, likely 2021-23), +88k in 2024, about +82k in 2025, on capital "under Rs 1 lakh,
max about 1.5 lakh". It says the system fails on big gap-ups and gap-downs. Costs and drawdown not shown.

**Why it might fit.** One or two entries a month, 4 legs, no intraday churn (round 1's friction problem), and premium is
earned overnight, which is where the repo found the edge (Strategy W, rounds 9-11).

## Rules (source)
- Nifty only, current monthly expiry only. Enter on the monthly expiry day or the day after.
- Sell the 15-delta call and the 15-delta put (nearest to 15, 100-point strikes only). Buy far OTM options priced
  about Rs 1-2 on both sides, for margin benefit.
- Exit: trade only the first three weekly cycles; close everything at the third weekly expiry (Tuesday 15:15). No
  position in the last week of the month.
- Adjustment 1: if a short's premium doubles, close the profitable short and sell a new one on that side at the
  losing short's current delta (about 45 in the example).
- Adjustment 2: if any short's delta goes above 45 (a gap), close both shorts and sell a call and a put each priced at
  half the losing short's current premium.

## As coded (`research/hunt/round2_sim.py`, class MSTR)
- The store has no 3-week contract, so the proxy is one-week cycles: on the first session after a weekly expiry, at
  `entry`, sell next week's (rank 1) 15-delta strikes with Rs-2 wings, and close at 15:15 on this week's expiry day,
  so the held contract never enters its own expiry week. Delta from each option's own price (Black-Scholes, r = 0).
- Adjustments checked every 15 minutes up to 15:15, at most `max_adj` per cycle; adj1's "doubled" reference resets to
  the price at the adjustment.

## Grid (16 configs)
delta {0.15, 0.10} x adjustment trigger {0.45, 0.35} x max_adj {3, 0 = no adjustments} x entry {09:30, 15:00}.

## Data window and test
- Rs-2 wings on next week need full chains: 2024-01..2024-12 in-sample, 2025-01..2026-11 out-of-sample.
- Score with risk_overlay.py on Rs 1 lakh (day -3 %, week -5 %), and report the engine's margin; also check margin
  for 3 sample days with Upstox's margin API (read-only call, no orders).
- Pass bar: >= +2 %/month OOS, worst day > -3 %, worst week > -5 %, peak margin <= 1 lakh.

## Risk notes
- On the synthetic smoke test the engine's margin estimate was Rs 1.5-2.2 lakh: Rs-2 wings sit far out and barely cut
  SPAN. If real margin is above 1 lakh the spec fails on capital, as the source half-admits ("max about 1.5 lakh").
- A gap through a 15-delta short is the known failure (the source says so). Expect the week cap to bind.
- A weekly proxy of a monthly trade earns faster theta but carries more gamma; a pass here does not prove the monthly
  version, and a fail does not fully kill it.
