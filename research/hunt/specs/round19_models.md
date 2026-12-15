# round19_models (session-designed, round 19): combine the round 18 factors into models and turn them into Rs 1 lakh rules, after costs

Written 2026-12-15 after the round 18 results and before any round 19 number. Inputs: `results/hunt/round18_factor_map.json`, `round18_robust.json`, panel `data/hunt/r18/panel.parquet`.

## 0. What round 18 left (the inputs, stated honestly)
- 37 own-price tests. BH q < 0.10 and same sign in IS halves and OOS (Gate S): V3, V4, V7, R1 on Y1 and R5, G4 on Y2. **No test passed Gate S and Gate E together.**
- Post-hoc robustness (disclosed, can only remove): V3, V4, V7, R1 are level artefacts (within-period within-dte correlation falls from -0.08..-0.27 to +0.02..-0.15, partial correlation controlling ln IV, ln VIX and |gap|/ATR is -0.02..-0.05). **R5 (ln ATR5/ATR20) on the overnight straddle (Y2) is robust** (rho +0.147 IS, +0.139 OOS; within-period +0.145 / +0.146; partial +0.153 / +0.175; delayed 5-minute entry unchanged); G4 (|S&P previous return|) on Y2 is weaker but robust in sign.
- R5 and G4 were selected with OOS information (Gate S includes the OOS sign), so the 2025-01..2026-11 window is **not clean for them**; clean data exists only after the lake end (2026-11-09) and is reported separately if the Upstox backfill delivers it ("FRESH").
- Descriptive (not a test): short overnight ATM straddle, frictionless, lowest R5 tercile: IS +340, OOS +842 Rs per lot per night; unconditional short: +203 / +306. Every year 2022-2026 the low-R5 short beats the unconditional short.

## 1. Models (all causal / walk-forward; features = the 18 round 18 factors + dte class and overnight gap length as structural one-hots; missing values imputed with the training median)
- **M1 rule R5**: sell when R5 <= its expanding 33rd percentile (past values only). Sign fixed from round 18 (rho > 0 => sell low R5).
- **M2 rule R5+G4**: score = z(R5) - z(G4) (expanding z); sell when the score <= its expanding 33rd percentile.
- **M3 ridge**: target = straddle return Y (ret of the long ATM straddle at the series' timing); standardised features, alpha 300, expanding window, first 250 sessions training only, refit every 63 sessions; sell when the prediction <= the 33rd percentile of all earlier predictions. Never tuned.
- **M4 trees**: sklearn HistGradientBoostingRegressor(max_iter 150, learning_rate 0.05, max_depth 3, max_leaf_nodes 7, min_samples_leaf 40, l2 10, random_state 19), same schedule and rule as M3. Never tuned.
- **M5 regime**: KMeans(k = 3, n_init 10, seed 19) on the standardised [R5, R1, V1, G5, V4] of the training window; the cluster with the lowest mean training return is the "rich" regime; sell when a day is assigned to it. Refit every 63 sessions.
- **M0 baselines**: sell every eligible day (no model).
Timing variants: **ON** (evaluated 15:20, exit next 09:20, dte >= 1, factors at tt = 1) for M0-M5; **ID** (evaluated 09:20, exit 15:20 the same day, dte >= 1, factors at tt = 0) for M0, M3-M5 only (R5 / G4 showed no intraday effect in round 18, so the rules M1-M2 are not run intraday).

## 2. Structures (real option quotes at the entry and exit minutes)
Defined-risk iron fly, 1 lot of 65: sell ATM CE and PE, buy CE at K+w and PE at K-w, **w in {100, 200}** (naked straddle needs about Rs 1.87 lakh, a strangle Rs 1.83 lakh, from `results/r13/margins.json`).
Margin per structure = real Upstox margin measured in round 13 (Nov 2026, lot 65, spot 25,045): w 100 Rs 66.5k, w 200 Rs 68.3k (both on non-expiry days; dte >= 1 only, so no expiry-day ELM). A trade is dropped, and counted, if any of the eight quotes is missing.
Costs: fills at the bar open +/- max(0.5 % of price, Rs 0.10) per leg and side; Rs 20 per order (8 orders); STT 0.15 % on sold premium (shorts at entry, longs at exit); exchange 0.0353 % of premium turnover; GST 18 % on brokerage + exchange; stamp 0.003 % on buys.

## 3. Series, counts and bars
Series = ON: M0-M5 (6) x w (2) = 12; ID: M0, M3, M4, M5 (4) x w (2) = 8; total **20 series, 16 of them models (M0 excluded from the model family count)**.
Periods: WF-IS = 2022-12..2024-12 (after the 250-session warm-up), OOS = 2025-01-01 on (flagged "dirty" for M1 / M2 as in section 0), FRESH = after the lake end 2026-11-09 if available.
Tier 1 (all): OOS net >= +1.0 %/mo of Rs 1 lakh, OOS daily-trade t >= 2.0 (series with trades only on selected days; t on trade P&L), WF-IS net > 0, real margin <= Rs 1 lakh, worst day >= -3 % (-Rs 3,000), worst week >= -5 %, Hansen SPA_c p <= 0.10 over the 16 model series (stationary bootstrap, mean block 10, 2,000 draws), placebo p <= 0.10 (1,000 random day sets with the same trade count).
Tier 2 = all except the worst-day / worst-week limits. Anything else fails. Neighbouring w must have the same sign OOS. No setting is changed after seeing results; if nothing reaches Tier 2 the answer is "no rule", reported with the numbers.

## 4. Outputs
`results/hunt/round19_models.json` (every series, IS / OOS / FRESH), table in LEADERBOARD.md "Round 19", and for the best series a plain-words trade rule sized for Rs 1 lakh with its margin, worst day and costs.

## 5. Amendment A (written after the first run of section 1-3 and before the second run; disclosed)
**What happened.** The first run (wings w = 100 and 200, 20 series, results kept in `results/hunt/round19_models_narrow_wings.json`) lost in every series: OOS net -1.4 to -3.4 %/mo for the 16 model series, SPA_c p 1.00. A frictionless check shows why and it is a
design flaw of my spec, not a model result: the overnight ATM straddle earns +Rs 241 a night frictionless (969 nights), but the iron fly with wings 100 earns +Rs 16 (sd 4.1 points) and with wings 200 +Rs 57 (sd 10.7 points), because the bought wings give back almost all of the
edge; the round-trip friction of 8 legs is about Rs 500. No signal can rescue a structure whose unconditional frictionless gross is 3 % of its friction.
**Amendment.** Wider wings are the only way to keep the straddle's premium inside Rs 1 lakh of real margin: w = **400** (Rs 73,684, quotes exist for the whole period) and w = **800** (Rs 91,493; quotes only in the Upstox era, from 2024-10, so no WF-IS beyond 2024-10..12 and it cannot reach Tier 1 on the WF-IS rule; reported OOS only).
Everything else is unchanged: same five models, same schedule, same rule, no tuning. The SPA_c family is now **all 32 model series** (16 narrow + 16 wide), the Tier bars are unchanged, and the wide wings were chosen from the margin table and the frictionless check above, not from any model result.
The wing choice is **not a free parameter that was tuned**: the two wide wings are the two margin-feasible widths in the round 13 measurement that have quotes; if neither works, "no rule".
