# round8_sector_dispersion: morning sector dispersion and breadth as signals for the Nifty afternoon

## Source and why it is new
- Stivers, "Firm-level return dispersion and the future volatility of aggregate stock market returns", Journal of
  Financial Markets 6(3), 2003, 389-411 (https://ideas.repec.org/a/eee/finmar/v6y2003i3p389-411.html): as the title says,
  cross-sectional return dispersion carries information about future market volatility (my summary from memory; the
  abstract is not on that page). Here the cross-section is 8-12 NSE sector indices and the horizon is the same afternoon.
- New data: NSE sector indices at 1 minute from the Upstox v3 historical-candle API (`NSE_INDEX|Nifty Bank`, `Nifty Fin
  Service`, `Nifty IT`, FMCG, Auto, Metal, Pharma, Energy, Realty, PSU Bank, Media, Infra), 2022 on. No round used anything
  but Nifty, Sensex and India VIX.
- Second arm, breadth: classic chart readers want a move "confirmed" by most sectors. It is tested as a filter on the
  12:30 trend buy near miss (rounds 2-3), the way round 7's vol_managed was.

## Signals at 12:30 (minute 194), from 09:20 (minute 4)
- D = cross-sector standard deviation of log returns 09:20 -> 12:30 (needs >= 6 sectors that day).
- B = share of sectors whose 09:20 -> 12:30 return has the same sign as Nifty's. Tercile cuts of D and B from IS only.

## Pre-check (`round8_quant.py disp`; IS 2022-01..2024-12, OOS 2025 on)
- Vol arm: ln RV(12:30-15:15) on ln D with controls ln RV(09:20-12:30), ln India VIX(12:30), |Nifty return 09:20-12:30|,
  Newey-West 5 lags. **Gate:** NW t on ln D >= 2.5 IS and >= 1 OOS (same sign), R^2 higher with D than without.
- Breadth arm: continuation = sign(Nifty 09:20-12:30) x Nifty return 12:30-15:15 in bps; high-B minus low-B tercile.
  **Gate:** >= +5 bps with t >= 2.5 IS and positive OOS. Also reported for tdte 0-1 days only.

## Options stage (per arm, only if its gate passes)
- Vol arm: unconditional engine runs 12:30 -> 15:15, dte 0-1 (configs/hunt/round8_disp_nifty.jsonl): buy ATM straddle
  (stop Rs 1,000 / 1,500), sell ATM iron fly wings 4 or 6 (stop Rs 1,500 / 2,000). Buckets: D high (straddle buy is the
  hypothesis) and D low (fly sell), each on tdte 0 and tdte 1 = 24 cells, SPA_c on IS.
- Breadth arm: filter the round-7 trend base (configs/hunt/round7_trend_base.jsonl -> results/hunt/raw/round7_trend_base.json)
  to high-B and not-low-B days; low-B is the control.

## Pass bar
- Vol arm: standard (OOS >= +1.5 %/mo, t > 2, day >= -3 %, week >= -5 %, margin <= Rs 1L, SPA_c p <= 0.10).
- Breadth arm: the filtered trend buy must beat the base's per-trade t in IS and OOS and the low-B control must be worse;
  with about 49 OOS base trades it will most likely be "keep for the paper trade", not a pass.
- Caveat: B takes few values (8-12 sectors), so tercile cuts tie; the script uses >= / <= on the IS cuts.

## How to run (Strategy environment)
```
python3 research/hunt/round8_quant.py fetch-sectors     # data/upstox/index/SECT_*_1min.parquet; stops on 401 (needs a read token then)
python3 research/hunt/round8_quant.py disp              # results/hunt/round8_sector_dispersion.json
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round8_disp_nifty.jsonl \
  --out results/hunt/raw/round8_disp.json --with-daily
python3 research/hunt/round8_quant.py disp-opt          # results/hunt/round8_disp_options.json
```
Needs data/r13/idx_min.parquet, VIX_1min.parquet and data/sim (for tdte). Fetching is read-only market data; no orders.
Tested on made-up data only (a planted dispersion effect gave NW t 20).
