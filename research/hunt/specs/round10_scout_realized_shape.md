# round10_scout_realized_shape (scout, round 10): does the *shape* of today's intraday variance (bad vs good volatility, jumps) say how much tomorrow will move compared with what options price?

## Sources
- Patton & Sheppard, "Good Volatility, Bad Volatility: Signed Jumps and the Persistence of Volatility" (2011 working
  paper, later REStat 2015; https://public.econ.duke.edu/~ap172/Patton_Sheppard_Realized_Semivariance_7oct11.pdf).
  SPDR and 105 stocks, 5-minute returns 1997-2008. Their findings (summarised from the paper): negative realised
  semivariance predicts future volatility much better than positive semivariance (the positive part is not significant for
  the SPDR at 1, 5 or 22 days); signed jump variation (positive minus negative semivariance) has a significantly negative
  coefficient at every horizon: "negative jumps raise future volatility, and positive jumps lower it"; the semivariance
  model explains roughly 10-20 % more of future volatility than realised variance alone.
- Amaya, Christoffersen, Jacobs & Vasquez (JFE 2015, "Does realized skewness predict the cross-section of equity
  returns?"; summary at https://alphaarchitect.com/make-24bps-a-week-trading-skewness/): weekly realised skewness from
  intraday data, low-minus-high decile 24 bps a week, t 3.65 (cross-section of stocks, gross). No index time-series result
  is reported.
- **Overlap with round10_realized_skew (risk specialist, pushed the same day):** that spec uses realised skewness and
  signed semivariance for **direction** (next return). This spec uses them only for **size** (next-day realised move over
  the implied move), which is what Patton-Sheppard actually document. No return target here, so the two do not double
  count; read them together.
- **Why this is new:** closest past ideas are round2_priced_vs_realised and pre-hunt IV/RV5 buckets (recent realised
  *level* against the price), round7_vol_managed (rv20 level filter) and round6_nr_expansion (yesterday's *range*). All of
  them use how much the index moved. This spec uses only **how** it moved (the split of variance into down/up moves,
  third moment, jump share) and controls for the level, so a pass cannot come from the closed level family.

## Data (Strategy env)
Nifty 1-min `data/r13/idx_min.parquet` 2015-01-09..2026-11-06 (2,915 days); India VIX 1-min as in round 8
(`round8_quant.py` joins debashis and Upstox); NIFTY options 2021-11..2026-11 (engine cache, sim store, features tdte).

## Signals (day D, computed from 5-minute log returns 09:20-15:25; 1-minute versions reported as a check)
- RV = sum r^2; RS- = sum r^2 1(r<0); RS+ = sum r^2 1(r>0); SJV = (RS+ - RS-) / RV (scale-free, -1..1).
- RSK = sqrt(N) sum r^3 / RV^1.5 (Amaya's realised skewness).
- JS = max(RV - BV, 0) / RV, BV = (pi/2) sum |r_i||r_{i-1}| (jump share).
- Controls (the closed family, always in the regression): ln RV(D), ln India VIX at 15:25 on D, ln VIX 09:20 on D+1.

## Target
- q(D+1) = ln(realised move 09:20-15:15 / move implied by India VIX at 09:20), exactly as `round8_quant.py` spill
  (implied = VIX/100 * sqrt(minutes / (375 * 252))). Hypothesis from Patton-Sheppard: SJV < 0 (down-heavy day) -> q up;
  JS high on an up-jump day -> q down. The weekly ATM IV at 09:20 (2021+) replaces VIX in a check run, since VIX is built
  from monthly options.

## Pre-check (no trades; `research/hunt/round10_scout.py shape`)
- 3 signals (SJV, RSK, JS) -> q = 3 tests, plus RS- / RV reported. Newey-West (5 lags) regression of target on the
  signal **plus the controls**; quintile cuts of the signal from IS days only; Q1-minus-Q5 mean of the target.
- Periods: IS < 2025-01-01 split 2015-2020 / 2021-2024; OOS 2025 on.
- **Gate:** signal NW |t| >= 2.5 on IS with controls in, tail spread |Q1-Q5| >= 0.10 (log units) with |t| >= 2.5, the same sign in both IS halves and OOS, OOS spread at least half of IS. Stop here if
  nothing passes. (For scale: round 8's us_vol_spill passed a q gate at +0.063 and still lost money as options, hence
  the larger q bar here.)

## Options stage (only a signal that passed; engine batch-sweep with `--with-daily`, then filter days by bucket)
- Next-day 09:20 -> 15:15 NIFTY, 1 lot: sell ATM iron fly, wings 4 / 6 strikes, overall stop Rs 1,500 / 2,000 on
  the low-q-forecast bucket; buy ATM straddle, stop Rs 1,000 / 1,500 on the high-q bucket. Day groups: all, tdte 0,
  tdte 1-4. 24 cells. Unconditional twins must be clearly worse.
- SPA_c over all cells; IS pick rule as in HANDOFF section 1.

## Pass bar
- OOS >= +1.5 %/mo, OOS t >= 2, no day < -3 %, no week < -5 %, peak margin <= Rs 1 lakh, SPA_c p <= 0.10, 2x-slippage
  rerun positive, SENSEX twin (2025-09 on) not losing.
- Likely outcome: SJV predicts *next-day realised* variance (that part is well documented), but India VIX already moves
  after a down-heavy day, so q (realised over implied) is flat. That is the exact question the gate asks.

## How to run (Strategy environment)
```
python3 research/hunt/round10_scout.py shape --deb <clean debashis dir>   # results/hunt/round10_scout_shape.json
# only if gate.pass:
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin \
  --batch-file configs/hunt/round10_shape_nifty.jsonl --out results/hunt/raw/round10_shape.json --with-daily
python3 research/hunt/round10_scout.py shape-opt                           # results/hunt/round10_scout_shape_options.json
```
Script and config do not exist yet; the backtest session writes them from this spec.
