# Rules specialist: handoff (rounds 1-8)

For a fresh session picking up the exchange-rules line of the strategy hunt. Results and verdicts for every round
live in results/hunt/LEADERBOARD.md; this file lists what the rules specialist built and where it stands.
Same brief every round: ₹1 lakh, 1 lot, risk 1-2%/trade, daily stop -3%, weekly -5%; pass = OOS >= 3%/month, t >= 2,
worst day >= -3%, no week < -5%, neighbours positive, SPA p <= 0.10. Research only: no orders, no pushes to main.

| Round | Specs (research/hunt/specs) | Engine support | Result |
|---|---|---|---|
| 1 | rules_* (settlement-window, expiry-day rules) | oms `settle_expiry`, STT on exercise; strategy_api/src/settle.rs; `settle-study`; algotest `hold_to_settlement` | failed |
| 2 | round2_settle_hold, round2_two_expiry, round2_1dte_fly | same | failed |
| 3 | round3_settle_nearmiss | risk_overlay.py `--from` | failed |
| 4 | round4_synthetic_lead, round4_calendar_flows | strategy_api/src/lead.rs (`kind: lead`), `lead-study`, `calendar-study` | failed: options lead the index by about 1-2 bps, too small to buy |
| 5 | round5_option_flow, round5_positioning_daily | strategy_api/src/flow.rs (`kind: flow`), `flow-study`, `pcr-study` | failed: OI flow moves the index 0.3-0.5 bps; PCR best bucket 8 bps vs 25 bps gate |
| 6 | round6_rule_regimes, round6_cross_expiry | `regime-study`, `cross-study`, research/hunt/round6_cross_configs.py | failed pre-checks: largest post-rule change +9.8 bps (t 1.73); SENSEX pin on NIFTY +4 bps (t 0.4) |
| 7 | round7_static_arb | `arb-study` | failed: all 19 cells lose; mispricings persist one minute only 0-36 % of the time (gate 50 %) |
| 8 | round8_europe_open, round8_expiry_cycle | `europe-study`, round8_europe_configs.py, round8_expiry_cycle.py | failed: vol shift t 1.87; monthly T+1 +13.1 bps (t 1.36) |
| 10 | round10_cas_auction_drift, round10_cas_expiry_freeze, round10_rebalance_close | `cas-study`, `rebal-study` | failed; only NIFTY 15:16 expiry condor held to settle positive (+₹684/trade, t 1.75, n 15, SPA p 0.062) |
| 12 | round12_cas_condor_confirm, round12_auction_impact_reversal | `cas-study` (adds `--official`, real strike spacing, post_fz/post_lv, `rev_h1`/`rev_h3`) | not run yet |

Round 10: NSE and BSE moved F&O stocks to a closing auction on 3 Aug 2026 (continuous trading stops 15:15, auction
close about 15:28-15:30, F&O trades to 15:40, settlement on the auction price). cas_auction_drift asks whether the
auction leans up and a 15:14 call spread sold at 15:29 collects it; cas_expiry_freeze asks whether the expiry-day
premium for the blind 15:15-15:29 window is too rich or too cheap (iron fly sold or bought at 15:16). Both read the
index from option prices (median K + C - P), so no official close is needed. rebalance_close asks whether the last
hour is wider on MSCI / FTSE / Sensex / Nifty rebalance days than on ordinary month-ends, and whether a 14:30 straddle
pays. **Side finding:** `strategy_api::settle` (15:00-15:30 VWAP of the printed index) is wrong for expiries from
3 Aug 2026, because the printed index freezes at 15:15; hold-to-settlement results on those days are off.

Round 8: europe_open tests whether the European cash open (12:30 IST in European summer, 13:30 in winter) moves the
NIFTY afternoon, using daylight saving as a natural experiment, and if so moves the round-3 trend buy's entry with it.
expiry_cycle tests Vipul (2005)'s dip the day before an expiry and bounce the day after, monthly and weekly.

Round 7: buy structures whose price is below their no-arbitrage floor (long guts below width, flies at a credit,
vertical spreads outside 0..width), fill at the next minute, costs and STT on exercise both ways. Fixed in round 7:
`cross-study` skips zero prices, which had made the `nifty_rv` cell NaN in round 6.

Round 6 in one line each:
- rule_regimes: split NIFTY 2021-26 at 2024-11-20 and 2025-09-01 and test whether 0/1DTE seller points or trend
  continuation changed; if yes, re-run the round-3 near-misses on post-rule data only (no new parameters).
- cross_expiry: does the SENSEX Thursday expiry pin or calm the NIFTY on a day the NIFTY does not expire?

Data: data/cache/nifty_5y.bin (NIFTY 1-min, 2021-11 to 2026-11), data/cache/sensex_upx.bin (from 2025-09).
nsearchives.nseindia.com is blocked from the cloud sessions; the Kaggle participant-OI copy ends 2023-04.
Every study is a subcommand of opt_engine (crates/cli_runner/src/main.rs lists the usage lines); each has a unit test.

Round 12: cas_condor_confirm re-tests the round 10 condor near-miss with the official close as settlement, real
100-point SENSEX strikes (the round 10 SENSEX cache is on a 50 grid, so its 1-step strikes did not exist) and a
frozen/live split; one pre-registered arm, no new parameters. auction_impact_reversal asks whether the close-window
push (15:14 to close) reverses over 1 and 3 sessions (Jegadeesh and Wu 2022, US closing auctions); index gate first.
