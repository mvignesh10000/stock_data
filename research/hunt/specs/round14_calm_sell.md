# round14_calm_sell (session-designed, round 14): sell defined-risk premium only on days the three vol signals call calm

Why: rounds 8, 12, 13 found three signals that lift next-session realised/implied (q = ln(realised 09:20-15:15 / VIX-implied)) and
each failed as a long-straddle trigger (bleed -4..-8 %/mo). This tests the other side: sell a defined-risk fly/condor only when
all three say calm, and stand aside on flagged days. Why it may differ: the seller needs q low, not high; selling collects the
bleed that killed the buyer. Why it may not: the unconditional every-day fly has PF 0.44 (costs about 8x gross edge).

Signals (all known by 09:20; cuts from IS days, IS = ..2024-12, OOS = 2025-01 on; fixed here, no scan):
- u = US VIX spill score (round8_quant `spill_table` u), flagged if u >= IS 80th pct, calm if u <= IS 40th pct.
- hw = largest absolute residual gap (stock gap at 09:20 minus index gap) of the heavyweights (round12 `stock_gaps`), flagged if
  >= 2.5 % (ev25), calm if <= IS median of that max. Stock data end 2026-06-19, so later days have no hw signal and are dropped.
- wiki = log views(prev day) - mean log views same weekday over 8 weeks (NIFTY_50 and BSE_SENSEX pages, averaged), flagged if
  >= IS top-tercile cut, calm if <= IS bottom-tercile cut.
Day sets: STRICT = all three calm; LOOSE = none flagged (u < q80, no ev25, wiki < top tercile); FLAGGED = any flagged (diagnostic only).
Cells (engine batch-sweep, entry 09:20, exit 15:15, 1 lot 65): fly n4 sl1500/2000, fly n6 sl1500/2000, condor short otm2/long otm6 sl1500/2000,
condor short otm3/long otm7 sl1500 = 7 cells x {STRICT, LOOSE} x {all, tdte0, tdte1-4} = 42 series, SPA_c over them (IS).
Gate (Part B): peak margin <= Rs 1 lakh, worst day >= -3 %, worst week >= -5 %, IS and OOS both profitable, OOS >= 1.0 %/mo, OOS t >= 2,
SPA_c p <= 0.10, and the FLAGGED set must do clearly worse than STRICT (otherwise the signals add nothing). Costs as in the engine.

# round14_cas_recheck: NIFTY expiry condor after 15:15 in frozen-index sessions, re-run with newer expiries
Same arm as round12_cas_condor_confirm (`condor1_settle`, group exp, regimes post, post_x1w, post_fz, post_lv; official closes via curl to
data/official_nifty.csv). New: lake extended past 2026-11-06 with `etl/upstox_backfill.py index|options NIFTY --from 2026-11-01`, cache rebuilt.
Pre-registered bar unchanged (post_x1w t >= 2.0, SENSEX post mean > 0, worst trade >= -Rs 3,000 per lot). Nothing else varied.
