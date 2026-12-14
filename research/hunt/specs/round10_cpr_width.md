# round10_cpr_width (trader specialist): does a narrow Central Pivot Range give a trending day, and a wide one a range day?

## Why this is new
Closest past idea: round6_nr_expansion (NR7/NR4, the width of yesterday's high-low range; failed, the range after NR7
was smaller). The CPR is a different number: its width is (2/3) x |yesterday's close - the midpoint of yesterday's
range|, so it measures **where yesterday closed inside its range**, not how wide the range was. A wide 300-point day
that closes in the middle has a narrow CPR. This spec tests the close-location effect with yesterday's range held fixed
(regression control), so it cannot pass by repeating NR7. No round used pivots or the CPR (grep of all 77 specs).

## Where traders use it
The CPR (pivot P = (H+L+C)/3, BC = (H+L)/2, TC = 2P - BC from yesterday's high, low and close) is one of the most used
intraday tools among Indian retail index traders; it comes from Frank Ochoa's "Secrets of a Pivot Boss".
- Groww, "Central Pivot Range": "If the CPR is narrow, we expect the market to trend." "A wide CPR usually leads to a
  range-bound or sideways market." "The best strategy to trade on wide CPR days is reversal trading." No sample or test.
  https://groww.in/blog/central-pivot-range
- 5paisa and Alice Blue guides say the same (https://www.5paisa.com/index.php/stock-market-guide/stock-share-market/what-is-cpr-in-trading,
  https://aliceblueonline.com/blog/central-pivot-range-cpr-guide); TradingView has many Nifty "narrow CPR" scanners and
  ideas (e.g. https://th.tradingview.com/script/KXzw3eSU-Francis-Narrow-CPR-Scanner/,
  https://in.tradingview.com/chart/NIFTY/Tiuso6KZ-nifty50-narrow-cpr-entry-and-exit).
- OptionsTradingIQ review of the book: "Narrow pivot ranges often precede volatile breakouts, while wide ranges may
  signal consolidation periods." https://optionstradingiq.com/book-review-of-secrets-of-a-pivot-boss/
None of these gives a tested number. The claim may just restate "narrow range -> expansion", which round 6 rejected.

## Data
`data/r13/idx_min.parquet` (Nifty 1-min 2015 on) and India VIX 1-min (`--vix "<debashis>/INDIA VIX_minute.csv" --vix data/upstox/index/VIX_1min.parquet`).

## Part A: index gate (no options, no costs)
```
python3 research/hunt/round10_trader.py cpr --vix "data/_dl/deb/INDIA VIX_minute.csv" --vix data/upstox/index/VIX_1min.parquet
```
Per day: w = CPR width in % of P; x = |C - (H+L)/2| / (H - L) (scale-free close location). Target y = |ln(P15:15 /
P09:20)| / VIX-implied move for 09:20-15:15 (VIX at 09:20); also rg = 09:20-15:15 range / implied. Quintile cuts from
2015-24. Reported for w and x, by 2015-20, 2021-24, IS 2015-24, OOS 2025-26: narrowest quintile minus middle three, widest
minus middle, OLS y on (narrow, wide, ln(yesterday's range / ATR20), ln(ATR20 / implied)), and a direction arm (narrow
days: long if today opens above the CPR, short if below; F = signed 09:20-15:15 return, bps) with the gap sign on the same
days as the control.
**Pass:** vol arms: narrow minus middle y >= +0.10 (wide: <= -0.10) with |t| >= 2.5 in IS, same sign in 2015-20,
2021-24 and OOS, and the OLS narrow (wide) coefficient of that sign with |t| >= 2.5 after the range controls. Direction
arm: IS mean F >= 10 bps, t >= 2.5, positive in both halves and OOS, and >= 5 bps above the gap control. A failing arm
writes no options configs.

## Part B: options (only for a passing arm; 09:20 entry, 15:15 exit, 1 lot, nearest weekly expiry)
```
python3 research/hunt/round10_trader.py grid cpr
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round10_cpr_width.jsonl --out results/hunt/raw/round10_cpr_width.json --with-daily
python3 research/hunt/round10_trader.py score cpr
```
narrow: buy the ATM straddle, stop Rs 1,500 / 2,000; wide: sell an ATM iron fly with wings 150 / 200 points, stop
Rs 1,500; direction: ATM debit spread 100 wide, stop Rs 1,500. Cuts q20 and q10, for w and x. Up to 20 cells.

## Risk limits and pass bar (Rs 1 lakh)
One trade a day, stop Rs 1,500-2,000 (1.5-2 %), so the 2-3 % day stop is never reached by one trade; weekly cap -5 %.
Standard bar: IS pick (>= 30 IS trades, margin <= Rs 1 lakh, IS worst day >= -3 %, week >= -5 %); OOS >= +1.5 %/month
with t >= 2, worst day > -3 %, week > -5 %, neighbours positive, SPA_c p <= 0.10 over all cells run.
