# round4_synthetic_lead: do the options move before the index, and can an option buyer use it?

## Why this is a new source of edge
Rounds 1-3 used the index's own path (trend, settlement window, credit decay). This uses a second price for the same thing:
the forward that the options quote every minute, F = K + C - P at the synthetic-ATM strike. The cash index is built from
50 (Nifty) or 30 (Sensex) last-traded prices, and some of them are stale in a given minute, while ATM weekly options trade
every second. So b = F - S moves slowly (carry, dividends) except when the options react first. The deviation
d = b - median(b over the previous 30 minutes) is that fast part, in bps of spot.

## Sources (and counter-evidence)
- Chakravarty, Gulen and Mayhew, "Informed Trading in Stock and Option Markets", Journal of Finance 59 (2004) 1235-1258:
  option markets carry part of price discovery (Hasbrouck information-share method). Abstract read via search result.
- Muravyev, "Is there price discovery in equity options?", JFE (2013): found little; option quotes mostly follow the stock.
  Counter-evidence, from the search result title and snippet only.
- de Jong and Donders (Tilburg, 1996) on intraday lead-lag among cash index, futures and call options, and Ren et al.
  (2022, PMC9107071), whose abstract says futures and options lead the spot. Search snippets only; neither is Indian data.
- Kiran Kumar (IGIDR) and Khan & Hussain: Nifty futures lead the Nifty spot intraday. Search snippets only.
None of these says an option BUYER profits. That is the catch below.

## The catch, stated before any test
If the forward leads and the index merely catches up, an option holder earns nothing: the option is priced off F, which
has already moved. A trade only pays if, after the signal, the forward itself keeps moving the same way (follow) or snaps
back (fade, i.e. the jump was quote noise). So the study measures the forward's own next move, with the index's move shown
beside it as a control. Bid-ask bounce in the signal bar is the main way this kind of test fools itself, so every
measurement and every fill starts at the minute AFTER the signal.

## Engine support (pushed with this spec)
- `opt_engine lead-study` (crates/cli_runner/src/lead_study.rs): for every minute 09:45-15:00 with a valid d, signed moves
  of F and S from m+1 to m+1+h, h = 1, 5, 15, bucketed by |d| (<1, 1-2, 2-4, 4-8, >=8 bps), by trading days to expiry
  (0, 1-2, 3+) and by sample. t-stats are clustered by day.
- Strategy kind `lead` (crates/strategy_api/src/lead.rs): buys one option the minute after |d| >= `thr_bps`; `follow` buys
  a call when d > 0 and a put when d < 0, `fade` the reverse. Exits after `hold` minutes or EOD. Premium-only margin.
- Tests: `cargo test` (deviation uses only past minutes; follow enters the minute after a forward jump; study sign check).

## Costs that any signal must clear
A Nifty ATM round trip is about ₹150 in charges plus 0.5 % slippage each way in the engine. At delta 0.5, a 1 bp move of F
(about 2.6 Nifty points) is worth about 1.3 option points, about ₹85 a lot. So break-even is roughly 3.5 bps of forward move
per trade, and 3 %/month on ₹1 lakh at 2 trades a day needs about 5 bps. Sensex: same logic with lot 20.

## Step 1: study (in-sample only decides)
```
cd opt_engine && cargo build --release && cd ..
opt_engine/target/release/opt_engine lead-study --cache data/cache/nifty_5y.bin  --split 20250101 > results/hunt/round4_lead_study_nifty.json
opt_engine/target/release/opt_engine lead-study --cache data/cache/sensex_upx.bin --split 20260301 > results/hunt/round4_lead_study_sensex.json
```
(Sensex has data from 2025-09 only, so its split is 2026-03-01.)
**Gate (in-sample, Nifty):** some cell with |d| >= 2 bps has |fwd_bps| >= 3.5 at h = 1, 5 or 15, with |t_days| >= 3 and at
least 0.5 signals a day. The sign picks follow (>0) or fade (<0). Also report `spot_bps` for the same cells: a large
`spot_bps` with `fwd_bps` near zero means "the index catches up", which is the untradable case.
If no cell passes, stop here and record "no tradable lead"; do not run Step 2.

## Step 2: fixed grid (only if Step 1 passes)
`configs/hunt/round4_synthetic_lead_nifty.jsonl` and `_sensex.jsonl`, 36 configs each, declared now:
mode {follow, fade} x thr_bps {3, 5, 8} x hold {1, 5, 15} x days {all, expiry day only}; ATM, 1 lot, max 2 trades a day,
10-minute cooldown, no stop, signals 09:45-15:00, |d| above 40 bps ignored as bad prints.
```
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin  --batch-file configs/hunt/round4_synthetic_lead_nifty.jsonl  --out results/hunt/raw/round4_synthetic_lead_nifty.json --with-daily
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/sensex_upx.bin --batch-file configs/hunt/round4_synthetic_lead_sensex.jsonl --out results/hunt/raw/round4_synthetic_lead_sensex.json --with-daily
```
**Pick rule:** the in-sample (Nifty, before 2025-01-01) config with the highest net ₹/month among those whose mode matches
the Step 1 sign. Report its out-of-sample numbers and those of every config one step away in thr or hold.

## Pass bar (same as every round)
Out-of-sample on Nifty: >= 3 %/month on ₹1 lakh, t >= 2, worst day >= -3 %, no week below -5 %, and >= 4 of its neighbours
positive. Sensex, same config, must not lose. Then the family SPA test, all 72 cells:
`python3 research/hunt/round3_snoop.py results/hunt/raw/round4_synthetic_lead_nifty.json --match '^R4L nifty' --out results/hunt/round4_snoop_lead.json`
p <= 0.10 needed. Anything less is recorded as a miss, not lifted.

## What would make me drop it early
`fwd_bps` that only shows at h = 1 and |d| >= 8 (bounce-sized moves on rare minutes), or a sign that flips between the
in-sample and out-of-sample halves.
