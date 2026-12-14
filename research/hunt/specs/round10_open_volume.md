# round10_open_volume (trader specialist): does heavy first-hour volume in Nifty's stocks mean a bigger move for the rest of the day?

## Why this is new
No earlier round used traded volume as a signal (option volume and OI were used in round5_option_flow and PCR specs;
those are option-market positioning). Closest past ideas: round8_sector_dispersion (morning price dispersion -> afternoon
vol), round7_vol_managed and round8_us_vol_spill (price-based vol). This spec's signal is **participation**: how many
shares changed hands in the first hour against each stock's own 20-day norm, with the first hour's price range held
fixed in the regression, so it cannot pass on plain volatility clustering.
Overlap: the risk specialist's round10_volume_reversal (pushed the same day) also uses Nifty 50 turnover, for the
direction of the next move. This spec's core is the size of the move (straddle / iron fly), not its direction; its
reversal arm is a report arm and should be read together with round10_volume_reversal, not counted as a second test.

## Sources
- StoicTrader, "Initial Balance Studies - I" (Medium), Nifty futures, ~4,000 days from 2010: when initial-balance volume
  was > 1.75 x its 30-day average, the average rest-of-session move was 0.71 % (94 cases) vs 0.43 % otherwise (154).
  One trader's study; whether "return" there is absolute is not stated clearly. https://medium.com/@StoicTrader/initial-balance-studies-i-2ef3213121f0
- edgeful, "market open volume report" (YM futures, 3 months 2025): first-15-minute volume correlates 0.76 with the rest
  of the day's volume; high-volume opens are described as cleaner trends (qualitative). https://www.edgeful.com/blog/posts/predict-trading-day-market-open-volume-report
- Mesfin, arXiv 2605.11423 (MNQ futures 2021-25, 5-minute): days flagged by high first-bar relative volume with a gap and
  a strong first 30 minutes reverse from their intraday peak 77.6 % of the time, but no stable directional strategy
  (best t 1.46, 2024 +40.7 vs 2025 -42.5 points). Used here as the reversal report arm. https://arxiv.org/abs/2605.11423
"Relative volume" (RVOL) at the open is a standard day-trader filter for "stocks in play"; nobody shows it on the Nifty
index with options costs.

## Data
- Nifty 1-min `data/r13/idx_min.parquet`; India VIX 1-min (`--vix` as in round10_cpr_width).
- Stocks: Kaggle `shreyashautomation/nifty50-1min-data` (all Nifty 50, `<SYM>-EQ_1min.csv`, timestamp, open, high, low,
  close, volume; 2021-06-21 .. 2026-06-19). Today's members for the whole window (small survivorship tilt; the median
  across ~50 stocks is robust to one stock). Check first that volume is not all zero.
- So Part A IS is 2021-07..2024-12 (about 850 days) and OOS 2025-01..2026-06-19.

## Part A: index gate
```
python3 research/hunt/round10_trader.py rvol --vix "data/_dl/deb/INDIA VIX_minute.csv" --vix data/upstox/index/VIX_1min.parquet --stocks data/_dl/stocks
```
rvol = median over stocks (>= 40 priced) of first-hour volume (09:15-10:14) / its own mean over the previous 20 days
(>= 15 days); turnover ratio reported too. Target y = |ln(P15:15 / P10:15)| / VIX-implied move for 10:15-15:15 (VIX at
10:15); rg = rest-of-day range / implied. Controls: first-hour range / implied first-hour move, |gap|.
**Pass (vol):** high quintile minus middle three y >= +0.10 with t >= 2.5 IS, same sign OOS, and OLS y on (ln rvol,
ln first-hour range ratio, |gap|) with ln rvol t >= 2.5 IS. Low arm: low quintile minus middle <= -0.10, t <= -2.5,
same OOS sign, same OLS condition. **Reversal arm:** high-rvol days with |first-30-minute return| in the top in-sample
quintile, fade that move from 10:15: IS mean >= 10 bps with t >= 2.5, positive OOS, >= 5 bps above the same rule on
middle-rvol days.

## Part B: options (only for a passing arm; entry 10:15, exit 15:15, 1 lot, nearest weekly expiry)
```
python3 research/hunt/round10_trader.py grid rvol
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round10_open_volume.jsonl --out results/hunt/raw/round10_open_volume.json --with-daily
python3 research/hunt/round10_trader.py score rvol
```
high: buy the ATM straddle (stop Rs 1,500 / 2,000); low: sell an ATM iron fly, wings 150 / 200 (stop Rs 1,500);
reversal: buy the ATM option against the first-30-minute move (stop Rs 1,000 / 1,500). Cuts q20 and q10. Up to 12 cells.
Options IS is 2021-11..2024-12, OOS 2025-01..2026-06 (stock data end).

## Risk limits and pass bar (Rs 1 lakh)
One trade a day, stop 1-2 %; weekly cap -5 %. Standard bar: IS pick, OOS >= +1.5 %/month with t >= 2, worst day > -3 %,
week > -5 %, neighbours positive, SPA_c p <= 0.10 over all cells run.
