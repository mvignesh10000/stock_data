# round3_trend_delta: same expiry-day trend signal, cheaper and straighter instrument

## What round 2 showed
- round2_trend_buy_norm, NIFTY expiry day, IS-picked (12:30, move >= 0.7 straddles, ITM1, 35 % stop): IS +0.90 %/mo (69 trades),
  OOS +2.08 %/mo (42 trades), 5/5 neighbours positive OOS, worst day -2.41 %. "Buy all" in round2_priced_vs_realised (12:30,
  0.3 straddles, ATM) was also positive in both halves (+0.60 / +1.38). Failure: OOS t 1.67 < 2, SENSEX -0.82 % on 23 trades.
- Only 45-50 % of months are profitable: the P&L is lumpy, as a long-option payoff should be, so the t-stat is low per trade.

## Hypothesis
- If the edge is intraday drift (the move continues to the close), the right instrument is one whose P&L is close to linear
  in spot: a deep in-the-money option (delta near 1) on expiry day. It pays the drift with almost no time decay and a smaller
  bid-ask cost per unit of delta than ATM/ITM1, so the same signal should show a higher mean per unit of risk.
- A stop in points of premium on a deep ITM option is close to a stop in index points, which caps the loss at a known rupee
  amount (NIFTY 30 pts x 65 = Rs 1,950; SENSEX 100 pts x 20 = Rs 2,000), inside the 2 % per-trade budget.
- Holding to 15:25 instead of 15:15 gives the drift 10 more minutes; round2_settle_hold found the later exit better in 24/24
  seller pairs, mostly from saved exit cost, which also applies here.
- Falsifiable prediction: if ITM2/ITM4 do NOT beat ATM/ITM1 at equal stop risk, the round-2 profit came from gamma (big
  tail days), not drift, and deep ITM is the wrong instrument.

## Rules (signal fixed from round 2, not re-tuned)
- NIFTY (lot 65) and SENSEX (lot 20) expiry days. At 12:30, z = (spot - spot 09:20) / 09:20 ATM straddle; trade if |z| >= 0.5 or 0.7.
- Buy 1 lot of the CE after an up move, PE after a down move, strike ATM, ITM1, ITM2 or ITM4.
- Stop: 35 % of premium, or 20 / 30 / 40 premium points (SENSEX x3.3). Exit 15:15 or 15:25.
- Premium paid: ATM ~Rs 2-4k, ITM4 ~Rs 13-20k (NIFTY), all well inside Rs 1 lakh; no SPAN margin; loss per trade = stop.

## Sweep (64 configs per index, research/hunt/round3_grid.py)
z {0.5, 0.7} x depth {ATM, ITM1, ITM2, ITM4} x stop {35 %, 20, 30, 40 pts} x exit {15:15, 15:25}.

## How to run
```
python3 research/hunt/round3_grid.py
(cd opt_engine && cargo build --release)
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin  --batch-file configs/hunt/round3_trend_delta_nifty.jsonl  --out results/hunt/raw/round3_trend_delta_nifty.json  --with-daily
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/sensex_upx.bin --batch-file configs/hunt/round3_trend_delta_sensex.jsonl --out results/hunt/raw/round3_trend_delta_sensex.json --with-daily
```

## Out-of-sample protocol (declared now)
1. IS pick: highest IS t-stat (2021-11..2024-12) among NIFTY cells with >= 40 IS trades and worst day >= -3 %; report it OOS.
2. Report OOS mean per trade divided by the rupee stop, for each depth at z 0.7 / 30 pts / 15:25: the prediction is that this
   rises with depth. Report it whether or not the pick passes.
3. SENSEX: same parameters, OOS only. With ~23 trades and a per-trade Sharpe near 0.26, a true edge still shows a loss about
   11 % of the time (P = Phi(-0.26 x sqrt 23)), so SENSEX is reported, not used to veto; it vetoes only if below -1.5 %/mo.
4. Pass: OOS >= +1.5 %/mo, OOS t >= 2, worst day >= -3 %, worst week >= -5 %, and round3_snooping_test SPA p <= 0.10.
