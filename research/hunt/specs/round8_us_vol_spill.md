# round8_us_vol_spill: does India's 09:20 option price fully absorb last night's US volatility shock?

## Source and why it is new
- Prasad & Bakhshi, "Role of the Global Volatility Indices in Predicting the Volatility Index of the Indian Economy",
  Risks 10(12), 223, 2022 (https://mdpi.com/2227-9091/10/12/223/htm): on 2009-09..2021-12 data, India VIX "was impacted
  most by the previous day's changes in the closing value of the US implied volatility indices"; their XGBoost model
  calls next-day India VIX up or down with 60 % accuracy (ROC AUC 61 %) on an 85-day test set. That is close-to-close, so
  most of it may already be in the 09:15 open. The tradeable question is whether India VIX and the Nifty day move keep
  reacting **after 09:20**.
- New data: FRED `VIXCLS` (CBOE VIX close). Round 7's us_cue_gap used S&P 500 *returns* to bet on the gap's direction; no
  round used a US *volatility* shock to price Indian options. vix_runs (round 6) used India VIX's own past only.

## Signal (known before 09:20)
- u(D) = ln(VIXCLS[a] / VIXCLS[b]), a = last US close date before India day D, b = the US close before a (skip if a is
  more than 4 calendar days before D). Quintile cuts of u from IS days only (q20, q80).

## Pre-check (index level, no options; `round8_quant.py spill`)
- y0 = ln(India VIX 09:20 / previous India close), y1 = ln(India VIX 15:15 / 09:20),
  q = ln(Nifty realised vol 09:20-15:15 from 1-min closes / day move implied by India VIX at 09:20).
- For y1 and q: regression on u with ln VIX(09:20) as control (Newey-West 5 lags), and Q5-minus-middle and Q1-minus-middle
  means. y0 is reported only (the expected "priced at the open" part).
- Periods: IS < 2025-01-01, split 2015-2020 (needs the debashis `INDIA VIX_minute.csv`, `--deb DIR`) and 2021-2024; OOS 2025 on.
- **Gate:** for one of y1 or q and one tail: |NW t| >= 2.5 and |tail t| >= 2.5 on IS, same sign in both IS halves (where
  present) and OOS. Stop here if nothing passes.

## Options stage (only if the gate passes)
- Unconditional engine runs, 09:20 -> 15:15, NIFTY, dte 0-4, 1 lot (configs/hunt/round8_spill_nifty.jsonl, 6 cells):
  buy ATM straddle (overall stop Rs 1,000 / 1,500), sell ATM iron fly with wings 4 or 6 strikes out (stop Rs 1,500 / 2,000).
- Filter each by bucket (Q5, Q1) x days (all, expiry, non-expiry) = 36 cells. Direction comes from the pre-check: if y1 or
  q rises with u, the straddle buy on Q5 (fly sell on Q1) is the hypothesis; the reverse otherwise. SPA_c over all 36 on IS.
- IS pick = best IS %/mo among hypothesis-direction cells with margin <= Rs 1L, IS worst day >= -3 %, week >= -5 %, >= 30 trades.

## Pass bar
- OOS >= +1.5 %/mo, t > 2, no day < -3 %, no week < -5 %, peak margin <= Rs 1 lakh, SPA_c p <= 0.10, the unconditional
  twin of the pick clearly worse (the bucket must add something). Risk: straddle debit stop 1-1.5 %, fly stop 1.5-2 %.
- Likely outcome: y0 carries the effect and y1 is flat (Indian market makers watch the US close). Then FAIL at the pre-check.

## How to run (Strategy environment)
```
python3 research/hunt/round8_quant.py fetch-vix                       # data/hunt/vixcls.csv (FRED, no key)
python3 research/hunt/round8_quant.py spill --deb <debashis dir>      # results/hunt/round8_us_vol_spill.json
# only if gate.pass:
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round8_spill_nifty.jsonl \
  --out results/hunt/raw/round8_spill.json --with-daily
python3 research/hunt/round8_quant.py spill-opt                       # results/hunt/round8_spill_options.json
```
Needs data/r13/idx_min.parquet and data/upstox/index/VIX_1min.parquet. Tested on made-up data only (a planted y1 slope of
0.6 came back as 0.57, NW t 21.8).
