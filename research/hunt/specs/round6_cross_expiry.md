# round6_cross_expiry: does the SENSEX Thursday expiry move or calm the NIFTY on a day the NIFTY does not expire?

Owner: rules specialist. Status: spec + engine support (`opt_engine cross-study`) + config generator, not yet run.

## Why this is a new source of edge
Since 1-Sep-2025 NIFTY options expire on Tuesday and SENSEX options on Thursday. On Thursday afternoons the SENSEX
0DTE book is hedged and unwound while the NIFTY is an ordinary 2-day-to-expiry index. NIFTY and SENSEX hold mostly the
same large stocks, and dealers hedge both with the same stocks and futures (my inference, not a cited fact). If SENSEX
expiry hedging pulls those stocks toward the SENSEX's big-OI strike, or damps their moves, the NIFTY should show it
too, and NIFTY options are not priced for an expiry that is not theirs.

Every earlier round looked at each index on its own expiry (round2_two_expiry ran spreads on both expiries
separately; round3 settle and pin specs used the index's own OI). No spec has tested one index's expiry on the other.

Sources: Ni, Pearson & Poteshman (2005, Journal of Financial Economics), stock prices cluster at option strikes on
expiry because of hedge rebalancing; Golez & Jackwerth (2012, Journal of Financial Economics), pinning in S&P 500
futures options on expiry. Both are about the expiring market itself; the spillover to a second index is untested.
Counter-evidence: our own round-3 pin/settle specs and round-5 OI flow found tiny or no own-index pin effect, which
makes a second-hand effect less likely.

## Step 1: study (decides everything)
```
opt_engine cross-study --cache data/cache/nifty_5y.bin --sensex-cache data/cache/sensex_upx.bin \
  --date-from 20250901 --split 20260501 --pin-bps 15 --dates-out results/hunt/round6_cross_dates.json \
  > results/hunt/round6_cross_study.json
```
Only dates in both caches (SENSEX cache starts 2025-09, about 15 months, about 60 SENSEX expiry Thursdays). NIFTY
expiry days are dropped. Cells (crates/cli_runner/src/cross_study.rs), each split all / in_sample / out_of_sample and
`sensex_expiry` vs `other` with a Welch t:
- `nifty_short_straddle`: NIFTY ATM straddle sold 13:00, valued 15:15, seller points in bps of spot;
- `nifty_rv`: NIFTY realised volatility 13:00-15:29 in bps;
- `pin_pull`: when the SENSEX's largest-OI strike at 14:00 (within 8 strikes) is >= 15 bps away, the NIFTY move
  14:00 -> 15:15 signed toward it.

Gates (in-sample, before looking at out-of-sample):
- Pin arm goes on if `in_sample/pin_pull` sensex_expiry mean >= 10 bps with t >= 2 and its out-of-sample mean > 0.
- Calm arm goes on if `in_sample/nifty_short_straddle` expiry_minus_other diff >= 5 bps with t >= 2 and the
  out-of-sample diff > 0.
If neither passes, stop and log it.

## Step 2: option backtest (only for an arm that passed)
```
python3 research/hunt/round6_cross_configs.py results/hunt/round6_cross_dates.json configs/hunt/round6_cross_expiry_nifty.jsonl
opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round6_cross_expiry_nifty.jsonl \
  --date-from 20250901 --out results/hunt/round6_cross_expiry.json --with-daily
python3 research/hunt/round3_snoop.py results/hunt/round6_cross_expiry.json --match 'R6X' --out results/hunt/round6_cross_spa.json
```
Six declared configs, 1 NIFTY lot (65):
- Pin arm, 4 portfolios `R6X nifty pin {atm0|itm1} sl{30|40}`: buy a CE at 14:01 on "up" dates (SENSEX pin above),
  a PE on "down" dates; exit 15:15; stop 30% or 40% of premium. Premium about ₹5-10k, so a stop is about ₹2-4k
  (2-4% of ₹1 lakh; the 30% stop is the one inside the 2% rule at ATM).
- Calm arm, 2 configs `R6X nifty calmfly w{2|4}`: sell ATM CE and PE at 13:00, buy wings 2 or 4 strikes out, exit
  15:15, all SENSEX-expiry dates. Non-expiry-day iron fly margin was about ₹78-86k in round 3, inside ₹1 lakh.
IS = before 2026-05-01, OOS = from 2026-05-01.

## Limits and pass bar (unchanged)
₹1 lakh, margin within ₹1 lakh, risk per trade 1-2%, daily stop -3%, weekly -5%. Pass: OOS >= 3%/month, t >= 2,
worst day >= -3%, no week below -5%, neighbours positive, SPA p <= 0.10. With about 25 OOS Thursdays, t >= 2 needs a
large, steady effect; a pass on so few days should go to paper trading before money.
