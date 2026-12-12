# risk_halffly_pick: choose the spread side each expiry day from 09:20 information

**Base strategy:** risk_halffly (one-sided expiry-day credit spread, fits ₹1L).

**The change and why.** A half fly gives up the other side's credit. If a rule known at 09:20 picks the side that tends to
stay out of the money, the half keeps more than half the fly's P&L with the same ₹73-80k margin and ≤ −₹2.5k day.
Prior rounds found that filters (gap, VIX, IV, opening range) did not help the *fly* out of sample (EXPERIMENT_LOG round 10);
side selection is a different question, so it is tested here with four pre-declared rules and no tuning.

**Rules (NIFTY expiry day, 1 lot):**
- Signal at 09:20 from `data/sim/features.parquet` (values known at 09:20):
  - gaptrend: gap_pct ≥ +0.10 → sell the ATM put spread; ≤ −0.10 → sell the ATM call spread; otherwise no trade.
  - gapfade: the opposite side.
  - prevtrend / prevfade: same with prev_ret_pct (previous day's open → close) instead of the gap.
- Optional skip: no trade when VIX at 09:15 < 12 (thin premium; the threshold from round 9, not re-tuned).
- Trade: sell 1 lot ATM, buy the wing (₹3 premium / 100 / 200 points), leg SL 50 %, overall SL ₹2,500, exit 15:15.

**Sizing / margin:** 1 lot, ₹73-80k (as risk_halffly).

**Parameters to sweep (60 configs, 30 pairs):** rule {gaptrend, gapfade, prevtrend, prevfade} × VIX skip {none, 12} × wing {prem3, w100, w200}.
Each pair is two engine configs ("PK … put" on up-signal dates, "PK … call" on down-signal dates, via `allowed_dates`); risk_overlay.py joins them.

**Run:**
```
python3 research/sim/features.py        # only if data/sim/features.parquet is missing
python3 research/hunt/risk_grid.py      # writes configs/hunt/risk_halffly_pick.jsonl
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/risk_halffly_pick.jsonl --out results/hunt/risk_halffly_pick.json --with-daily
python3 research/hunt/risk_overlay.py results/hunt/risk_halffly.json results/hunt/risk_halffly_pick.json --kill 4000
```

**Out-of-sample protocol:** a rule counts only if it beats the better fixed side (put-only or call-only from risk_halffly, same wing) both in sample and out of sample (split 2024-07-01). Report all 24 joined series; no picking on OOS.
