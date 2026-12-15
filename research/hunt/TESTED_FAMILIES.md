# Tested factor families (closed list), as of round 21 + pre-hunt rounds

Written 2026-12-14 for round 10 (updated after round 10 ran). Before writing a new spec, check its signal against this list. If the signal is a
re-parameterisation of a family below (new threshold, new time, new instrument for the same signal), it is **not new**.
Sources: `research/hunt/HANDOFF.md`, `results/hunt/LEADERBOARD.md`, `EXPERIMENT_LOG.md` (pre-hunt rounds 5-14),
and the user's other channel (ai_trader repo, `claude/strategy-discovery-v2`). "IS"/"OOS" as in HANDOFF section 1.

Standing lesson (rounds 9-11 pre-hunt, round 8-9 hunt): any trend/drift signal on Nifty gives 2-9 bps a trade gross,
against ~12-15 bps of option friction. Unconditional intraday option selling outside expiry day earns about its cost.
A new idea is only worth testing if it plausibly moves **more than ~15 bps a trade** or **times volatility selling**.

## A. Option-selling structures (unconditional or lightly filtered)
| Family | Where tested | Verdict |
|---|---|---|
| Expiry-day iron fly / straddle (Strategy B), wings by strikes or premium, leg SL, overall SL, re-entry | pre-hunt v5-v8, R5-R8, round 1 risk_fly_capital | weak, period-dependent; needs Rs 1.4-2L margin |
| One-sided expiry-day credit spread (half-fly), side rules, lift, capped, two expiries (NIFTY+SENSEX) | round 1 risk_halffly(_pick), round 2 halffly_robust/lift/side_rule/two_expiry, round 3 capped_spread | near miss, day limit breached |
| Expiry-day OTM put skew spread | round 1 quant_expiry_put_skew | fail (CE control better) |
| Day-before-expiry fly/condor, DTE1-4 straddles, afternoon theta | round 2 1dte_fly, pre-hunt v6/v7 H2, R10 | fail |
| Every-day intraday straddle/strangle with wings | pre-hunt R10 | fail (PF 0.57-0.89) |
| Overnight weekly fly (Strategy W), T-2..T-4 | pre-hunt R12 | live candidate elsewhere, Rs 1.1L margin |
| Weekend / holiday fly | round 1 quant_nontrading_fly | fail |
| Monthly 15-delta strangle with adjustments | round 2 monthly_strangle | fail (margin) |
| Hold to settlement average / settlement-window mispricing (avg, lag, mom, pin, settle_study, settle_nearmiss) | rules_* round 1, round 2 settle_hold, round 3 settle_nearmiss | ~0 %/mo, proxy unverified |
| Calendar spreads (expiry-day, front-week vs next) | pre-hunt R7, round 7 calendar | fail badly |
| Static no-arbitrage violations (flies, verticals, guts) | round 7 static_arb | fail |
| Trailing / hedged straddles, ufly, delta condor | round 1 trader_* | fail |
| Pre-expiry short near trend, expiry-day staggered ATM straddle, red-day call spread (ai_trader repo) | other channel | small samples, paper only |

## B. Volatility-timing signals for sellers/buyers
| Family | Where tested | Verdict |
|---|---|---|
| India VIX level / regime (sell low-mid VIX, buy high VIX), VIX floor | pre-hunt v8, R6 VIX filter | unstable / mild filter only |
| IV vs realised (priced vs realised, IV/RV5, IV rank) | round 2 priced_vs_realised, pre-hunt R9/R10 | fail |
| Realised-vol managed sizing (rv20 filter) | round 7 vol_managed | harmless filter, not an edge |
| India VIX runs (fade 3-day runs) | round 6 vix_runs | fail |
| Weekly IV term slope | round 4 term_slope | fail |
| Event IV crush (FOMC, RBI, budget, India events) | round 4 event_crush | fail |
| US VIX change -> India realised/implied ratio (us_vol_spill) | round 8 | index gate passed, options fail |
| Straddle-return momentum (same window next day) | round 5 straddle_momentum | fail |
| Time-of-day windows for straddle buy/sell | round 5 time_of_day, intraday_long_vol | fail |
| Narrow-range days NR4/NR7/inside day -> expansion | round 6 nr_expansion | fail |
| Morning sector dispersion -> afternoon vol | round 8 sector_dispersion | fail |
| Dealer gamma exposure (GEX from OI) | round 4 dealer_gamma | fail |
| Trend vs whipsaw day type (descriptive) | pre-hunt R8 | descriptive only |

## C. Directional index signals (any instrument)
| Family | Where tested | Verdict |
|---|---|---|
| Opening-range breakout (futures, options, 30-min ORB sell, gap days) | pre-hunt R10/R11, v8 G, round 9 orb_sell | fail after costs |
| Morning trend -> afternoon (09:20->12:00/12:30 continuation, 12:30 expiry-day trend buy) | pre-hunt R14, rounds 1-3, round 7 | the one near miss (t 1.7-2.1) |
| Overnight momentum (day move -> next open), trend filter (Strategy M), overnight drift vs carry | pre-hunt R13/R14, ai_trader overnight follow | real but needs margin |
| Gap follow / gap fade (raw and US-residual) | pre-hunt R11/R14, round 7 us_cue_gap, round 2 why_failed (Gap-and-Go) | fail |
| Moving-average / EMA crossovers, EMA100/200 regime | pre-hunt R11, round 9 ema100_regime | fail |
| SuperTrend / SAR (intraday, weekly+daily, ADX filter) | round 2 sar_spread, round 9 dual_st_adx, dual_st_daily | fail |
| Donchian / Turtle breakout, Turtle Soup failed breakout | round 4 swing_trend, round 6 turtle_soup | fail |
| RSI(2) dip, generic mean reversion | round 4 rsi2_dip, pre-hunt R11 MR | fail |
| Round-number levels (100/500) bounce/break | round 6 round_levels | fail |
| Session drift (open-to-close put), intraday drift | round 5 intraday_drift | fail |
| Time Dilation candle count (Instagram) | xaxis_9 | fail |
| Rule-change regimes (SEBI 2024-25) | round 6 rule_regimes | fail |
| Expiry cycle (T-1 dip, T+1 bounce), cross-expiry SENSEX day | round 8 expiry_cycle, round 6 cross_expiry | fail |
| Turn of month, SIP/salary flows, pre-holiday | round 4 calendar_flows, flow_calendar, turn_of_month | fail after costs |
| European open timing | round 8 europe_open | fail |

## D. Positioning, flow and cross-market leads
| Family | Where tested | Verdict |
|---|---|---|
| Participant-wise OI (FII, client futures crowding) | round 5 fii_positioning, client_crowding, positioning_daily | fail (data ends 2023-04) |
| Put-call ratio (EOD, intraday, OI and volume) | round 5 positioning_daily, option_flow, pre-hunt R10 filters | fail |
| Intraday option buying/writing flow (OI change, volume) | round 5 option_flow | fail |
| Max-OI strike pin, OI walls, max pain | rules_pin_credit, pre-hunt R9/R10 | fail |
| Option smile shape (risk reversal, put smirk; level, change, intraday change) | round 6 smirk_signal | closest t 2.26, fail |
| Option-implied forward carry / put-call parity basis | round 8 carry_sentiment | fail |
| Options leading the index (synthetic lead) | round 4 synthetic_lead | fail |
| S&P 500 overnight return -> gap; US VIX -> India vol | round 7 us_cue_gap, round 8 us_vol_spill | fail |
| Bank Nifty residual lead | round 8 bank_lead | fail |
| Heavyweight stocks lead / divergence | round 8 heavyweight_lead | fail |
| Sector breadth as trend filter | round 8 sector_dispersion | fail |

## Round 10 (run 2026-12-14; all 8 run specs failed their index gate, see HANDOFF 6c) and specs still to run
| Spec | Family | Result |
|---|---|---|
| round10_cpr_width (trader) | Central Pivot Range width = where yesterday closed inside its range | FAIL, 0/6 |
| round10_value_area (trader) | Market Profile 80 % rule, yesterday's value area | FAIL (F +2.2 bps IS) |
| round10_open_volume (trader) | first-hour Nifty 50 stock volume -> rest-of-day move size | FAIL, 0/3 |
| round10_volume_reversal (risk) | index moves on heavy stock turnover reverse | FAIL, 0/4 |
| round10_vix_surprise (risk) | India VIX change not explained by the Nifty move -> direction | FAIL, 0/3 |
| round10_realized_skew (risk) | realised skewness / signed semivariance -> direction | FAIL, 0/4 x_ tests |
| round10_cricket_mood (quant) | India cricket losses -> next session | FAIL |
| round10_us_holiday_gap (quant) | sessions after a US holiday (no US cue) -> option pricing | FAIL |
| round10_cas_auction_drift, cas_expiry_freeze, rebalance_close (rules) | closing auction (from Aug 2026), expiry 15:15 freeze, passive rebalance days | specs pushed; see HANDOFF / LEADERBOARD |
| round10_scout_jump_iv_drift (scout) | IV path in the minutes after a price jump, and after an IV-only shock | not yet run |
| round10_scout_realized_shape (scout) | down vs up semivariance, jump share -> next-day realised over implied (size only) | not yet run |
| round10_scout_path_efficiency (scout) | straightness of the morning path (efficiency ratio, variance ratio) -> afternoon whipsaw | not yet run |
| round10_scout_indicator_zoo (scout) | 80 textbook rules (MACD, Bollinger, Stochastic, CCI, Ichimoku, candlesticks ...) under FDR/SPA | not yet run |

## Looked at in round 10 and not specced (with the reason)
- MSCI / FTSE / Nifty rebalance days: the scout judged about 4-8 events a year too few for t 2.5; the rules specialist
  specced it anyway as round10_rebalance_close (with the closing-auction specs), so it is covered.
- FII/DII provisional cash flows: free history found only for 2018-2024 (Mendeley "Institutional and Daily Returns (NSE)",
  CC BY 4.0); published after the close, and positioning in futures (a near relative) already failed in round 5.
- Google search "fear" index (Da, Engelberg & Gao 2015 FEARS): daily Google Trends history for India has to be stitched
  from short windows and the API often refuses cloud requests, so the data step is unreliable.
- Monday reversal (fade Friday's move on Monday): source figures are "illustrative, not tested"; weekday is tied to tdte
  since weekly expiry is on a fixed day, which the tdte work already covers.
- USD/INR, crude, bond yields: only daily FRED series are free (the INR rate is a New York noon rate), and the residual
  gap idea with S&P 500 already failed in round 7 (us_cue_gap).
- Asian session leads (Nikkei, Hang Seng intraday): no free intraday history found.
- Scout drafts dropped because the trader and risk specialists pushed the same idea first: CPR width (= round10_cpr_width),
  VIX residual (= round10_vix_surprise; the scout's extra "next-day IV mean reversion" target could be added there as a
  report arm), cash-market volume surprise / VPIN (= round10_open_volume and round10_volume_reversal).

## Added in round 12 (improved YouTube setups; all fail, see LEADERBOARD "Round 12")
- 5-minute ORB variants (instant opposite-option confirm, gap-aligned break, narrow first range, 12:30 exit): best IS +4.5 bps (narrow range, t 1.4, +4.8 OOS), friction needs +15. Only the narrow-range sign is consistent; not an edge today.
- Premium and index "level grids" (side by spot, expected-move step 0.25 x straddle, hold to close, morning only): real hit rate equals the shifted placebo in every variant.
- Expiry-day 14:00 / 14:30 premium-breakout lottery (realised-vs-implied filter, later start, trail exit): negative IS and OOS in every variant.

## Added in round 12 part 2 and round 13 (all fail; see LEADERBOARD "Round 12 part 2" and "Round 13")
| Family | Where tested | Verdict |
|---|---|---|
| Expiry-day 15:16 condor held to official settlement (CAS) | round12_cas_condor_confirm | NIFTY post_x1w t 1.91 (n 14), edge only in frozen-index sessions; near miss, not a pass |
| Closing-auction price push reverses over 1-3 sessions | round12_auction_impact_reversal | fail (beta ~0) |
| Straddle premium crossing its own average line (sell or buy) | round12_straddle_vwap | fail (no excess over matched-minute control that survives OOS or friction) |
| One heavyweight's residual gap as a vol signal | round12_heavyweight_gap | index gate pass (q +0.13 IS), long straddle loses (OOS -1.1 to -1.4 %/mo) |
| Lunar calendar (Amavasya, Ramadan) | round12_lunar_calendar | fail, signs flip OOS |
| Far-OTM volume share (retail lottery demand) -> sell wings | round12_lottery_wings | fail |
| Tail richness vs flat smile -> condor vs fly | round12_tail_ratio | gate pass 1/12, Part B fail (margin > Rs 1 lakh, OOS negative) |
| Vol of vol net of VIX level | round12_vol_of_vol | gate 1 IS +0.093 but OOS sign flips; gate 2 fail |
| Re-centred long straddle on US-VIX spill days | round12_recentred_straddle | fail, all cells negative; spill family closed |
| Realised pairwise correlation of the 50 constituents -> index realised/implied | round13_realised_correlation | fail (controls remove it) |
| Equal-weight vs cap-weight spread (narrow leadership) | round13_narrow_leadership | fail |
| Wikipedia attention (NIFTY_50, BSE_SENSEX page views) -> realised/implied | round13_wiki_attention | **index gate passes (q +0.088 IS, NW t 3.85, OOS +0.042), long straddle loses**; not an option edge |
| Monthly vs weekly expiry day for a seller | round13_monthly_expiry | fail, signs flip |

Pattern after rounds 8, 12 and 13: three different signals (US VIX, heavyweight gap, Wikipedia attention) all lift next-session realised/implied by 0.04-0.13, and none turns a long straddle positive. A volatility-timing signal now has to beat the straddle's own bleed (about -4 to -8 %/mo unconditional), not just move q.

## Added in rounds 14 and 15 (all fail; see LEADERBOARD "Round 14" and "Round 15")
| Family | Where tested | Verdict |
|---|---|---|
| Sell defined-risk premium only when US-VIX spill, heavyweight gap and Wikipedia attention all say calm; stand aside on flagged days | round14_calm_sell | fail: flagged days do no worse than unflagged OOS; the strict conjunction leaves 46 IS / 8 OOS trades (about -0.1 %/mo), the unflagged set -3 %/mo with margin > Rs 1 lakh |
| NIFTY expiry condor after 15:15 held to the official close, with four more expiries (to 2026-12-08) | round14_cas_recheck | fail: post_x1w t 1.91 -> 1.18, worst trade -Rs 3,143; edge only in frozen-index sessions (live sessions -Rs 493 a trade); not a strategy |
| Nikkei 225 same-day return (known 11:30 IST) -> Nifty afternoon direction or realised/implied | round15_nikkei_lead | fail (direction +5.9 bps t 1.6, OOS +1.1; vol NW t 0.65) |
| Cross-asset macro shock (WTI, US 10y yield, USD/INR absolute change) -> realised/implied | round15_macro_shock | index gate fail: q +0.075 IS (NW t 2.82), second half +0.036, OOS -0.002 |
| Session before / after a market holiday -> realised/implied | round15_holiday_calm | fail (pre -0.032, OOS flips to +0.055) |
| Results season (second half of Jan, Apr, Jul, Oct) -> realised/implied | round15_results_season | fail (halves -0.044 / +0.084) |
| Same-day morning realised/implied -> afternoon realised/implied; sell a fly/condor after a calm morning (10:30, 11:15, 12:30) | round15_calm_morning | index gate **pass by a wide margin** (q gap +0.33 to +0.38, NW t > 20, OOS the same); options fail: calm-morning flies -0.8 to -1.9 %/mo IS, best OOS -0.13 %/mo (12:30 fly n6, t -0.3), margin > Rs 1 lakh; the bleed falls from -6 to -1 %/mo, costs still win |

Pattern after round 15: a q signal now exists that is ten times the earlier ones (intraday persistence, 0.33-0.38 vs 0.04-0.13) and a seller that waits for a calm morning still ends at about break-even after costs. Filtering the days for a four-leg defined-risk structure cannot rescue it; a cheaper structure (two legs, no wings, so more margin) or a better execution (no 0.5 % slippage on the wings) is the only direction left, and both leave the Rs 1 lakh risk limits.

## Added in rounds 16 and 17 (all fail; see LEADERBOARD "Round 16" and "Round 17")
| Family | Where tested | Verdict |
|---|---|---|
| Calm-morning seller, two-leg structures (one-sided credit spreads atm / o2, wing 4; naked strangles o6 / o10) | round16_refine A (18 series) | fail: IS -0.13 to -1.36 %/mo for the spreads, none positive OOS in the IS pick (-0.70), strangles need Rs 2.5-2.8 lakh margin |
| Calm-morning fly with cheaper execution (half slippage S1, near-touch S2) | round16_refine B (12 series) | fail: every IS cell still negative (Rs 9k-52k over 4 years); statutory costs alone are already negative in all 9 IS cells; margin Rs 1.39-1.53 lakh |
| Calm-morning fly / condor on expiry day only | round16_refine C (9 series) | fail the margin gate; 12:30 fly n4 / n6 OOS +0.74 / +0.79 %/mo on 18 trades (t 2.7-2.8) but IS +0.22 / +0.29 (t 0.7-0.8), SPA_c p 0.89 over 39 series |
| **Frictionless option P&L as the gate (own-IV benchmark)** | round16 D0, round17 Gate F | method lesson: calm mornings earn the same frictionless gross as busy mornings in the IS (Rs 36-206 a trade vs 37-150), so a q gap measured against VIX is already priced in the option's own implied vol; round-trip friction of the fly is about Rs 387 (222 statutory + 165 slippage) |
| Distance from the 252-session high, 20-session momentum (leverage state) -> q and frictionless fly P&L | round17_leverage_drawdown, round17_leverage_momentum | Gate Q: drawdown fail, momentum passes (-0.157 IS, NW t -4.28, OOS -0.079); Gate F fail for both (no separation, momentum wrong sign) |
| Penultimate half hour -> last half hour return and next gap (closing-session momentum) | round17_last_half_hour | fail: r_last +4.8 bps IS (t 4.62, OOS +1.0), bar 15 bps; next gap IS +3.2 bps |
| Geomagnetic activity (daily Ap, GFZ) -> q, return, frictionless fly P&L | round17_geomagnetic_ap | fail: q +0.004 IS, no separation of fly P&L |

Pattern after round 17: two vol signals (calm morning, 20-session momentum) pass an index gate against VIX and show no separation in the option's own frictionless P&L. An index q gate against VIX is necessary but no longer sufficient; use the frictionless option P&L (D0) as the primary gate. Not yet tried and needing the Python overnight simulator (`data/sim`): same-day calm -> overnight fly (Strategy W conditioning).

## Added in rounds 18 and 19 (factor map against the option's own price; see LEADERBOARD "Round 18" and "Round 19")
New method: every factor is tested against the **frictionless P&L of an ATM straddle** (Y1 intraday 09:20 -> 15:20, Y2 overnight 15:20 -> 09:20), de-meaned by dte and overnight gap length, with BH q < 0.10, a family-wise circular-shift check, the same sign in both IS halves and OOS, and (post-hoc, disclosed) within-period / delayed-entry / partial-correlation robustness.
| Family | Where tested | Verdict |
|---|---|---|
| Weekly ATM IV over India VIX (term structure), IV over 10-day Parkinson (implied vs realised), overnight IV repricing, ATR14 vs implied daily sd -> intraday long-straddle return | round18 V3, V4, V7, R1 vs Y1 | Gate S passes in the spec's own test (rho -0.08 to -0.13 IS, -0.21 to -0.27 OOS) and **is a level artefact**: within-period / within-dte demeaning cuts it to -0.03..-0.15, partial correlation controlling ln IV, ln VIX and the gap is -0.02..-0.05 (not significant). Do not re-run these as separate ideas |
| ATR(5)/ATR(20) (range compression) -> overnight ATM straddle | round18 R5 vs Y2 | **the only robust own-price factor**: rho +0.147 IS, +0.139 OOS, same in both IS halves, unchanged by within-period demeaning (+0.145 / +0.146), partial controls (+0.153 / +0.175) and a 5-minute entry delay; low-R5 tercile short earns +Rs 340 IS / +842 OOS a night frictionless (naked ATM straddle), positive every year 2022-2026. **Does not survive costs inside Rs 1 lakh** (round 19) |
| |S&P 500 previous-session return| -> overnight straddle | round18 G4 vs Y2 | robust in sign (rho -0.09 IS, -0.11 OOS) but small; adds nothing to R5 in the models (M2 worse than M1 OOS) |
| Prior-day range / ATR, gap in ATR units, gap in implied sd, opening range / ATR, ATR trend (except R5), VIX percentile and change, skew level and change, Asia open gap (abs and signed), global shock index (USD/INR, WTI, Brent, DXY, US 10y), 09:20 breadth extremity and constituent dispersion | round18 (the other 30 of 37 tests) | fail: no BH q < 0.10 with a consistent OOS sign, or fail Gate E (spread below round-trip cost). Closest: 09:20 breadth extremity (|share of 50 stocks up - 0.5|) -> intraday straddle, rho +0.09 / +0.08 IS / OOS, q 0.085, OOS one-sided p 0.069, spread +793 / +433 Rs; near miss, not promoted |
| GIFT Nifty, US futures at 09:15 IST, intraday Asia / Europe | round18 data check | **no data** here (Yahoo 404 for GIFT symbols, futures intraday only ~60 days); proxy = the 09:15 gap in ATR and implied-sd units (fails) |
| Walk-forward ridge, gradient-boosted trees, 3-regime k-means, R5 and R5+G4 rules on the 18 round 18 factors -> sell an iron fly overnight or intraday, wings 100 / 200 / 400 / 800 | round19 (32 model series + baselines) | fail: OOS net -0.2 to -3.2 %/mo in every model series, SPA_c p 1.00; wings 100 / 200 give the straddle edge back (frictionless fly mean +Rs 16 / +57 against about Rs 500 of friction); wings 400 / 800 keep the edge only on the R5 rule (+Rs 230 / +355 a night frictionless, +1.1 %/mo) and lose it to costs, with single-night losses of Rs 6k-25k |
| Naked ATM short straddle on the R5 rule (reference, needs Rs 1.87 lakh margin) | round19 reference | IS-WF +Rs 54 a night at spec costs, OOS +Rs 566 (not clean for R5), worst night -Rs 10k: not a Rs 1 lakh strategy |


## Added in rounds 20 and 21 (margin cap removed: % of real margin; see LEADERBOARD "Round 20" and "Round 21")
| Family | Where tested | Verdict |
|---|---|---|
| R5 range-compression overnight seller, unhedged (naked ATM straddle, strangles +-100 / 200 / 300) | round20 A | provisional Tier 2: OOS +0.9 to +1.5 %/mo of margin (t 2.5-2.8), WF-IS +0.3, worst night -3.5 to -5.4 %, mostly 2025-26; about 0.8 %/mo at limit-respecting capital |
| Same with far wings +-500 / 800 / 1200 as tail control | round20 A | fail: frictionless edge kept 66-93 % but net Rs 152-215 against Rs 563 naked; worst night -10 to -13 % of the smaller margin; no quotes for +-800 / +-1200 before 2024-10 |
| Selection bias check on R5 (Bonferroni among IS-only candidates, re-selection at 2023-12-31 and 2024-12-31) | round20 A-bias | R5 is selected without OOS; p 0.04 after x8; the size of the OOS lift is regime, not selection |
| Calm-morning seller unhedged (naked straddle / strangles +-100 / 200, 4-leg flies at real margin, 2 % stop) | round20 B (30 cells) | fail: Gate F fails in all 15 pairs, IS negative, OOS about zero; closed hedged or not |
| Expiry-day 09:20 / 12:30 sellers unhedged with a 2 % stop | round20 B (12 cells) | 2 cells Tier 2 on paper (09:20 strangle +-100 / +-200), IS t 0.16 / 1.03, negative 2022-23, lost on the 4 fresh expiries: regime-dated, watch item |
| 15:16 expiry condor and unhedged variants held to the official close | round20 C | condor1 replication post-CAS +Rs 268 (n 19, t 0.71); unhedged straddle +Rs 108 a weekly expiry on Rs 2.4 lakh: closed |
| 1-minute RV compression (F1), jump ratio, signed jump variation, overnight variance share (F4), recent gap vs implied overnight move (F5), 20-session momentum, distance from 50-session mean, down streak, monthly-expiry week, turn of month, US VIX change, S&P range compression, put/call OI | round21 part 1 (60 tests) | 3 pass the IS gate (F4-Y2, F1-Y2 = R5 again, F5-Y1), 1 passes both gates (F4-Y2, partial after R5 -0.16 IS / -0.10 OOS, weak second IS half); family-wise check p 0.43; the rest fail |
| Ridge, trees, k-means regime, Gaussian-mixture regime, R5 AND F4, z(R5) - z(F4) on 32 factors, overnight naked straddle and strangle +-200 | round21 part 2 | nothing adds information beyond R5 (paired t < 1 for the regime and combination models); ridge / trees +2.6-3.2 %/mo OOS with negative WF-IS and losses in 2023-24 (regime learning); k-means strangle +-200 best risk profile (+1.45 %/mo, worst night -1.26 %), dirty OOS |
Pattern after round 21: the only own-price premium that survives unhedged and with a clean statistical gate is range compression on the overnight straddle; its size is 0.3-1.5 %/month of margin, well below the 3-5 % target, and it is concentrated in 2025-26. Next step is forward evidence (paper trade, real bid/ask), not more factors.
