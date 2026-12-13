# round4_dealer_gamma: sell the non-expiry iron fly only when option positioning damps the day

## Why this is new
Rounds 1-3 used price-only signals (gap, trend, VIX, realised/implied) and nearly all near-misses were one family, the 12:30
trend buy. This gate uses a different source: who holds which options, read from open interest by strike, and the hedging
flow it forces on market makers.

## Hypothesis and sources
- Baltussen, Da, Lammers & Martens, "Hedging Demand and Market Intraday Momentum", JFE 142(1), 2021, 1974-2020, 60+ futures:
  intraday momentum is "much more pronounced" on days when option dealers' net gamma is negative and not significant on
  positive-gamma days (Alpha Architect summary of Table 7). Hedgers who are long gamma sell rallies and buy dips, which damps
  the day; short-gamma hedgers chase it.
- So on days where gamma-weighted OI implies dealers are long gamma, the index should move less than the 09:20 straddle priced,
  and a short iron fly should collect more of the premium. On the other days the fly should be avoided.
- India caveat: which side dealers hold is not published; retail buys most options (SEBI F&O studies), so the textbook sign
  (calls sold to dealers, puts bought from them) may be reversed. The protocol therefore lets the IS data choose which tercile
  is "damped" and freezes it before OOS.

## Signal (research/hunt/round4_gates.py)
gex = sum_k G_k (OI_CE,k - OI_PE,k) / sum_k G_k (OI_CE,k + OI_PE,k) at 09:20, strikes within +-5 % of spot, current weekly,
G_k = Black-Scholes gamma at each strike's implied vol. Scale-free (OI grew several times over 2021-26), range -1..1.
Tercile cut points from 2021-11..2024-12 only.

## Part A: pre-check (index, no costs) - decides if Part B counts
Per tercile, IS and OOS: mean ratio = |S15:15 - S09:20| / implied intraday move, and mean continuation (bp) of the 09:20-12:30
move into 15:15. Pass: the IS-lowest-ratio tercile has mean ratio at least 0.10 below the IS-highest one, the same order holds
OOS, and continuation is weaker in that tercile in both halves (agreeing with Baltussen et al.).

## Part B: trade (fixed, no tuning)
NIFTY days with 1-3 trading days to expiry (no expiry-day ELM). 09:30 sell ATM CE + ATM PE, buy CE and PE 3 strikes out
(150 pts), exit 15:15, whole-position MTM stop Rs 2,000. 1 lot; margin mode at Rs 1 lakh x 0.95 (about Rs 70-90k, skipped if
more). Max loss per trade is the Rs 2,000 stop plus slippage (wing cap (150 - credit) x 65 bounds a gap through it).
Configs: fly on every eligible day (control) and on each gex tercile.

## How to run
```
python3 research/hunt/round4_gates.py   # results/hunt/round4_gates_precheck.json + configs/hunt/round4_gates.jsonl
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round4_gates.jsonl --out results/hunt/raw/round4_gates.json --with-daily
```

## Out-of-sample protocol
1. The traded tercile is the one with the lowest IS mean ratio in Part A (written in the precheck file before the engine run).
2. Report that tercile's fly OOS (2025-01..2026-11) against "RX fly all" and the opposite tercile. It must beat both OOS.
3. Run round3_snoop.py on the 4 fly configs (all + 3 terciles) over the full sample; SPA p <= 0.10 with the control
   (round3_snoop C) caveat noted.
4. Pass: OOS >= +1.0 %/mo on >= 40 trades, t >= 2, worst day >= -3 %, worst week >= -5 %, peak margin <= Rs 1 lakh.
