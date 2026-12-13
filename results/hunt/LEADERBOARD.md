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
| 6 | round2_settle_hold | 2 | SH call w150 lsl50 sl1500 xsettle | 2.11 | -0.57 | -2.99 | -2.99 | 76789 | 2/48 |  |
| 7 | risk_overlay | 3 | HF call w150 lsl50 sl2500 x1445 kill3000 | 2.39 | 0.05 | -3.86 | -4.03 | 76789 | 0/3 | Weekly kill switch (3000/4000/5000) does not rescue the IS-best half-fly: the day -3.9 % breach is intra-week and the week is already -4.0 %; the switch only acts after a loss is booked, so it cannot fix a bad single day. |
| 8 | trader_zero_hero | 3 | ZH trend p20 13:00 t3.0 | -0.25 | -0.11 | -0.99 | -0.99 | 4085 | 0/24 | Tiny and unprofitable: IS-pick -0.1 %/mo OOS; margin is only premium (~Rs 4k) so it fits, but there is no edge. |
| 9 | rules_mom_credit | 3 | mom t15:00 thr0.3 against | -0.03 | -0.12 | -3.04 | -3.04 | 69619 | 0/18 | No: pre-check shows no continuation into the settlement window (corr 0.04 on expiry days, t 0.6); pick -0.1 %/mo OOS and day -3.0 %. |
| 10 | rules_pin_credit | 3 | pin t14:45 d25 z0.5 | -0.12 | -0.32 | -3.06 | -3.06 | 70047 | 0/12 | No: max-OI strike pins the settlement no better than ATM (within 25 pts 34 % vs 45 %); picks lose OOS. |
| 11 | quant_nontrading_fly | 3 | NF nontrading off100 w150 vrpNone x1015 | -0.15 | -0.98 | -2.71 | -2.73 | 79091 | 0/76 | No: weekend/holiday overnight fly loses OOS (IS-pick -1.0 %/mo); no config is positive OOS while trading; neither the nontrading effect nor the VRP filter helps. |
| 12 | trader_hedged_condor | 3 | HC d0.15 w0.07 sl250 tg500 t234 vix13 | -1.21 | -1.44 | -0.88 | -1.77 | 96217 | 0/72 | Fails: negative IS and OOS (-1.1 to -1.4 %/mo) at every setting; the Rs 250/300 bracket is eaten by costs. |
| 13 | round2_1dte_fly | 3 | D1 fly300 t1030 lsl50 sl1500 | 0.62 | -2.12 | -3.58 | -3.58 | 85866 | 0/24 |  |
| 14 | risk_fly_capital | 3 | none eligible | - | - | - | - | - | 0/6 | Reference only: the full fly needs Rs 1.4-2.1 lakh margin and breaches -3 % day at every width; it cannot run on Rs 1 lakh. |
| 15 | risk_halffly_pick | 3 | none eligible | - | - | - | - | - | 0/24 | No IS-eligible config; side selection from gap/previous-day return does not beat fixed-side halves (best OOS hindsight +1.1 %/mo with day -3.2 %). |
| 16 | round2_monthly_strangle | 3 | none eligible | - | - | - | - | - | 0/16 |  |
| 17 | round2_sar_spread | 3 | none eligible | - | - | - | - | - | 0/17 |  |
| 18 | trader_gng | 3 | none eligible | - | - | - | - | - | 0/72 | Fails: no config meets the limits (week -11.8 %, day -3.8 %); best +0.4 %/mo OOS only with a trail, and the author's own rules lose after costs. |
| 19 | trader_trail_straddle | 3 | none eligible | - | - | - | - | - | 0/33 | Fails badly: -5 %/mo, the Quantsapp listing (+Rs 84k/yr) is not reproduced with realistic stop fills; week -6.8 % in the best cell. |
| 20 | trader_ufly | 3 | none eligible | - | - | - | - | - | 0/16 | Fails badly: -6 to -7 %/mo, margin Rs 1.5 lakh at w200. |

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

# Round 2 (run 2026-12-12 on the same data; 2025-01-01 split)

Pass rules are each spec's own pre-declared bar (round2_halffly_robust: walk-forward >= +1.0 %/mo, fits all limits, bootstrap P <= 0.10, neighbour share >= 0.60, Sensex twins > 0, reference cell > 0 at 2x slippage).
**Nothing passes. Closest: round2_two_expiry (one put config +2.35 %/mo joined, fits all limits, but fails its own Sensex rule and is a 15-month sample) and round2_trend_buy_norm (NIFTY expiry-day option buy +2.1 %/mo OOS, t 1.67, SENSEX negative).**

| Spec | Result | What the numbers say | Verdict |
|---|---|---|---|
| round2_halffly_robust | FAIL | Walk-forward (18m train / 3m test, stitched 2023-05..2026-11, 184 trades): +1.08 %/mo but worst day -3.49 % (5 days below -3 %), margin Rs 1.04L, P(mean<=0) 0.146, neighbour share 0.96, Sensex twins mean -0.80 %/mo (2/13 positive); reference cell with 2x slippage +0.56 %/mo all-period but +0.03 % OOS. Quant's t-stat selector on the same grid: +1.24 %/mo (+1.40 OOS) but day -3.3 %, margin Rs 1.04L. | Fails 3 of 6 pass bars (day/margin limits, bootstrap, Sensex twins; the bar needs all). Round-1 cells were mostly selection luck; per the spec, stop lifting this family. |
| round2_side_rule | FAIL | Cells positive in both halves: switch6 472/1440 (33 %, median OOS -0.17 %/mo), switch12 855/1440 (59 %, median OOS +0.70 %), drift 0/1440 (median OOS -1.57 %). Sensex: 0 cells. | switch12 clears the 50 % share bar but its median OOS (+0.70) only equals the fixed call side's (+0.70; put side -0.77), so it does not beat it; drift and switch6 fail. Use no side switch; the call-vs-put choice remains a hindsight choice (and the put config is what works in 2025-09+). |
| round2_halffly_lift | FAIL | 16 lift groups (later entries, OTM1, width by straddle, gates flat/down, 60 % target): best stitched walk-forward +0.78 %/mo (flat gate), none beats the plain spread (+1.08) by 0.3; non-expiry call spread -0.5 to -1.3 %/mo. Two-sleeve book not built because the Sensex twins lose. | No lift is kept. |
| round2_two_expiry | FAIL (spec rule) | 2025-09..2026-11 (15 months, 59 Sensex trades): only 1 of 4 fixed configs is profitable on SENSEX alone (put w100 lsl30 sl1500 x15:15: +1.3 %/mo). That put config joined (NIFTY+SENSEX, 122 trades) gives +2.35 %/mo, worst day -2.51 %, worst week -3.84 %, margin Rs 73k, 8/15 profitable months. The three call configs lose -1.6 to -3.1 %/mo (one breaks the weekly cap at -7.3 %). | Spec needs >= 2 of 4 Sensex-profitable: fails. The single put config fits every limit and is the best number of round two, but it is one of four fixed configs in a 15-month, mostly-one-side-lucky sample; call-side now loses. Paper-trade evidence only. |
| round2_settle_hold | PARTIAL: rule passes, pick fails | Holding to the 15:00-15:30 settlement proxy beats the 15:15 exit in 24/24 pairs both halves (spec bar 16/24), but the IS-picked cell (call w150 lsl50 sl1500) is -0.57 %/mo OOS (83 trades, to 2026-07-31); 6 cells are fitting and profitable OOS, 2 pass all criteria; best hindsight cell +2.0 %/mo needs Rs 1.38L margin. | Saves exit costs, but it is a cost saving on a thin edge, not an edge. Proxy not checked against official closes (no file here), and the Rs-1L fit only holds for narrow wings. |
| round2_trend_buy_norm | FAIL | IS pick by t-stat: NIFTY dte0 t12:30 z0.7 ITM1 sl35: +2.08 %/mo OOS on 42 trades, worst day -2.41 %, 5/5 neighbours positive OOS, but OOS t-stat 1.67 (< 2) and the same params on SENSEX -0.82 %/mo (23 trades). dte1 pick -0.20 %/mo (2/5 neighbours). Joined d0+d1 +1.88 %/mo, worst week -4.79 %, t 1.42. 49/144 cells (NIFTY+SENSEX) fit and are profitable OOS. | Near miss: positive and plateau-stable on NIFTY expiry day, but misses the t > 2 bar and SENSEX does not confirm. Premium-only margin (no SPAN), so capital is not the issue. |
| round2_priced_vs_realised | FAIL | Declared cell (N=8, thr 1.0): IS -0.22 %/mo, OOS +0.80 %/mo, t 1.0, worst day -3.21 %. It beats 'sell all' (+0.44) but not 'buy all' (+1.38); the swapped gate is +0.38 OOS and +1.37 IS, so the gate does not separate regimes. | Gate adds no reliable value; OOS below 1.5 %/mo and t < 2. |
| round2_walk_forward | FAIL | Monthly t-stat selector over the declared pool, 2025-01 on: W18 -0.65 %/mo (98 trades, day -3.04 %, week -4.10 %, 9/23 months); W24 -0.66 %/mo; round-1-only pool -1.44 %/mo. Pick changes: nifty_d0 17 times in 43 months (W18). | No stable edge in the pool: picks flip every 2-3 months and the honest track record is negative. |
| round2_1dte_fly | FAIL (killed) | 0 of 24 cells profitable OOS (spec kills below 6). IS pick fly300 t10:30 lsl50 sl1500: -2.12 %/mo OOS, day -3.58 %; margin Rs 86k so it does fit capital. | Fits Rs 1 lakh the day before expiry but costs eat it; kill. Gross-before-cost not available from the engine series. |
| round2_sar_spread | FAIL | Signal itself (1 lot spot points, no costs, 3-min HA Supertrend): PF 1.20 (buffer 0.1 %) / 1.36 (0.2 %), 1,316-1,966 flips. Options version (17 proxy configs, IS 2021-24): best hindsight +5.5 %/mo OOS but worst day -12.3 %, worst week -22.4 %; none is IS-eligible. | Signal has some edge (PF 1.36 passes 1.3 at buffer 0.2 only), but a stop-and-reverse spread held through gaps breaks the -3 % day / -5 % week limits by 4x. Does not fit Rs 1 lakh. |
| round2_monthly_strangle | FAIL | 16 proxy configs (weekly proxy of the 15-delta strangle with wings): margin up to Rs 2.5L, worst day -12 % to -27 %, IS -2 %/mo for the best OOS cell (+3.8 %/mo OOS, day -12.4 %, week -11.4 %). | Margin and tail risk do not fit Rs 1 lakh. |
| round2_why_failed (diagnostic) | info | Gap-and-Go: the repo's audit is matched on 155 of its 182 trades (same side, strike, exit), gross on matched trades +Rs 78.9k vs audit net +Rs 77.8k; its +Rs 87.9k needs 0.1 %/side slippage, while the engine's 0.5 % costs about Rs 21k more, and one lot still breaks the day and week limits (worst trade -Rs 6.7k, week -Rs 9.6k). Trailing straddle: with no costs and exact stops it is +Rs 101k (2021-23) and +Rs 155k (2024-26) naked; engine costs and 1 % stop slip turn the all-days wing version to -Rs 136k / -Rs 182k. | The sources' profits come from cost and fill assumptions, not from the signals; neither is fixable inside Rs 1 lakh. |

Round-2 caveats:
- SENSEX cache starts 2025-09, so Sensex is out of sample only and has ~59 expiry trades; BANKNIFTY not run (no data).
- insta_time_dilation spec was not part of this request and was not run.
- settle_hold and the rules_* settlement proxy are unverified against official closes; hold-to-settlement uses the spot-bar average, not constituents' VWAP.
- Lift configs were run although the robust test failed, only to document that none helps; per the spec nothing should be lifted.
- SAR/MSTR run on weekly proxy contracts (store holds the nearest two weeklies), so they are not the sources' monthly trades.
- Raw round-2 series are in results/hunt/raw (git-ignored). Reproduce: round2_grid.py, round2_risk_grid.py, round2_regime.py, the batch-sweeps listed in the specs, round2_sim.py, round2_why.py, round2_risk_robust.py, round2_wf.py, risk_overlay.py (two-expiry), then `python3 research/hunt/round2_score.py`.

## Instagram time dilation (xaxis_9), Tier 3

| Spec | IS-picked cell | IS %/mo | OOS %/mo | OOS trades | OOS worst day / week | Verdict |
|---|---|---|---|---|---|---|
| insta_time_dilation | TDT 5m c13 H13 all | 0.0 | -1.57 | 54 | -2.61 / -3.5 | FAIL: IS pick loses OOS; tdt beats its ctrl twin in 15/18 cells, c13 18/18, c9 18/18 (OOS %/mo). Best OOS cell TDT 60m c9 H5 all (2.09 %/mo on 30 trades) is hindsight on a tiny sample. See results/hunt/insta_time_dilation/SUMMARY.md. |
