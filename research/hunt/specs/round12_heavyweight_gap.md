# round12_heavyweight_gap: when one Nifty heavyweight opens far from the index (results or news), is the rest of the day's index move priced?

## Source
- Saxo options brief, 8 Oct 2026 ("the first earnings scorecard and an index quieter than its parts",
  https://www.home.saxo/content/articles/options/the-first-earnings-scorecard-and-an-index-quieter-than-its-parts---options-brief---8-october-2026-08102026):
  in US earnings season, single-stock report moves and index implied vol can disagree; the index "may still be priced as one
  object" on a day its components do not move together. Its point is about implied correlation; the question here is the Indian
  index version.
- Background (my inference, not a cited result): the top 10 Nifty names are roughly half the index, a 4-6 % results-day move in
  one of them is a 0.3-0.6 % index move, and stocks keep moving after a results gap. Nifty weekly options price the index as a
  whole; they may not mark up the rest of the day when only one heavyweight has news.

## Why this is new
round8_heavyweight_lead used heavyweights for **direction** (do they lead the index minute by minute) and failed. round10_open_volume
used first-hour **volume** of all 50 stocks. Nothing so far has used a **single-stock idiosyncratic shock** (the stock's gap
minus the index gap) as a **volatility** signal for index options. Event crush (round 4) covered macro events only (FOMC, RBI,
budget), never company results.

## Signal (known at 09:20)
- For each of HDFCBANK, RELIANCE, ICICIBANK, INFY, BHARTIARTL, TCS, LT, ITC, SBIN, AXISBANK, KOTAKBANK (today's top weights; a
  fixed list, so earlier years may differ slightly from the actual top 11): residual gap = ln(stock 09:20 close / previous last
  close) - ln(Nifty 09:20 / previous close). Gaps beyond 20 % are dropped as splits or bonuses. Beta is taken as 1.
- s_max = largest |residual gap|; event ev25 = s_max >= 2.5 %, ev40 = s_max >= 4 %. Days need at least 8 of the 11 stocks.

## Pre-check (index level; `round12_quant.py hwgap --stocks DIR --deb DIR`)
- Target q = ln(Nifty realised vol 09:20-15:15 from 1-min closes / India VIX-implied move at 09:20), as in round 8 / round 10.
  Also reported: r_day, r_cc, r_gap differences in bps.
- Event minus other sessions (Welch t) and NW(5) regression of q on the flag with ln VIX, ln yesterday's realised vol and
  |index gap| as controls (so it is not just "big gap days are busy days").
- IS = first stock date (about 2021-07 in the Kaggle set) to 2024-12, halves split at 2023-01; OOS 2025-01 to the data end (2026-06).
- **Gate (per threshold):** |q difference| >= 0.10 with |t| >= 2.5 and |NW t| >= 2.5 on IS, same sign in both IS halves and OOS.
  Positive q = buy straddles on event days; negative = sell flies.

## Options stage (only if a threshold passes)
- Filter the round-8 engine cells (`configs/hunt/round8_spill_nifty.jsonl`, 09:20 -> 15:15, dte 0-4) to event days: straddle
  buys (stops Rs 1,000 / 1,500) if q > 0, iron fly sells (wings 4 / 6, stops Rs 1,500 / 2,000) if q < 0; x (all, expiry,
  non-expiry); the unconditional cells as controls; SPA_c on IS (`round12_quant.py opt hwgap`).
- Expect roughly 40-80 event days a year at 2.5 %, fewer at 4 %; report per-trade P&L, t, worst day, margin, SPA_c p. Same pass
  bar as always.

## How to run (Strategy environment)
```
# stock 1-min CSVs: Kaggle shreyashautomation/nifty50-1min-data (<SYM>-EQ_1min.csv), as used for round10_open_volume
python3 research/hunt/round12_quant.py hwgap --stocks <dir> --deb <clean debashis dir>   # results/hunt/round12_heavyweight_gap.json
# only if gate.pass:
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round8_spill_nifty.jsonl \
  --out results/hunt/raw/round8_spill.json --with-daily
python3 research/hunt/round12_quant.py opt hwgap      # results/hunt/round12_heavyweight_gap_options.json
```
Needs data/r13/idx_min.parquet and data/upstox/index/VIX_1min.parquet. Tested on made-up data only: a 3 % stock gap came back as
ln 1.03 exactly, and a planted q effect of +0.20 on 5 % of days came back as +0.199 (t 7.7, NW t 7.8).
