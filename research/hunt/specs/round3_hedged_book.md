# round3_hedged_book: pair the short call spread with the expiry-day trend buy

Owner: risk specialist, round 3. Research only. Run together with round3_capped_spread.md.

## Why
Round 2 left two half-results on the same Nifty expiry day:
- the short spread: positive but thin (bootstrap P 0.146), and its bad days are sharp rallies (short call side);
- the quant specialist's trend buy (R2B nifty d0 t1230 z0.7 itm1 sl35): +2.08 %/mo OOS, 5/5 neighbours positive and
  premium-only margin, but t 1.67, 11/23 profitable months and a 19.8 % drawdown.
The trend buy goes long the ITM1 call when Nifty has risen at least 0.7 x the 09:20 ATM straddle by 12:30. That is exactly
the day the short call spread is losing. On down or quiet days the spread keeps its decay and the buy either buys the
put (down days, both win) or stays out. If the two P&Ls are uncorrelated or negatively correlated, the book's t-stat and
worst day improve even though neither part changes. That's a risk-side lift: no new edge needed, only less variance.

## Rules (one account, Nifty Tuesday; Sensex Thursday as the held-out copy)
- Part 1 `@spread`: the capped spread from round3_capped_spread.md at 09:20: sell ATM CE (or PE), buy the k1 or k2 wing,
  leg stop 30 %, overall stop Rs 1,000 or 1,500, exit 15:15 or settle.
- Part 2 `@buy`: R2B nifty d0 t1230 z0.7 itm1 sl35 unchanged (entry 12:30 if |move since 09:20| >= 0.7 x straddle, buy
  ITM1 option in the direction of the move, 35 % stop, exit 15:15). Sensex uses its own R2B sensex config, same params.
- Margin: spread ~Rs 70-76k plus the ITM1 premium (~Rs 5-7k Nifty), summed without any hedge credit, so <= ~Rs 85k.
- Account guard for the app (not in the backtest): if the spread part has already lost Rs 1,500 or more by 12:30, skip
  the buy. The engine can't see across parts, so the backtest scores the book without the guard, which is the harsher
  case for the day limit.

## Grid (configs/hunt/round3_risk_book_{nifty,sensex}.jsonl, 16 books each, 32 configs)
side {call, put} x wing {k1, k2} x sl {1000, 1500} x exit {15:15, settle}, each as "JN B3 ... @spread" + "JN B3 ... @buy".
research/hunt/risk_overlay.py sums the parts per day into "JN B3 ..." and now also reports, for each book, the
correlation of the two parts on days both traded and the OOS t-stat of the book's traded days.

## Pass bar (fixed now; OOS = 2025-01-01 onwards)
All of: book OOS >= +2.0 %/mo; OOS t-stat >= 2.0; parts' correlation on days both traded <= 0; fits all limits; the call
book beats the trend buy alone on t-stat; the Sensex call book is positive on 2025-09..2026-11. The call side is the
pre-declared Nifty book (walk-forward picked call in 15/15 folds); the put books are reported for comparison only.

## How to run (after round3_capped_spread's setup)
```
$E batch-sweep --cache data/cache/nifty_5y.bin   --batch-file configs/hunt/round3_risk_book_nifty.jsonl  --out $R/round3_risk_book_nifty.json  --with-daily
$E batch-sweep --cache data/cache/sensex_upx.bin --batch-file configs/hunt/round3_risk_book_sensex.jsonl --out $R/round3_risk_book_sensex.json --with-daily
python3 research/hunt/risk_overlay.py $R/round3_risk_book_nifty.json $R/round3_risk_book_sensex.json --split 20250101 --out results/hunt/round3_risk_book.json
```
