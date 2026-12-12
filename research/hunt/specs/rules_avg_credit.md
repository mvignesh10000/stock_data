# rules_avg_credit: sell the over-priced side of the settlement window

**Rule exploited.** 15:00-15:30 VWAP settlement, expiring index options stop at 15:30 (SEBI circular
HO/47/11/11(3)2025-MRD-POD2/I/23843/2026, 15-Oct-2026, paras 4.2.4, 4.9.1). Expiry-day ELM 2 % + exposure ~1.92 % on every
short lot (SEBI Oct-2024 F&O framework, effective 20-Nov-2024) means only ONE short lot fits ₹1 lakh, so the expression is a
single vertical credit spread, not a fly.

**Edge.** See rules_settle_study.md. With n of 30 window bars seen: projected settlement P = (Σ seen typical prices + remaining
bars × spot)/30; remaining sd from today's 1-minute vol: sd = σ₁·S·√(Σᵢⱼ min(dᵢ,dⱼ))/30 over future window bars. Strikes beyond
P by z·sd should be worth less than their spot-based quote.

**Rules (engine `kind: settle`, `mode: avg_credit`; NIFTY weekly expiry days only):**
- Entry: first minute in [entry_time, entry_time+5] where a spread passes the filters.
- Call side: short = first strike ≥ P + z·sd, long = short + 50. Put side mirrored. Take the side with the larger
  (market credit − model value); model = Bachelier price of the spread under Normal(P, sd).
- Filters: credit ≥ 2 pts; (width − credit) × 65 ≤ max_loss; edge ≥ min_edge (when set); engine margin ≤ ₹1,00,000.
- Exit: none; held to settlement at the window-average proxy (no slippage; ITM long pays 0.15 % STT on intrinsic, every
  ITM leg pays one brokerage). Variant for round 2: `stop: proj_cross`.
- Sizing: 1 lot (65), one trade a day. Margin about ₹70k (one short lot on expiry day).

**Sweep (72 configs in `configs/hunt/rules_settle.jsonl`, ids starting `avg`):** entry {15:05, 15:10, 15:15, 15:20} ×
z {0, 0.5, 1} × min_edge {off, 1, 3} × max_loss {₹3,250, ₹2,000}.

**Data.** Historical data tests this directly (same settlement method before 3-Aug-2026). Use `--date-to 20260731`.

**Run:**
```
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/rules_settle.jsonl \
  --date-to 20260731 --out results/hunt/rules_settle.json --with-daily
python3 research/r15/score.py results/hunt/rules_settle.json
```
**OOS protocol.** Choose on in-sample (< 2024-07-01) only: best IS %/month with IS worst day ≥ −3 % and ≥ 40 trades. Report that
config's OOS (2024-07-01 → 2026-07-31) once, with trade count, win rate, worst day, and the full table. Expect small P&L per
trade (tens of rupees to a few hundred); with ~4 expiries a month it can only add 1-3 %/month even if real.
