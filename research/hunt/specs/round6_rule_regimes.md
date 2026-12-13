# round6_rule_regimes: did the 2024-25 SEBI and exchange rule changes move the option-seller and trend edges?

Owner: rules specialist. Status: spec + engine support (`opt_engine regime-study`), not yet run.

## Why this is a new source of edge
Every backtest in rounds 1-5 pooled NIFTY data from 2021-11 to 2026-11. Three rule changes split that window:

| Regime | Dates | What changed |
|---|---|---|
| `pre` | before 2024-11-20 | several weekly index expiries a week across NSE and BSE, no extra expiry-day margin |
| `r1` | 2024-11-20 .. 2025-08-31 | one weekly expiry per exchange, extra 2% ELM on short options on expiry day, bigger contract size |
| `r2` | from 2025-09-01 | NIFTY weekly expiry moved to Tuesday, SENSEX to Thursday |

Sources: SEBI circular "Measures to strengthen Equity Index Derivatives Framework for Increased Investor Protection",
1-Oct-2024 (phases from 20-Nov-2024); NSE Clearing circular CMPT64639 on the 2% expiry-day ELM; the exchanges' expiry-day
change effective 1-Sep-2025 (all three already used in rounds 1-3). The circular numbers are as recorded in earlier
specs; the dates are the load-bearing part.

The claim to test: if fewer expiries and costlier expiry-day shorts changed who sells 0DTE and 1DTE options, the
seller's average points (and the trend continuation behind round 3's closest near-miss, `round3_trend_delta`) may
differ between regimes. A pooled backtest then mixes two markets: it can hide a post-rule edge or show an edge that
no longer exists. Nobody has tested this in any round (checked all specs in research/hunt/specs for regime splits:
round2_two_expiry and others mention the dates only as context; round2_priced_vs_realised picks seller or buyer
from a rolling window of past expiries, which adapts to change but never asks whether the rule dates split the data).

Counter-evidence: SEBI's own F&O studies show retail option volume stayed high after the measures, so the seller side
may not have changed much; r2 has only about 60 NIFTY expiry days to 2026-11, so a real difference can still fail t >= 2.

## Step 1: regime study (decides everything)
```
opt_engine regime-study --cache data/cache/nifty_5y.bin            > results/hunt/round6_regime_nifty.json
opt_engine regime-study --cache data/cache/nifty_5y.bin --settle   > results/hunt/round6_regime_nifty_settle.json
opt_engine regime-study --cache data/cache/sensex_upx.bin          > results/hunt/round6_regime_sensex.json   # r2 only, tdte view
```
Cells (crates/cli_runner/src/regime_study.rs): `short_straddle_e0920/tdteN` and `short_straddle_e1230/tdteN`
(sell the synthetic-ATM straddle at 09:20 or 12:30, value at 15:15, or at the settlement proxy on expiry day with
`--settle`; seller points in bps of spot, before costs) and `trend_cont/tdteN` (12:30 -> 15:15 index move signed by
the 09:20 -> 12:30 move). Each cell gives pre, r1, r2, post (= r1 + r2) and Welch tests r1/r2/post vs pre.

Gate to go on: for NIFTY tdte0 or tdte1, a `post_vs_pre` or `r2_vs_pre` difference with |t| >= 2 in either straddle
cell or in `trend_cont`. If no cell passes, the rule changes did not move these edges and this spec stops here
(write that in the LEADERBOARD; it closes the "maybe the old data hides it" question for every earlier near-miss).

## Step 2: re-test earlier near-misses on post-rule data only (only if Step 1 passes)
No new parameters. Re-run the existing configs with the window cut to r2:
```
opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round3_trend_delta_nifty.jsonl     --date-from 20250901 --out results/hunt/round6_r2_trend_delta.json --with-daily
opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round3_settle_nearmiss_nifty.jsonl --date-from 20250901 --out results/hunt/round6_r2_settle.json      --with-daily
opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round3_risk_capped_nifty.jsonl     --date-from 20250901 --out results/hunt/round6_r2_capped.json      --with-daily
```
Run only the family whose Step 1 cell moved (trend_cont -> trend_delta; straddle cells -> settle and capped).
IS = 2025-09-01 .. 2026-04-30, OOS = 2026-05-01 onward. Count these configs in the SPA run together with their
round-3 originals (`round3_snoop.py --match 'R3D|R3S|capped'`), since this is the same family on a new window.

## Limits and pass bar (unchanged)
₹1 lakh, 1 lot, margin within ₹1 lakh; risk per trade 1-2%, daily stop -3%, weekly -5%. Pass: OOS >= 3%/month,
t >= 2, worst day >= -3%, no week below -5%, neighbours positive, SPA p <= 0.10.
