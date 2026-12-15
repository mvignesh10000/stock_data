# round21_factors2 (session-designed, round 21): factors not yet tested against the option's own price, combinations and regime models, with the margin cap gone

Written 2026-12-15 after round 20 and before any round 21 number. Seen already (disclosed): all round 18 / 19 / 20 tables. Nothing about the 14 new factors below has been computed.

## 0. Frame
- Capital = real margin of the structure (round 20 convention); risk limits in % of it (night / day >= -3 %, week >= -5 %); target 3-5 %/month, profitable months and quarters.
- Targets (own-price, frictionless, long ATM straddle, as in round 18; a seller takes the opposite sign): **Y1** intraday 09:20 -> 15:20 (all sessions with a quote), **Y2** overnight 15:20 -> next 09:20 (dte >= 1), **Y4** = Y1 restricted to expiry days (dte 0; new here, because round 20 found the 09:20 expiry-day sellers earn their money in 2025-26 only). De-meaned on IS means by dte (Y1), dte x overnight gap length (Y2), none (Y4).
- Splits: IS 2021-11..2024-12 (halves split 2023-07-01), **OOS 2025-01-01..2026-11-09 is clean for the 14 new factors** (never looked at, and Gate S below selects on IS only; OOS is read once), FRESH = sessions after 2026-11-09 (reported alone). For the 18 old factors on Y4 the OOS is semi-clean (they were seen on Y1 / Y2 only). Anything that contains R5 or the round 18 selected factors (the models in part 2) is flagged dirty.

## 1. Part 1: the factor map, second pass (60 tests)
New factors (all causal; sessions strictly before day d unless stated; 1-minute NIFTY index returns r, RV = sum r^2 per session, BV = (pi/2) sum |r_j||r_j-1|, RS+/RS- = sum of r^2 over up / down minutes, gap = ln(open 09:15 / previous close)):
| id | definition | family | why it is not already tested |
|---|---|---|---|
| F1 RVC | ln(mean RV last 5 sessions / mean RV last 20) | realised variance | R5 from daily true range; this is the 1-minute estimator (robustness of R5, not a new discovery) |
| F2 JUMP | ln(sum RV / sum BV), last 10 sessions | jumps | round 10 scout tested jump share against next-day realised / implied, not the option's own P&L |
| F3 SJV | (sum RS+ - sum RS-) / sum RV, last 10 sessions (Patton and Sheppard 2015: "negative jumps raise long-term variance, positive jumps lower it") | semivariance | same: tested against realised / implied only (round 10 shape) |
| F4 ONS | sum gap^2 / (sum gap^2 + sum RV), last 20 sessions | overnight share | overnight vs intraday variance split (the literature models them separately; Hansen and Lunde 2005) |
| F5 GAPR | ln(mean abs overnight gap, last 20 / (0.8 x iv x sqrt(gap days / 365))) | realised vs implied overnight move | G1 / R3 used today's gap, not the recent gap history against the implied overnight move |
| F6 MOM20 | ln(close t-1 / close t-21) | trend state | round 17 used it against q and a fly, not the own-price straddle |
| F7 AMOM20 | abs F6 | trend strength | same |
| F8 MA50 | (close t-1 - mean of last 50 closes) / ATR14 | distance from trend | new |
| F9 DOWN | consecutive down closes ending t-1 (cap 5) | streak | new |
| F10 MEXP | 1 if the weekly expiry of the day is the last weekly expiry of its month | expiry cycle | round 8 tested direction, not straddle P&L |
| F11 TOM | 1 if the day is among the last 2 or first 3 sessions of a month | flows | round 4 tested direction |
| F12 USVIX | abs change of the US VIX in the previous US session | cross-asset | round 8 tested q, not the own-price straddle |
| F13 GRV | ln(std of S&P 500 daily returns last 5 / last 20), lagged | global compression | R5 on a global series |
| F14 PCROI | ln(sum put OI / sum call OI), strikes within +-500 of the ATM, at the evaluation minute bar | option positioning | PCR was tested against direction (rounds 4-5), not the own-price straddle |
Tests: 14 new x {Y1, Y2, Y4} = 42, plus the 18 old factors x Y4 = 18: **60 tests**, one family (BH q over all 60 on IS; the circular-shift family-wise check as in round 18).
**Gate S (IS-only selection, then one OOS read):** IS Spearman |rho| with BH q < 0.10, same sign in both IS halves, **then** OOS same sign with one-sided p < 0.05. For the factors that pass the IS part the OOS p is also reported x the number of IS passers (Bonferroni).
**Gate F (frictionless option P&L, the round 17 lesson):** the seller-side tercile (IS cut points) of the naked ATM straddle must earn a **frictionless mean >= the structure's round-trip cost** (spec costs and slippage, per test: the round 18 cost function) in IS **and** OOS, and the top-minus-bottom tercile spread of frictionless P&L must have the right sign in both with Welch t >= 2 in IS. A factor passes only if it passes S and F; a pass is "Tier 2 candidate", never a trade.
Robustness (post-hoc, can only remove, as in round 18): within-period demeaning, partial correlation with ln IV, ln VIX and |gap| / ATR, 5-minute entry delay is not rerun (the panel has no delayed quotes for these).

## 2. Part 2: combinations and regime models, overnight, unhedged
Structures (one lot, entry 15:20, exit next 09:20, dte >= 1, costs and margins as round 20): naked ATM straddle and naked strangle +-200 (the two with the best risk / return in round 20).
Models, all walk-forward (250-night warm-up, refit every 63 nights, the round 19 schedule, never tuned): **M1** R5 rule (round 19); **M3** ridge (alpha 300) and **M4** gradient-boosted trees (round 19 settings) on the **32 factors** (18 old + 14 new) + dte / gap one-hots; **M5** 3-cluster k-means on [R5, R1, V1, G5, V4] (round 19); **M6** 3-component Gaussian mixture (full covariance, seed 21) on the standardised [R5, F1, ln VIX, F4]: sell when the day falls in the component with the lowest mean training Y2 (the seller's regime); **M7** R5 AND the strongest new factor that passes Gate S + F in part 1 (a two-factor rule, both on the favourable side of their expanding tercile) - **only run if some new factor passes both gates**; otherwise not run and said so.
Series: M1, M3, M4, M5, M6 x 2 structures = 10 (M7 would add 2). SPA_c (stationary bootstrap, block 10, 2,000 draws) over them on the OOS axis; placebo p as in round 20. **"Adds information"** is claimed only if a model's OOS mean exceeds M1's on the same structure with a paired daily-difference t >= 2 (no model is better than R5 on its own by assertion).
Tiers as in round 20 (Tier 1: OOS >= +3 %/month of margin, t >= 2, WF-IS > 0, limits, SPA_c p <= 0.10, placebo p <= 0.10, >= 60 % of OOS months profitable; Tier 2: the same without the limits and with >= +1 %/month). Every model that contains R5, or the factors chosen in round 18 with OOS in view, is "provisional until FRESH".

## 3. Multiple testing and outputs
Part 1: 60 tests, BH q < 0.10 plus Bonferroni over IS passers for the OOS read; Part 2: 10 series, SPA_c. Results: `results/hunt/round21_scan.json`, `round21_models.json`; LEADERBOARD.md "Round 21"; scripts `research/hunt/r21_panel.py`, `r21_scan.py`, `r21_models.py`. If F14 (OI) cannot be built it is dropped before any test is run and counted as not run. No setting is changed after seeing results; amendments, if any, are written before the next run.
Sources for the factor families (read as summaries only, not the full papers; the factors are not claimed to be implied by them): Patton and Sheppard, "Good Volatility, Bad Volatility: Signed Jumps and the Persistence of Volatility", Review of Economics and Statistics 97(3), 2015; Bollerslev, Tauchen and Zhou, "Expected Stock Returns and Variance Risk Premia", Review of Financial Studies 22(11), 2009 (the variance risk premium, implied minus realised, is the object the straddle P&L measures); Hansen and Lunde 2005 on combining overnight and intraday variance (cited via a search summary).

## 4. Amendment A (written after part 1 ran and before part 2 ran; disclosed)
Part 1 result known when this is written: Gate S passers F1 (RV compression, correlation 0.81 with R5, partial after R5 only +0.04 IS / +0.16 OOS), F4 (overnight variance share, rho -0.165 IS, uncorrelated with R5 in IS, partial after R5 -0.16 IS / -0.10 OOS) and F5 on Y1; S and F together: **F4 on Y2 only** (seller side = the high tercile of F4). So M7 is run as specified: R5 in its expanding lower tercile AND F4 in its expanding upper tercile (both past-only, >= 120 history). Because that conjunction fires on only about 1 night in 9, **M7b** is added before running, one extra rule and nothing else: score = z(R5) - z(F4) (expanding z, past only), sell when the score is in its expanding lower tercile (the round 19 M2 form). Series: 7 models (M1, M3, M4, M5, M6, M7, M7b) x 2 structures = **14**; SPA_c over the 14. No other change.
