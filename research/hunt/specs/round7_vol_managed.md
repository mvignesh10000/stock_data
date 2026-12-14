# round7_vol_managed: volatility timing for the 12:30 trend buy that is being paper traded

## Source and why it is new
- Moreira & Muir, "Volatility-Managed Portfolios", Journal of Finance 72(4), 2017, 1611-1644 (abstract, nber.org w22208):
  "Managed portfolios that take less risk when volatility is high produce large alphas" and "substantially increase factor
  Sharpe ratios", because "changes in factor volatilities are not offset" by higher expected returns.
- No round 1-6 spec used volatility timing (sizing by recent realised variance). The user asked on 14 Dec 2026 to paper
  trade the trend buy, so this tests one fixed, literature-given filter on it. It is a risk overlay, not a new edge: it
  cannot turn a losing trade into a winning one.

## Rules
- Base: the round-3 trend-buy pick unchanged (NIFTY expiry day, 12:30 move >= 0.5 ATM straddles from 09:20, buy the option
  2 strikes in the money in the move's direction, 40-point stop, exit 15:25), configs/hunt/round7_trend_base.jsonl.
- Weight w = c / rv20^2 (rv20 = 20-day close-to-close realised vol known at 09:20, research/sim features), c = median IS
  rv20^2 over the base's IS trade days. With 1 lot as the cap (2 lots would risk more than 2 %), the rule is: trade when
  w >= 0.5, that is rv20 <= sqrt(2) x median IS rv20; otherwise skip. No other threshold is tried.
- Control: inverse (trade only when rv20 is above the threshold).

## Pass bar
- The managed series must have a higher per-trade t than the base in both IS and OOS, and the inverse must be worse.
- OOS (2025-01 on): >= +1.5 %/month, t > 2, no day below -3 %, no week below -5 %. If the overlay helps but OOS t stays
  under 2 (likely: the base has 49 OOS trades at t 1.71), report it as "keep for the paper trade", not a pass.

## How to run
```
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round7_trend_base.jsonl \
  --out results/hunt/raw/round7_trend_base.json --with-daily
python3 research/hunt/round7_quant.py volman      # results/hunt/round7_vol_managed.json
```
Tested on made-up data only.
