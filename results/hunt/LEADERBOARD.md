# Strategy hunt leaderboard (Rs 1,00,000 account)

Engine: Rust opt_engine (real costs, slippage, SPAN + exposure + 2 % expiry ELM model) for the intraday specs; the Python simulator (approximate SPAN margin) for trader_* and quant_nontrading_fly. Walk-forward: config chosen on 2021-11..2024-12 only, reported on 2025-01..2026-11.
Criteria: peak margin <= Rs 1 lakh, no day < -3 %, no week < -5 %, OOS profitable, target 3-5 %/month.
Tier 1 = pre-declared IS pick passes everything and earns >= 1.5 %/mo OOS on >= 40 OOS trades; Tier 2 = some cells pass all criteria but the IS pick does not or the edge is small; Tier 3 = nothing passes.
**No spec reached the 3-5 %/month target and none is Tier 1.**

| # | Spec | Tier | IS-picked config | IS %/mo | OOS %/mo | OOS worst day | OOS worst wk | peak margin | cells passing all / total | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | quant_expiry_trend_spread | 2 | QT nifty long t1230 r0.5 | 0.71 | 1.66 | -1.94 | -1.94 | 0 | 7/96 | Small positive edge on NIFTY (best fitting cell cs2 11:30 r0.2: +1.0 %/mo OOS, 57 trades, 13/23 months); the `long` ATM buy shows +1.7 %/mo OOS but on 17 trades and is not robust (worst day -3.9 % in the best-OOS cell). SENSEX has no in-sample data (cache from 2025-09), so the second-instrument check is not possible. Below the 1.5 %/mo bar of its own spec. |
| 2 | quant_expiry_put_skew | 2 | QS nifty CE t0920 s15 w2 sl1500 | 0.31 | 0.39 | -2.51 | -2.51 | 93853 | 4/96 | Reject the skew story: PE beats its CE twin in only 12 % of cells in both halves; the only configs that pass are the CE control (+0.1 to +0.5 %/mo), so the edge is not skew. |
| 3 | rules_lag_credit | 2 | lag 10 spot z0.0 ml3250 | 0.11 | 0.06 | -0.24 | -0.24 | 69340 | 4/18 | Passes the limits (4 cells) but only 11 OOS trades and +0.06 %/mo; fewer than 25 IS trades, so not evidence. |
| 4 | risk_halffly | 2 | HF call w150 lsl50 sl2500 x1445 | 2.39 | 0.05 | -3.86 | -4.03 | 76789 | 3/96 | Closest to usable: IS-picked config collapses OOS (+0.05 %/mo, day -3.86 %), but 3 of 96 cells (call spread, w150, leg SL 30, overall SL 1500) fit and earn +1.6-1.8 %/mo OOS with IS +1.2-1.5 % - a hindsight cell, not a pre-declared pick; call side only, 98 OOS trades. |
| 5 | rules_avg_credit | 2 | avg t15:05 z0.0 e3.0 ml3250 | 0.32 | 0.01 | -1.47 | -1.47 | 68881 | 21/72 | Safe but worthless: 21 cells pass every limit with margin ~Rs 69k, but OOS P&L is +0.0-0.1 %/mo on 13-15 trades; the settle study shows no seller edge above the 1.5-point bar. |
| 6 | risk_overlay | 3 | HF call w150 lsl50 sl2500 x1445 kill3000 | 2.39 | 0.05 | -3.86 | -4.03 | 76789 | 0/3 | Weekly kill switch (3000/4000/5000) does not rescue the IS-best half-fly: the day -3.9 % breach is intra-week and the week is already -4.0 %; the switch only acts after a loss is booked, so it cannot fix a bad single day. |
| 7 | trader_zero_hero | 3 | ZH trend p20 13:00 t3.0 | -0.25 | -0.11 | -0.99 | -0.99 | 4085 | 0/24 | Tiny and unprofitable: IS-pick -0.1 %/mo OOS; margin is only premium (~Rs 4k) so it fits, but there is no edge. |
| 8 | rules_mom_credit | 3 | mom t15:00 thr0.3 against | -0.03 | -0.12 | -3.04 | -3.04 | 69619 | 0/18 | No: pre-check shows no continuation into the settlement window (corr 0.04 on expiry days, t 0.6); pick -0.1 %/mo OOS and day -3.0 %. |
| 9 | rules_pin_credit | 3 | pin t14:45 d25 z0.5 | -0.12 | -0.32 | -3.06 | -3.06 | 70047 | 0/12 | No: max-OI strike pins the settlement no better than ATM (within 25 pts 34 % vs 45 %); picks lose OOS. |
| 10 | quant_nontrading_fly | 3 | NF nontrading off100 w150 vrpNone x1015 | -0.15 | -0.98 | -2.71 | -2.73 | 79091 | 0/76 | No: weekend/holiday overnight fly loses OOS (IS-pick -1.0 %/mo); no config is positive OOS while trading; neither the nontrading effect nor the VRP filter helps. |
| 11 | trader_hedged_condor | 3 | HC d0.15 w0.07 sl250 tg500 t234 vix13 | -1.21 | -1.44 | -0.88 | -1.77 | 96217 | 0/72 | Fails: negative IS and OOS (-1.1 to -1.4 %/mo) at every setting; the Rs 250/300 bracket is eaten by costs. |
| 12 | risk_fly_capital | 3 | none eligible | - | - | - | - | - | 0/6 | Reference only: the full fly needs Rs 1.4-2.1 lakh margin and breaches -3 % day at every width; it cannot run on Rs 1 lakh. |
| 13 | risk_halffly_pick | 3 | none eligible | - | - | - | - | - | 0/24 | No IS-eligible config; side selection from gap/previous-day return does not beat fixed-side halves (best OOS hindsight +1.1 %/mo with day -3.2 %). |
| 14 | trader_gng | 3 | none eligible | - | - | - | - | - | 0/72 | Fails: no config meets the limits (week -11.8 %, day -3.8 %); best +0.4 %/mo OOS only with a trail, and the author's own rules lose after costs. |
| 15 | trader_trail_straddle | 3 | none eligible | - | - | - | - | - | 0/33 | Fails badly: -5 %/mo, the Quantsapp listing (+Rs 84k/yr) is not reproduced with realistic stop fills; week -6.8 % in the best cell. |
| 16 | trader_ufly | 3 | none eligible | - | - | - | - | - | 0/16 | Fails badly: -6 to -7 %/mo, margin Rs 1.5 lakh at w200. |

## Notes and caveats
- Split is 2025-01-01 as requested; the specs' own protocols use 2024-07-01, so numbers differ slightly from what they predict.
- IS pick = best IS %/month among cells with margin <= Rs 1 lakh, IS worst day >= -3 %, week >= -5 %, >= 30 IS trades. 'cells passing all' needs both IS and OOS positive and no limit breach over the whole period; picking among them afterwards is hindsight.
- SENSEX engine cache only covers 2025-09..2026-11 (the Upstox lake has SENSEX options only from 2025-09), so SENSEX is out-of-sample only. No BANKNIFTY cache exists; BANKNIFTY configs were not run.
- rules_* specs end 2026-07-31 (settlement-average method); proxy-vs-official-close check not done (no official closes file).
- Peak margin is the engine/simulator model, not live Upstox margin. 'margin 0' for `long` rows means premium-only (no SPAN).
- 2x slippage reruns required by trader_* specs were not done: no trader config survives even at 1x.
- trader_sim.py TS crashed on a short leg without a recorded stop (KeyError); fixed with an `id(l) in self.sl0` guard, then all 33 TS configs ran.
- Raw per-config daily series are in results/hunt/raw (git-ignored; regenerate with the commands in the specs); per-spec JSONs hold the pick, top 5 by IS, and the hindsight-best cell.
- Regenerate: `python3 research/hunt/leaderboard.py`.
