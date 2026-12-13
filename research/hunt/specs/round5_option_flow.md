# round5_option_flow: does intraday option buying and writing tell us where the index goes next?

## Why this is a new source of edge
Rounds 1-4 used the index's own path, the calendar, the settlement window, implied vol and dealer gamma (OI levels).
None used option ORDER FLOW: who is buying and who is writing during the day. It is also the signal Indian retail traders
watch most (OI change, "put writers support", PCR of change in OI; sites such as NiftyTrader, Sensibull, Quantsapp show it
live), and it has never been tested here. The 1-minute cache already holds volume and OI per strike, so no new data.

## Two measures, fixed now (crates/strategy_api/src/flow.rs)
Over the last 30 minutes, on the 7 strikes ATM ± 3 steps:
- `vol`: signed option volume, a minute-bar version of the buyer-initiated volume in Pan & Poteshman (Review of Financial
  Studies 19(3), 2006). Each minute's volume is signed by the tick rule on that contract's close (price up = buyers,
  down = sellers, unchanged = last sign). flow = (signed call volume − signed put volume) / total volume, from −1 to 1.
  Positive = net call buying and/or put selling = bullish.
- `oi`: flow = (ΔOI puts − ΔOI calls) / (|ΔOI puts| + |ΔOI calls|). Positive = more new puts than calls, which the retail
  reading calls put writers supporting the market = bullish.

## Sources and counter-evidence
- Pan & Poteshman 2006: US stocks with low put-call ratios (opening buys) beat high-ratio stocks by more than 40 bps the
  next day and more than 1 % over the next week (abstract, via search). Their measure uses order data we don't have; the
  tick rule is a rough stand-in, which weakens the test.
- Chang et al. (Bayes Business School working paper): option volume predicts in the Taiwan INDEX options market.
  Search snippet only.
- Jena (2019), Economies 7(1):24, Nifty options 2001-2013, daily: volume PCR predicts Nifty returns at about 2.5 days and
  OI PCR at about 12 days; neither in the short run. No trading test, and the paper doesn't report the sign. Read via fetch.
- Against, and the most direct: Subhash S. (SSRN 7394780, Sep 2026), NIFTY 50 options Oct-2025 to Apr-2026: intraday OI
  repositioning moves WITH price breaks, but it reacts and does not predict. The in-sample trading signal faded once trades
  were grouped by day and failed on a Jan-Apr 2026 holdout. Read via fetch. This spec's `oi` arm is expected to fail on
  the same grounds; it is kept because the retail rule is used so widely that a clean "no" is useful to the user too.

## Step 1: index study (decides everything)
```
cd opt_engine && cargo build --release && cd ..
opt_engine/target/release/opt_engine flow-study --cache data/cache/nifty_5y.bin  --split 20250101 > results/hunt/round5_flow_study_nifty.json
opt_engine/target/release/opt_engine flow-study --cache data/cache/sensex_upx.bin --split 20260301 > results/hunt/round5_flow_study_sensex.json
```
Check minutes every 5 minutes from 10:00 to 14:30. `spot_bps` is the index move from the minute after the check to
+15, +30, +60 minutes and to 15:15, signed so that > 0 means the index went the way the flow pointed. t is clustered by day.
First confirm the data: `oi` cells must exist on most days. If OI in the cache doesn't change during the day (some sources
only carry end-of-day OI), report the `oi` arm as "no intraday OI in this data" and judge `vol` alone.

**Gate (Nifty, in-sample decides; out-of-sample confirms):** a cell with |f| >= 0.2, horizon h30, h60 or to 15:15,
|spot_bps| >= 8 with |t_days| >= 3 in-sample, the same sign and >= 5 bps out-of-sample, at least 1 signal a day.
Why 8 bps: an ATM round trip costs about 3.5 bps of index move at delta 0.5 (round-4 working), plus time decay over an
hour or more. The sign decides follow (> 0) or fade (< 0). If no cell passes, stop; Step 2 is not run.

## Step 2: option backtest (only if Step 1 passes)
`configs/hunt/round5_option_flow_{nifty,sensex}.jsonl`, 24 each, declared now: signal {vol, oi} × mode {follow, fade} ×
thr {0.2, 0.4} × hold {30 min, 60 min, to 15:15}. Checks every 15 minutes 10:00-14:30, buy 1 lot ATM the minute after the
signal, at most 2 trades a day, no stop. Only the configs whose signal and mode match a passing Step 1 cell are eligible.
```
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin  --batch-file configs/hunt/round5_option_flow_nifty.jsonl  --out results/hunt/raw/round5_option_flow_nifty.json --with-daily
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/sensex_upx.bin --batch-file configs/hunt/round5_option_flow_sensex.jsonl --out results/hunt/raw/round5_option_flow_sensex.json --with-daily
```
Pick: best in-sample net ₹/month among eligible Nifty configs. Report its out-of-sample result and its neighbours
(one step in thr or hold).

## Pass bar (unchanged)
Out-of-sample: >= 3 %/month on ₹1 lakh, t >= 2, worst day >= −3 %, no week below −5 %, most neighbours positive, Sensex
not losing, and the SPA test over all 48 cells p <= 0.10:
`python3 research/hunt/round3_snoop.py results/hunt/raw/round5_option_flow_nifty.json --match '^R5F nifty' --out results/hunt/round5_snoop_flow.json`
Margin is the premium only (about ₹10-15k for one Nifty ATM lot).
