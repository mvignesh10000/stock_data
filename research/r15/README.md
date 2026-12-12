# Round 15 (2026-12-12): narrow spreads for ₹1 lakh
Goal: find structures that fit ₹1,00,000 capital with risk limits of a 3% daily stop and a 5% weekly stop.
Setup: restore data as in the r13 README (needs `data/sim` and `data/simzen`, and the 5-year cache below).

| File | What |
|---|---|
| score.py | Scores daily series against a capital: return/month, worst day/week, stop breaches, drawdown, margin, `fits` |
| narrow.py | S1/S2: overnight trend put or call spreads (Strategy M signal with d5 filter, no expiry days), widths 50/100/150, min credit 0/20 |
| ../../configs/r15/grid.jsonl | S3 expiry-day iron flies with narrow wings, S4 ORB debit spreads (Nifty proxy), for the Rust engine |

Run:
```
python3 research/r15/narrow.py                      # writes results/r15/narrow.json and prints the scorecard
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin \
  --batch-file configs/r15/grid.jsonl --out results/r15/grid.json --with-daily
python3 research/r15/score.py results/r15/grid.json  # add --capital N to score another capital
```
`mom.py` gained `width` (spread width in points) and `min_credit` (skip when the net credit is under it) for `struct="ps"`.
