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

# Round 3 (run 2026-12-13; same data, 2025-01-01 split, specs' own pre-declared bars)

**Nothing passes. No spec has an out-of-sample edge that survives its own significance bar. Closest: round3_trend_delta (NIFTY expiry-day deep-ITM trend buy, +2.6 %/mo OOS on 49 trades, t 1.71, SPA p 0.19).**
Across the three rounds the near-misses cluster on one idea (buy the option in the direction of the 12:30 expiry-day move) and none clears t = 2 once the number of cells tried is counted.

| Spec | Result | What the numbers say | Verdict |
|---|---|---|---|
| round3_capped_spread | FAIL | Walk-forward (18m/3m, 184 trades, 2023-05..2026-11, call picked in every fold): +0.55 %/mo, worst day -2.51 %, week -3.42 %, margin Rs 76k (limits finally hold), but bootstrap P(mean<=0) 0.296, 2026 -3.16 %/mo, neighbour share 0.94, Sensex twins 0/9 positive (mean -1.55 %/mo). Worst day was 1.9x the stop on median, 5.5x at the worst cell. Quant's t-stat selector on the same grid +1.12 %/mo OOS (fits). Frozen reference cell call k1 lsl30 sl1000 settle: IS +0.98, OOS -0.42 %/mo with a -3.24 % day. | Needs >= +1.0 %/mo, P <= 0.10 and Sensex twins > 0: fails all three. Capping the loss fixed the limit breaches, not the edge. |
| round3_hedged_book | FAIL | Pre-declared Nifty call books (spread + trend buy, no cross-part guard simulated): OOS +1.5 to +4.05 %/mo, but worst day -4.9 to -5.0 % (limit broken), parts correlation +0.15 to +0.35 on days both trade (bar <= 0), OOS t 0.95-1.59 (bar 2), Sensex call books -2.2 to -3.9 %/mo (negative). Put books +2.4 to +2.9 %/mo with correlation 0.55-0.68 and days -3.5 to -4.2 %. | The buy does not hedge the call spread; the book is the spread's tail plus the buy's lumpiness. Fails 4 of 6 bars. |
| round3_trend_delta | FAIL | IS pick (best t-stat, 99 IS trades): NIFTY z0.5 ITM2 stop 40 pts exit 15:25: IS +1.39, OOS +2.63 %/mo on 49 trades, worst day -2.93 %, week -2.93 %, OOS t 1.71 (bar 2), SPA p 0.187 (bar 0.10). Same params on SENSEX -0.61 %/mo (34 trades; reported, not a veto above -1.5). 52 of 64 NIFTY cells fit and are profitable OOS. Depth prediction (z0.7, 30 pts, 15:25; OOS mean per trade / Rs stop): ATM 0.44, ITM1 0.39, ITM2 0.47, ITM4 0.54. | Positive and broad on NIFTY, but not distinguishable from the best of many cells (t < 2, SPA p 0.19). Mild support for the drift idea (deeper ITM does a little better except ITM1), on 42 trades. |
| round3_snooping_test | FAIL (no evidence beyond selection luck) | Reality check / SPA_c p-values over the whole sample: A (NIFTY dte0 trend buys, 100 cells) best R3D z0.5 ITM2 slpts40 x1525, t 2.04, RC 0.102, SPA 0.187; B control (dte1, 36 cells) RC 0.39, SPA 0.29 (not rejected, as it should); C control (round-1 half-fly, 96 cells) RC 0.15, SPA 0.062 (rejected at 10 %, which the spec says means the test is loose). Power: best cell needs about 139 trades for t = 2 (it has 148 over the sample). | A fails the decision rule (SPA > 0.10): stop this family as a proven edge. C rejecting at 6 % also means a pass here would not have been trusted. |
| round3_settle_nearmiss | FAIL (proxy unverified) | Proxy check NOT run: no UPSTOX_ACCESS_TOKEN in this environment, so the official daily closes could not be fetched and every hold-to-settlement number is unverified. Trend buy pick with settlement exit (OOS 2025-01..2026-07): +1.42 %/mo vs +1.39 at 15:15, 34 trades, t 1.05, worst day -2.41 %; settle beats 15:15 in 4/6 configs but by only 0.0-0.1 %/mo (it saves almost nothing on a long option). SENSEX pick -1.05 %/mo (19 trades). Two-expiry put spread 2025-09..2026-07: NIFTY -0.63, SENSEX +1.13, joined +0.45 %/mo (settle) vs +0.19 (15:15); no pass bar. | Pick misses +1.5 %/mo, 35 trades and t >= 2. The round-2 joined put result (+2.35 %/mo, 15 months) shrinks to +0.45 %/mo when the window ends 2026-07 and exits at settlement. |
| round3_mbig | FAIL | Part A (index, no costs): mean overnight points by |r| bucket 0.3-0.6 +10, 0.6-0.8 +29, 0.8-1.0 +66, 1.0-1.5 -4, 1.5+ +19 (5-day filter: +15/+42/+69/-26/+20): rises to 1.0 % then breaks, and the 0.3-0.6 bucket is +22 in 2021-23 but +1 in 2024-26 (bar: monotone and >= 8 points in both halves). Part B (17 configs): IS pick t1.2 w50 -0.24 %/mo OOS on 21 trades; 1 of 17 cells fits and is profitable OOS; the 3 % wing at thr 0.6 earns +3.0 %/mo OOS but with a -9.2 % night and Rs 1.17L margin. | Stop. As the spec predicts: the overnight edge only clears friction in structures whose worst night is beyond -3 % (or beyond Rs 1 lakh margin). |
| round3_forward_test | PROTOCOL (no backtest) | Candidate selection by its own rules: hedged book fails -> the NIFTY expiry-day trend buy alone (R2B nifty d0 t1230 z0.7 itm1 sl35: OOS +2.08 %/mo, 42 trades, t 1.67); capped spread fails -> the frozen reference call k1 lsl30 sl1000 settle, which is -0.42 %/mo OOS with a -3.24 % worst day, i.e. it would breach the protocol's own -3 % stop rule in backtest. | Nothing to score. The honest paper-test candidate is the trend buy only; the spread reference should not be forward-tested as specified. |

Round-3 caveats:
- Official-close proxy check (settle_nearmiss step 1) could not run: it needs UPSTOX_ACCESS_TOKEN, which is not set in this environment. All hold-to-settlement results stay unverified.
- The hedged-book account guard (skip the buy if the spread is down Rs 1,500 by 12:30) is not in the backtest, per the spec, which is the harsher case for the day limit.
- SENSEX cache starts 2025-09, so every SENSEX check has 19-59 trades.
- Raw round-3 series are in results/hunt/raw (git-ignored). Reproduce: round3_grid.py, round3_risk_grid.py, round3_mbig.py, the batch-sweeps in the specs, round2_risk_robust.py, round2_wf.py, risk_overlay.py (book), round3_snoop.py (A, B, C), then `python3 research/hunt/round3_score.py`.

# Round 4

Walk-forward: fit 2021-11..2024-12, OOS 2025-01 on. Limits: Rs 1 lakh, margin <= Rs 1 lakh, day >= -3%, week >= -5%. Each spec's own index pre-check was run first; option cells only where the check passed (or reported only, marked "ineligible").

**Nothing in round 4 passes. No Tier 1, no Tier 2.**

| Spec | Pre-check result | Verdict |
|---|---|---|
| round4_synthetic_lead (rules) | Step 1 FAIL. Forward move after a futures/spot lead is <= ~1.2 bps in every cell (needs >= 3.5 bps, |t| >= 3). Index "catches up" more than the option does. | FAIL, no Step 2 |
| round4_calendar_flows (rules) | Step 1 FAIL. Turn-of-month day mean +5.8 bps IS (t 1.03), pre-holiday +12.5 bps (t 1.2); gate needs >= 15 bps, t >= 2 IS and >= 10 bps OOS. Range uplift +8% vs +20% needed. | FAIL, no Step 2 |
| round4_dealer_gamma (quant) | FAIL. GEX tercile IS ratio low .767 / mid .791 / high .836 (diff .069 < .10). OOS continuation not weaker in high-gamma (low 5.09 vs high 0.85, wrong way). | FAIL, engine grid (`configs/hunt/round4_gates.jsonl`) not run |
| round4_term_slope (quant) | FAIL. Slope separates ratio (diff .118) and OOS order holds, but continuation is stronger in the lowest-ratio tercile (IS 5.02 vs 0.68 / 1.19). Slope-VIX corr 0.007. | FAIL, Part B not run |
| round4_flow_calendar (quant) | Part A FAIL: TOM diff +14.99 bp but t 0.69 (pre-holiday -9.94 bp, t -0.79). Part B (ineligible, reported): TOM off0 PF 0.85 (OOS 0.54), pre-holiday off0 PF 0.35, both PF 0.67, Rs 32-38k margin. | FAIL |
| round4_rsi2_dip (trader) | Part A FAIL. RSI2 t5 h5: n 70, mean +0.29%, excess t 1.19; t10: n 134, excess t -0.44. 2025-26 negative. | FAIL, Part B not run |
| round4_swing_trend (trader) | Part A FAIL. Donchian 20/10: n 131, excess -0.243%, t -0.75; 55/20: n 57, excess -0.061%, t -0.1 (+1.13 in 2015-20, -1.13 in 2021-26). | FAIL, Part B not run |
| round4_event_crush (risk) | No cell positive in both halves. India events (RBI/Budget/election) fly: 37 trades, all lose, mean -Rs 600, t -14.9. FOMC best IS cell (w150 x10:30, IS +1,656/trade, t 2.7) is -677 OOS. | FAIL |
| round4_turn_of_month (risk) | Step 1 index: h1 t 1.80, h3 t 2.02 (diff vs all days 0.199 %, borderline); the required 2000-2012 half is not available (index history starts 2015). Option cells (reported anyway): put credit spread w50 h1 -238/trade t -2.31; call debit spread h1 t -3.38, h3 t -3.61. | FAIL |

**Month-turn family** (flow_calendar + calendar_flows + turn_of_month judged as one family): index edge t 0.7-2.0 with sign flips across halves; every option structure loses after costs. Family-wise nothing survives, so no luck adjustment is needed to reject it.

**Luck test, event-crush grid** (54 cells, White Reality Check / Hansen SPA, `round3_snoop.py`): best cell "EV fomc w150 x1030 sl0", t 1.69, RC p 0.086, SPA_c p 0.135, 80 trades; about 110 trades (~23 more months) would be needed for t = 2. Not significant.

Round-4 caveats:
- No UPSTOX_ACCESS_TOKEN here, so official-close checks could not run (none of the round-4 specs needed them for the verdicts).
- NSE holiday list is not in the repo: holidays were inferred from gaps in the 1-min cache, so pre-holiday days are approximate.
- NIFTY daily index starts 2015 only; the turn-of-month 2000-2012 half and 2013-onward label in `round4_risk_sim.py` output cannot be satisfied as specified. SENSEX data starts 2025-09; there is no BANKNIFTY data.
- Part B of the gate and daily specs was deliberately not run because their pre-checks failed, as the specs require.
- Reproduce: `round4_gates.py`, `round4_calendar.py`, `round4_daily.py A`, `round4_risk_sim.py --index <nifty daily csv>`, engine `lead-study` and `calendar-study`, `round3_snoop.py` on the EV cells. Outputs are `results/hunt/round4_*.json`.

# Round 5

Walk-forward: fit 2021-11..2024-12, OOS 2025-01 on. Limits: Rs 1 lakh, margin <= Rs 1 lakh, day >= -3%, week >= -5%. Each spec's own pre-check was run first; option cells only if it passed.

**Nothing in round 5 passes. No Tier 1, no Tier 2.**

| Spec | Pre-check result | Verdict |
|---|---|---|
| round5_time_of_day (quant) | 145 cells (NIFTY). Best IS cell "d0 W2 PE buy": IS t 1.48, **SPA_c p 0.937** (needs < 0.10). It then loses OOS (-0.73 %/mo, t -0.84). Buy-straddle in every window loses OOS (-6 to -9 %/mo ungated). | FAIL at step 2; map shows nothing beyond luck |
| round5_straddle_momentum (quant) | Primary cells: lag-1 IS t is **-1.91** (W1 SD) and **-0.72** (W5 SD), needs > 2, so no carry-over. mom OOS -2.09 / -1.81 %/mo; long_short OOS -7.5 / -7.3 %/mo, and its peak margin Rs 75k, week -6.5 %. The only lag-1 t > 2 are exploratory (W2 SD 5.2, W2 PE 2.08) and every W2 gate is negative OOS. | FAIL |
| round5_intraday_drift (risk) | Step 1 FAIL. Non-expiry session drift 09:20-15:15 is -0.003 % (t -0.13; IS +0.0035 %, OOS -0.0135 %): no negative drift. ATM put gross -Rs 58/trade (t -0.36), not > Rs 220; call -Rs 47, so put does not beat call in both halves. | FAIL, Step 2 not run |
| round5_intraday_long_vol (risk) | Step 1 FAIL. Straddle gross -Rs 105/trade (t -0.97; IS -33, OOS -227), needs > Rs 440 in both halves. Strangle -110. | FAIL, Step 2 not run |
| round5_option_flow (rules) | Step 1 FAIL. Intraday OI exists in the cache (oi arm has ~45 signals/day at |f| >= 0.4) but moves the index only 0.3-0.5 bps (t ~4 on 55k overlapping signals, far below 8 bps). `vol` arm, |f| >= 0.4: best IS cell +8.7 bps but t_days 0.82; OOS best +6.8 bps t 1.58. No cell meets |spot_bps| >= 8 with |t_days| >= 3. | FAIL, Step 2 not run |
| round5_positioning_daily (rules) | PCR arms, `next_intraday`: IS largest bucket mean is 8.1 bps (pcr_vol) and 7.7 bps (pcr_oi), gate needs >= 25 bps with t >= 2.5. The OOS bucket pcr_oi z <= -1.5 (+29 bps, t 3.3, 36 days) has IS support of only +9.6 bps over all days (t 1.14) and is not an IS signal. FII arms (Kaggle copy, 2021-11..2023-04 only, no OOS data): best bucket fii_ratio z >= 1.5 is +21.9 bps (t 3.07, 42 days), below the 25 bps gate and with no OOS confirmation possible; fii_chg best +22.7 bps (t 1.55). | FAIL, Step 2 not run |
| round5_fii_positioning, round5_client_crowding (trader) | Data: NSE archive still blocked, so on the user's word the free Kaggle copy `manish4348/fno-participants-wise-oi-10years-nse` was used (Upstox API has no participant OI). **It ends 2023-04-27** (1,801 sessions from 2016), so 2023-05 to 2026 has no data and the 2025-26 half cannot be tested. Part A (all 7 cells, 2016-23 closes): best t_excess is 1.61 (FII_EXT h5) and 1.54 (CLI_EXT h5), against 2.5 needed. FII_EXT h5 is negative in 2016-20 (excess -0.35 %), CLI_EXT h5 is +0.07 % in 2021-23 (t_excess 0.21); the 20-day cells are negative or t < 1.4; FII_FLIP h5 -0.42 % (t -1.3); FII_SER fired once (Mar 2020, -22.7 %). Short arm of CLI_EXT is part of the same run. | FAIL, Part B not run |

Notes:
- Context check from the time-of-day map (spec item 4): buying the ATM straddle loses in every window OOS on NIFTY, so the Bhat et al. claim "intraday buyers are paid" is not visible in this data after costs. Selling cells also fail the IS test (SPA).
- time_of_day and intraday_long_vol are the same idea (spec notes them as one edge): counted as one, and it fails.
- SENSEX has no in-sample days (cache from 2025-09); its cells are context only (the SENSEX W1/W5 straddle momentum is also negative OOS: -1.3 / -1.8 %/mo).
- Fix in `research/hunt/round5_tod.py`: score no longer crashes when an index has no IS days.
- Reproduce: `round5_risk_precheck.py`, `opt_engine flow-study` / `pcr-study` (no `--participant`), `round5_tod.py grid`, batch-sweep, `round5_tod.py score`. Outputs: `results/hunt/round5_*.json`.

- Participant data (round 5 addendum): the Kaggle copy ends 2023-04-27, so all FII/client results are 2016-23 only and the 2025-26 pass condition could not be checked; a later NSE-archive pull would be needed to extend it. Raw data stays in `data/` (git-ignored).

# Round 6

Walk-forward: fit 2021-11..2024-12, OOS 2025-01 on (rules specs: their own splits). Limits: Rs 1 lakh, margin <= Rs 1 lakh, day >= -3 %, week >= -5 %. Each spec's own pre-check was run first, as its spec requires; option cells only if it passed.

**Nothing in round 6 passes. No Tier 1, no Tier 2. All 7 specs fail at their pre-check, so no option cell was run and no SPA test was needed.**

| Spec | Pre-check result | Verdict |
|---|---|---|
| round6_round_levels (risk) | 6 kind x horizon cells, round minus off-round control (973 days). Touch (bounce) excess is **negative**: h15 -0.17 bps (t -0.31), h30 -0.93 (t -1.26), h60 -2.24 (t -2.33); break (continuation) excess +0.79 / +0.92 / +2.04 bps (t 1.07 / 0.91 / 1.56). Gate needs >= 8 bps with t >= 3 IS. Multiples of 500 are report-only: means -2.7..+1.6 bps, t <= 1.6. | FAIL, Step 2 not run |
| round6_smirk_signal (risk) | 10 signal/target pairs (rr, sk from 1.5 % OTM IVs, nearest non-0DTE weekly, 973 sessions). None passes. Closest: z_rr -> r_c2c IS spread +26.4 bps (gate 25) but t 2.26 < 2.5 (OOS +25.2 bps, t 1.5); i_rr -> r_am_pm IS +17.1 bps (gate 8) t 2.19, OOS +17.6 bps t 1.8; d_rr arms are IS +5.8 / -3.9 bps (t <= 0.5) with OOS +34 / +25 bps (t 2.1-2.2): sign flips between halves, not an IS signal. All z_sk/d_sk/i_sk arms have t <= 1.5. | FAIL, Step 2 not run. The rr family is the one to re-check once there is more data (3 of 5 rr arms point the same way) |
| round6_vix_runs (quant) | VIX 1-min starts 2022, so IS is 2022-24 only. Sell arm: next-day VIX change after 3 rises, IS mean **-0.062** pts (t -0.46, n 64); gate <= -0.3, t <= -2. Buy arm: after 3 falls IS +0.009 (t 0.13, n 89); gate >= +0.2, t >= 2. OOS (context): up3 -0.244 (t -1.52), down3 +0.193 (t 2.23). | FAIL both arms, simulations not run |
| round6_nr_expansion (trader) | Part A, 2015-26 index. Range after NR7 is *smaller* than other days (ratio 0.95 vs 1.04, diff t -2.5 in both halves). Move ratio diff t -1.26 / -1.25 (NR7), -0.7 / +0.13 (NR4); the `sd` gate needs t >= 2 both halves. Break follow-through: NR4 +0.093 % in 2015-20 (diff t 2.62) but +0.012 % in 2021-26 (diff t 0.39); NR7 1.92 / 0.90; IDNR4 0.79 / -0.48. Gate needs t >= 2 in both halves. | FAIL, Part B not run |
| round6_turtle_soup (trader) | Part A, 4 cells, excess over random-hold drift: TS20 h3 -0.095 % (t_excess -0.52), TS20 h5 -0.047 % (-0.21), TS10 h3 -0.048 % (-0.30), TS10 h5 -0.052 % (-0.24); all negative in 2015-20, 36-46 trades per half. Gate needs t_excess >= 2.5 and > 0 in both halves. Win rate 32-36 %. | FAIL, Part B not run |
| round6_rule_regimes (rules) | `opt_engine regime-study` (NIFTY, pre / r1 / r2 at 2024-11-20, 2025-09-01; also `--settle`). Gate: post_vs_pre or r2_vs_pre |t| >= 2 for tdte0/tdte1 straddle or trend_cont. Largest: trend_cont/tdte0 post_vs_pre +9.8 bps (t 1.73); r2_vs_pre +10.3 (t 1.61); trend_cont/tdte1 r2_vs_pre +9.1 (t 1.61); straddle cells |t| <= 1.4 (settle view <= 1.0). The only |t| > 2 is r1_vs_pre of e0920/tdte1 (+8.9 bps, t 2.32, 39 days), which is not a gate comparison and disappears in r2 (+0.09, t 0.03). | FAIL, Step 2 not run. The rule changes did not move the edges; pooling 2021-26 hid nothing |
| round6_cross_expiry (rules) | `opt_engine cross-study` (59 SENSEX expiry days, 2025-09..2026-11; IS 32 / OOS 27). Pin arm: IS sensex_expiry pin_pull +3.99 bps (t 0.39, 17 days), gate >= 10 bps and t >= 2. Calm arm: IS expiry-minus-other short straddle -1.61 bps (t -0.84), gate >= +5 bps and t >= 2. OOS: +1.37 bps (t 0.67) and pin -0.2 bps. | FAIL both arms, Step 2 not run |

Notes:
- Seven specs, seven pre-check fails; 6 of them are not close. Smirk (rr) is the only family whose point estimates are same-signed and sizeable in both halves, but at 10 pairs tested it does not clear t 2.5 and is not tradeable: the best option gate would need Step 2 and SPA, which the spec forbids until the pre-check passes.
- The `nifty_rv` "other" cell of `cross-study` returns mean None for all/IS (a NaN in the engine output); it is not a gate cell, so it does not change the verdict. Not fixed (out of scope).
- Data restore this session: Kaggle CLI needed `pip install kaggle` (not preinstalled); Breeze 2024 ETL output moved from `NIFTY_OHLC/NIFTY_OHLC/year=2024` as the old handoff says; `data/r13/idx_min.parquet` rebuilt from the debashis CSVs. Store 973 usable smirk days of 1,232 (expiry days and missing quotes skipped).
- Reproduce: `round6_risk_study.py` (smirk + levels), `round6_quant.py precheck`, `round6_trader.py A`, `opt_engine regime-study [--settle]`, `opt_engine cross-study ...` (commands in each spec). Outputs: `results/hunt/round6_*.json`.

# Round 7

Walk-forward: fit 2021-11..2024-12, OOS 2025-01 on. Limits: Rs 1 lakh, 1 lot (65), margin <= Rs 1 lakh, day >= -3 %, week >= -5 %. Each spec's own pre-check first.

**Nothing in round 7 passes. No Tier 1, no Tier 2. No round-7 risk spec had landed when the round started (4 specs: us_cue_gap, calendar, vol_managed, static_arb).**

| Spec | Result | Verdict |
|---|---|---|
| round7_us_cue_gap (trader) | **Data:** Kaggle `andrewmvd/sp-500-stocks` `sp500_index.csv` covers only 2014-12-22..2024-12-20 (no 2025-26), so it was merged with FRED `SP500` (2016-12-12..2026-12-11, public CSV, fetched from the Strategy env); 2020 overlapping days agree exactly. Merged file 2014-12-22..2026-12-11, 3,011 days. Beta (gap on US move, 2015-20) 0.258, t 18.3, R^2 0.186 (the IJFMR source says 0.149). Part A, fade of the residual gap: IS 2015-24 best mean F is +6.5 bps (|e| >= 0.8 %, n 179, t 0.50), 0.3 %: +1.9 bps (t 0.56), 0.5 %: +3.3 (t 0.52); 2021-24 negative at all thresholds (-0.3, -5.3, -8.4 bps); raw-gap fade is no worse (2015-20: +4.6 / +7.7 / +20.5 bps, t <= 1.34); OOS 2025-26 -4.8 / -1.9 / -8.1 bps. Residual does not predict the day (r on e: t -0.34 IS). Gate needs >= 10 bps, t >= 2.5. | FAIL, Part B not run |
| round7_calendar (quant) | 8 cells, Python sim, NIFTY, 514 trades for the primary. Every cell loses in IS and OOS. Primary night tdte2: IS -2.87 %/mo (t -7.94), OOS -1.75 %/mo (t -3.53), worst day -4.65 %, PF 0.29. Best cell day tdte2: IS -3.12 %/mo (t -4.7), OOS -1.65 %/mo (t -2.0); others -2.3 to -3.9 %/mo OOS. Peak margin about Rs 68k. SPA_c p 1.0 (best IS t -4.61). Extra-leg theta does not pay: the long next-week straddle loses more through slippage and decay than the short leg earns. | FAIL |
| round7_vol_managed (quant) | Base reproduces round 3 (IS 99 trades +1.39 %/mo t 1.27; OOS 49 trades +2.63 %/mo t 1.69, day -2.93 %). Managed (rv20 <= 15.77, 1.41 x IS median 11.15): IS 76 trades +1.08 %/mo t 1.25 (below base t 1.27); OOS 38 trades +2.81 %/mo, **t 2.08**, day -2.93 %, week -2.93 %, max drawdown 16.9 % (same as base). Inverse control: IS +0.31 %/mo (t 0.47), OOS -0.18 %/mo (t -0.23), so the filter keeps the right days. Bar needs a higher t than the base in both IS and OOS: IS is 1.25 vs 1.27. | NOT A PASS (IS fails); "keep for the paper trade": overlay is harmless and removes 11 OOS trades with 8 % of the profit |
| round7_static_arb (rules) | `opt_engine arb-study` on 19 cells (7 arms; spec said 21, `vert_*_lo` has no settle cells for some arms). Every arm loses: fly_call/close OOS -91 %/mo, fly_put/close -86 %, vert_*_hi/close -45 %/mo; guts/close -0.16 %/mo (54 fills, t -5.2); vert_*_lo only 6-14 signals, 0 OOS. `persist_next_minute` is 0.0-0.36 (gate 0.5), so the 1-minute mispricings (mean edge 1.6-4.8 points) are quote noise, not prices you can hit; costs alone are Rs 20 x legs. 2x slippage and `--min-edge 3` are worse or equal; SENSEX OOS -39 %/mo (fly) to 0. `settle_intr` -8 to -10 %/mo, `settle_value` -50 to -65 %/mo. Best OOS cell is 0.0 %/mo. | FAIL, no SPA needed (no cell positive) |

Notes:
- Vipul (2009) said box violations in India did not persist 2 minutes; here, from 1-minute closes, only 10-28 % persist one minute for flies and verticals.
- The vol-managed result is the only near-pass of the round, and it is a filter on the paper-traded 12:30 trend buy, not a new edge.
- Reproduce: `opt_engine arb-study` (commands in the spec), `round7_trader.py A --spx data/_dl/spx_merged.csv`, `round7_quant.py calendar`, `batch-sweep` of `configs/hunt/round7_trend_base.jsonl` then `round7_quant.py volman`. Outputs: `results/hunt/round7_*.json`.

# Round 8

Walk-forward: fit 2021-11..2024-12, OOS 2025-01 on. Both specs are risk-specialist gate studies (`round8_risk_study.py`, no trades, no costs); a test passes only with IS spread >= gate bps and |t| >= 2.5, and OOS same sign and at least half the size.

**Nothing in round 8 passes. No Tier 1, no Tier 2. Step 2 (option trade) was not run for either spec because no gate passed.**

| Spec | Result | Verdict |
|---|---|---|
| round8_carry_sentiment (risk) | 7 tests on the quintile spread (top minus bottom) of the option-implied carry (1,229 days with a 15:15 reading). IS / OOS spread in bps (t): z_c -> r_gap +2.3 (0.35) / +4.2 (0.41); z_c -> r_c2c -1.4 (-0.13) / -12.5 (-0.90); z_c -> r_next_sess -3.7 (-0.45) / -16.6 (-1.69); d_c -> r_gap -0.6 (-0.08) / +21.6 (1.94); d_c -> r_c2c +2.3 (0.19) / +3.4 (0.24); d_c -> r_next_sess +2.7 (0.30) / -18.2 (-1.91); i_c -> r_pm (gate 8 bps) +1.9 (0.37) / -13.4 (-2.11). Gate 25 bps and t 2.5 in IS: the best IS spread is +2.7 bps. The only OOS spreads that look big (d_c -> r_gap +21.6, i_c -> r_pm -13.4) have an IS spread of the opposite or near-zero sign, so they are not a fit-then-hold result. | FAIL: "carry level is not a signal" |
| round8_heavyweight_lead (risk) | 4 tests, 15 heavyweights vs the index at 10 checkpoints 10:00..14:30, per-day top-minus-bottom quintile spread (1,087 days). IS / OOS in bps (t): div -> t30 -0.62 (-0.62) / +3.07 (2.23); div -> t_eod -2.93 (-0.71) / +0.32 (0.07); lead15 -> t15 -0.32 (-0.64) / -0.46 (-0.62); lead15 -> t30 +0.14 (0.20) / -0.16 (-0.16). Gate 8 bps and t 2.5 in IS: best IS |spread| is 2.9 bps; the one OOS t of 2.23 has the wrong IS sign and is 3 bps. | FAIL: "heavyweights do not lead Nifty intraday" |

Notes:
- **Stock data source differs from the spec.** `--fetch` could not run: Upstox's candle host answers Python's default User-Agent with a Cloudflare 403 (error 1010) although the same GET works with curl. I did not work around that block. The spec's own fallback was used instead: Kaggle `shreyashautomation/nifty50-1min-data` (public; all Nifty 50 names, 1-minute, symbol-EQ CSVs) converted to `data/hunt/stocks1m/<SYM>.csv` (ts, close; not committed). That copy **ends 2026-06-19** (last HDFCBANK bar), so the lead OOS is 2025-01..2026-06 (not to 2026-11). 14 of the 15 names have ~444.7k bars; BAJFINANCE has 437.6k (some gaps). Not cross-checked against Upstox.
- The spec lists seven carry tests (3 + 3 + 1); the multiple-testing step (`round3_snoop.py`) was not needed since none passed.
- Reproduce: restore as in HANDOFF section 6, convert the Kaggle CSVs as above, then `python3 research/hunt/round8_risk_study.py` (writes `results/hunt/round8_risk_study.json`). The `ts` format is `YYYY-MM-DDTHH:MM:SS+05:30`.
