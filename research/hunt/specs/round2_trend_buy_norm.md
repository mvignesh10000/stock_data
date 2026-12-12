# round2_trend_buy_norm: buy the trend option on expiry day and the day before, trigger measured in straddles

## What round 1 showed
- quant_expiry_trend_spread: the ATM option BUY in the morning trend's direction was the only cell family positive in both
  halves with room to spare (IS pick long 12:30 r0.5: IS +0.71, OOS +1.66 %/mo; long 11:30 r0.2: OOS +2.79 %/mo on 57 trades),
  but the trigger was a fixed % move and it rested on few trades. Credit spreads on the same signal were about +0 to +1 %/mo.
- So on NIFTY expiry days the intraday trend effect has paid more than the variance premium in 2025-26.

## Hypothesis and why the edge should exist
- Intraday momentum: the move made by midday tends to continue to the close (Gao, Han, Li & Zhou, JFE 2018, US index;
  our NIFTY data: 09:20-12:00 move continues to 15:20 by +8.1 bp, t 4.3, every block; Sharma & Mathurawale, SSRN 7722539:
  on NIFTY expiry days the trend widens moves to settlement by 1.22x). A long ATM option turns that drift into convex P&L
  with gamma that is largest on expiry day, and its loss is capped at the premium.
- Why normalise: a 0.3 % move is a big day at India VIX 11 and a quiet one at VIX 20. Dividing the move by the 09:20 ATM
  straddle (the move the market itself priced to expiry) makes the trigger mean the same thing in every volatility regime,
  so the rule chosen on 2021-24 should transfer to 2025-26 better than a fixed %.
- More trading days: the day before expiry (dte 1: NIFTY Monday, SENSEX Wednesday) has the same intraday momentum with less
  gamma; adding it and SENSEX Thursday raises trades from ~4 to ~12-16 a month without overlapping margin.

## Rules
- Underlyings: NIFTY (lot 65), SENSEX (lot 20). Days: dte 0 and dte 1 as separate families.
- z = (spot at entry - spot 09:20) / (ATM CE + PE close at 09:20). Enter at `entry` only if |z| >= z_min.
- Buy 1 lot of the CE after an up move, PE after a down move (engine opt "TC"), strike ATM or 1 strike ITM.
- Stop: option premium falls `sl` % from entry. Exit 15:15 (dte 0) / 15:20 (dte 1). No re-entry.
- Margin = premium only (about Rs 2-6k), so Rs 1 lakh never binds. Risk per trade = premium x lot x sl %, about Rs 0.7-3.5k.

## Sweep (144 configs, research/hunt/round2_grid.py)
dte {0, 1} x entry {11:30, 12:30, 13:30} x z_min {0.3, 0.5, 0.7} x strike {ATM, ITM1} x sl {35, 60} x index {NIFTY, SENSEX}.

## How to run
```
python3 research/hunt/round2_grid.py
(cd opt_engine && cargo build --release)
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin  --batch-file configs/hunt/round2_trend_buy_nifty.jsonl  --out results/hunt/raw/round2_trend_buy_nifty.json  --with-daily
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/sensex_upx.bin --batch-file configs/hunt/round2_trend_buy_sensex.jsonl --out results/hunt/raw/round2_trend_buy_sensex.json --with-daily
```
Then score like round 1 (fit 2021-11..2024-12, test 2025-01..2026-11) and feed both files to round2_walk_forward.md.

## Out-of-sample protocol (declared before any result)
1. IS pick = the NIFTY cell with the highest t-stat of P&L per traded day on 2021-11..2024-12, among cells with >= 40 IS
   trades and IS worst day >= -3 %. Report that one cell on 2025-01..2026-11. No other cell may be promoted from OOS.
2. Plateau: the 8 neighbours of the pick (entry +-1, z_min +-1 step, same strike/sl) must have positive OOS mean; report how many do.
3. SENSEX is OOS-only (cache from 2025-09): run the NIFTY pick's exact parameters there, no tuning.
4. Report the dte 0 and dte 1 families separately and joined (they never hold positions on the same day).
5. Pass: OOS >= +1.5 %/mo, >= 40 OOS trades, t-stat > 2, worst day >= -3 %, worst week >= -5 %.
