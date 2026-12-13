# round5_time_of_day: which part of the trading day pays option buyers, and which pays sellers

## Why this is a new source
Rounds 1-4 fixed the clock (09:20 or 12:30 entry, 15:15 exit) and varied the signal. None asked whether the premium itself
is earned unevenly through the day. Two studies say it is:
- Bhat, Pandey & Nageswara Rao, "The asymmetry in day and night option returns: Evidence from an emerging market",
  Journal of Futures Markets 44(8), 2024 (NIFTY options 2017-20): "Positive and significant overnight option returns are
  accompanied by negative intraday returns"; the variance premium sellers earn is "mainly a reward for overnight risk";
  short calls and short puts pay differently before and after noon. (Read from the vLex abstract page; no coefficients there.)
  If true, intraday selling has no premium to harvest, which matches every intraday fly/spread failure in rounds 1-4, and
  some intraday window may pay the buyer.
- Da, Filippou, Goyenko, Zhang, Zhou & Zhou, "Intraday Option Return Predictability" (working paper, 2026 version,
  academicweb.nd.edu/~zda/IntraOption.pdf), US stock options: zero-delta straddle returns are near zero most of the day but
  positive in the first half hour after the open (+29 bp, 09:35-10:00) and the last half hour (+19 bp), from mid-quotes,
  before costs.

## Overlap with round5_intraday_long_vol.md (risk)
That spec, written at the same time from the same Bhat et al. paper, tests one trade: buy the straddle for the whole
non-expiry session. This map is wider (five windows, single legs, the sell side, expiry day) and has its own snooping test
over all 145 cells. If both find the same thing, count it as one edge, not two.

## The map (no signal, one fixed trade per cell)
Cells: dte bucket (d0 expiry day, d1, d2, d34 = 3-4 days, all) x window (W1 09:20-10:00, W2 10:00-11:30, W3 11:30-13:00,
W4 13:00-14:30, W5 14:30-15:15) x instrument (ATM CE, ATM PE, ATM straddle SD) x side.
- buy: 1 lot of each ATM leg at the window start, sell at the window end.
- sell: ATM short with a hedge so it fits Rs 1 L: CE or PE as a credit spread 2 strikes wide; SD as an iron fly with wings
  3 strikes out (not on expiry day, where two shorts need ~Rs 1.3 L).
- Every cell: MTM stop Rs 2,000 for the day (2 % of capital), fixed 1 lot, NIFTY lot 65 and SENSEX lot 20, engine costs.
- 145 cells per index; NIFTY weekly expiry Tuesday, SENSEX Thursday.

## How to run
```
python3 research/hunt/round5_tod.py grid
for ix in nifty:nifty_5y sensex:sensex_upx; do n=${ix%%:*}; c=${ix##*:}
  opt_engine/target/release/opt_engine batch-sweep --cache data/cache/$c.bin --batch-file configs/hunt/round5_tod_$n.jsonl \
    --out results/hunt/raw/round5_tod_$n.json --with-daily; done
python3 research/hunt/round5_tod.py score      # results/hunt/round5_tod.json (part_a)
```

## Pre-declared protocol (data-snooping guarded)
1. Selection uses IS days only (to 2024-12): the cell with the highest IS t of daily P&L, per index.
2. SPA_c (Hansen, stationary bootstrap, block 4) over all 145 cells on IS days must give p < 0.10. If not, the map shows
   nothing beyond luck and the spec fails, whatever OOS says.
3. The selected cell, untouched, then faces OOS (2025-01 on) with the usual bar: >= +1.5 %/month, t > 2, no day below
   -3 %, no week below -5 %, peak margin <= Rs 1 L.
4. Report as context (no pass or fail): mean P&L of buy SD per window, to check the Bhat et al. claim that intraday buyers,
   not sellers, are paid on NIFTY; and whether CE and PE sell cells flip sign between W2/W3 (before noon) and W4/W5.
5. If a cell passes on one index, the same cell on the other index is reported as a confirmation, not a second pick.
