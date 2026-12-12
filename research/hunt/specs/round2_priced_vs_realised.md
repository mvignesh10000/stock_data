# round2_priced_vs_realised: sell when recent expiry moves came in under the straddle, buy when they beat it

## What round 1 showed
- Selling one-sided expiry-day spreads earned well in 2021-24 (risk_halffly IS +1.5 to +2.4 %/mo) and broke in 2025-26,
  while buying the trend option did the opposite (quant_expiry_trend_spread `long`). One fixed side cannot survive a
  regime change; the question is whether the regime can be read in advance.

## Hypothesis and why the edge should exist
- On expiry morning the ATM straddle is the market's price of the move to the close: for a near-normal move, a fairly priced
  ATM straddle equals E|S_T - K|, so ratio = |spot 15:15 - spot 09:20| / straddle(09:20) should average 1. When it averages
  below 1 the premium is rich (variance risk premium: India VIX above realised on 82 % of days 2008-26, Angarkhe SSRN 7733420;
  expiry-day implied/realised variance 1.37, Sharma & Mathurawale SSRN 7722539); above 1, sellers are paying.
- Volatility and its mispricing cluster: realised-minus-implied spreads persist over weeks (Goyal & Saretto, JFE 2009, show the
  realised-implied gap predicts straddle returns; vol clustering is the GARCH stylised fact). So the average ratio over the
  last N expiry days should tell, before today's open, which side is being paid.
- The threshold 1.0 comes from the pricing identity, not from fitting; 0.9 and 1.1 are reported only as robustness.

## Rules (NIFTY expiry days)
- RI = mean of ratio over the previous N expiry days, today excluded (computed before 09:20; N = 4, 8 or 13).
- RI < thr ("rich"): at 12:30, if |spot - spot 09:20| >= 0.3 straddles, sell the ATM option on the side the move protects
  (PE after an up move, CE after a down move) and buy 2 strikes further out (100 pts). MTM stop Rs 2,000. Margin ~Rs 70k.
- RI >= thr ("cheap"): at 12:30 with the same trigger, buy 1 ATM option in the move's direction, 50 % premium stop.
- Exit 15:15. One trade a day at most; the two arms never trade on the same day.
- Controls run alongside: sell on every day, buy on every day, and the swapped gate (sell cheap / buy rich).

## How to run (needs data/sim built)
```
python3 research/hunt/round2_regime.py          # configs/hunt/round2_regime.jsonl + results/hunt/round2_regime_days.json
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round2_regime.jsonl --out results/hunt/raw/round2_regime.json --with-daily
```
Join each pair "RG sell rich nN thrT" + "RG buy cheap nN thrT" into one daily series (add P&L by date) and score it.

## Out-of-sample protocol
1. The declared cell is N = 8, thr 1.0. Report it IS (to 2024-12) and OOS (2025-01 on); the gate uses only past expiry days,
   so the whole series is walk-forward by construction.
2. The gate must add value: the joined pair must beat both "sell all" and "buy all", and the swapped gate must be worse.
3. Report mean ratio per year from round2_regime_days.json: if it sits below 1 in 2021-24 and near or above 1 in 2025-26,
   that is the regime change the gate is meant to catch.
4. Pass bar as round2_trend_buy_norm.md (OOS >= +1.5 %/mo, t > 2, day >= -3 %, week >= -5 %).
