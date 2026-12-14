# round10_us_holiday_gap: are Nifty options overpriced on sessions after a US market holiday (no US news overnight)?

## Source
- French & Roll, "Stock return variances: The arrival of information and the reaction of traders", Journal of Financial
  Economics 17(1), 1986 (my summary from memory, not re-read for this spec): return variance per hour is far lower when the
  exchange is shut than when it trades, and most of the difference comes from information arriving through trading itself.
- Applied here to a foreign close: on a US market holiday (MLK, Presidents, Memorial, Juneteenth, July 4, Labor Day,
  Thanksgiving...) there is no US session between two Indian sessions, so the usual overnight batch of global price news is
  missing. If Indian option prices at 09:20 do not mark this down, the day's realised move should come in below the price.

## Why this is new
Closest past ideas: round7_us_cue_gap and round8_us_vol_spill used the *content* of the US session (S&P return, VIX change)
and quant_nontrading_fly / round4_flow_calendar used *Indian* holidays (time decay, pre-holiday drift). This spec uses the
*absence* of a foreign session while India trades: a quiet-information day, 9-10 a year, that no round tagged.

## Signal (known before the open)
- nocue(D) = the weekday before Indian session D is not a US trading day. US trading days = dates with a value in FRED
  VIXCLS (`data/hunt/vixcls.csv`, `round8_quant.py fetch-vix`). Also reported: sessions on the US holiday itself.

## Pre-check (index level, 2015 on with `--deb`; `round10_quant.py usholiday`)
- q = ln(Nifty realised vol 09:20-15:15 from 1-min closes / the move implied by India VIX at 09:20) (as in round8_us_vol_spill);
  also |r_gap| in bps and ln realised vol. nocue minus other sessions (Welch t) and NW regression of q on nocue with ln VIX and
  weekday dummies.
- **Gate:** q difference <= -0.10 (realised at least ~10 % below the price, relative to normal days) with t <= -2.5 and
  NW t <= -2.5 on IS (to 2024-12), negative in 2015-20, 2021-24 and OOS. About 90 nocue sessions in 2015-2024, so only a
  large effect can pass.

## Options stage (only if the gate passes)
- The round-8 cells (`configs/hunt/round8_spill_nifty.jsonl`, 09:20 -> 15:15, dte 0-4): ATM iron fly sells, wings 4 / 6,
  stops Rs 1,500 / 2,000 (the hypothesis), ATM straddle buys as the control; on nocue sessions x (all, expiry, non-expiry) = 18
  cells, SPA_c on IS (`round10_quant.py opt usholiday`).
- Pass bar: OOS >= +1.5 %/mo of the account would need far more than 9-10 trades a year, so a pass here can only be an
  add-on. Report per-trade P&L, t, worst day (>= -3 %), margin (<= Rs 1 lakh) and SPA_c p (<= 0.10).

## How to run (Strategy environment)
```
python3 research/hunt/round8_quant.py fetch-vix              # if data/hunt/vixcls.csv is missing
python3 research/hunt/round10_quant.py usholiday --deb <debashis dir>    # results/hunt/round10_us_holiday_gap.json
# only if gate.pass:
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round8_spill_nifty.jsonl \
  --out results/hunt/raw/round8_spill.json --with-daily
python3 research/hunt/round10_quant.py opt usholiday         # results/hunt/round10_usholiday_options.json
```
Needs data/r13/idx_min.parquet and data/upstox/index/VIX_1min.parquet. Tested on made-up data only (a planted 30 % lower
realised vol on nocue days came back as q -0.357 = ln 0.7).
