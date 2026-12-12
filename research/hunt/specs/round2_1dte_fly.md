# round2_1dte_fly: intraday NIFTY iron fly / condor on the day before expiry

**Rule and source.** NSE Clearing circular of 21-Oct-2024 (nsearchives.nseindia.com/content/circulars/CMPT64639.pdf),
from SEBI's 1-Oct-2024 measures: "On the day of options contracts expiry ... an additional Extreme Loss Margin (ELM) of 2%
shall be levied" on short options, from 20-Nov-2024, hedged or not. The day before expiry has no such charge. At NIFTY 26,000
× 65 each short lot carries about ₹32k exposure margin on that day, compared with about ₹66k on expiry day. So a two-short
structure (iron fly or condor) needs about ₹78-84k the day before expiry, and about ₹1.45L on expiry day. Round 1
(`risk_fly_capital`) confirmed the expiry-day fly can't fit ₹1 lakh. This spec tests whether the same fly works one day
earlier, when it does fit.

**Why there could be an edge.** Since the ELM, the 0DTE fly needs about twice the capital, so smaller sellers are pushed
to one-sided spreads on expiry day or to 1DTE structures. 1DTE premium decays fast but has less gamma than 0DTE. This is a
volatility-risk-premium bet made possible by a margin rule. It isn't proof of mispricing.

**Evidence against (read before trusting a pass).** A published NIFTY intraday iron condor (TradesViz, 09:20-15:15, ±2/±4
strikes, every weekday, 2026-06-12 → 2026-12-11) lost ₹23.6k after ₹21.4k of costs on 101 days; costs are about ₹210 a day
for four legs. Quantsapp's 2DTE condor held to expiry lost ₹19.2k before costs (Oct-2025 → Sep-2026). Neither tested 1DTE
alone with stops, but both say four-leg intraday selling is mostly eaten by costs.

**Rules (NIFTY, `dte [1]` = one trading day before the weekly expiry, intraday only).**
- Structures: `fly200` sell ATM CE + ATM PE, buy CE and PE 200 points out; `fly300` the same with 300-point wings;
  `condor100x300` sell CE and PE 100 points out, buy 300 points out.
- Entry 09:20 or 10:30; exit 15:15 the same day. Never carry it overnight: on expiry day the extra 2 % ELM on both shorts
  would push margin to about ₹1.45L at the open.
- Short leg stop 30 % or 50 % (partial square-off, trail the other short to breakeven, as in Strategy B); overall MTM stop
  ₹1,500 or ₹2,500; no re-entry after 14:30.

**Sizing for ₹1 lakh.** 1 lot per leg. Margin: 2 short lots × ~₹32k exposure + SPAN of the wing (width × 65 × 1.03)
= about ₹78k (w200) to ₹84k (w300). Check one live 1DTE fly on a broker SPAN calculator and record the gap.

**Sweep (24 configs, `configs/hunt/round2_1dte_fly.jsonl`).** structure {fly200, fly300, condor100x300} ×
entry {09:20, 10:30} × leg SL {30, 50} × overall SL {1500, 2500}.

**Run (Strategy environment).**
```
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round2_1dte_fly.jsonl --out results/hunt/round2_1dte_fly.json --with-daily
python3 research/r15/score.py results/hunt/round2_1dte_fly.json
```
Before 1-Sep-2025, NIFTY weekly expiry was Thursday, so 1DTE was usually Wednesday. `dte` counts trading days, so holiday
weeks are handled. Report peak margin by year: lot size and exposure changed over the period, and only rows with margin
≤ ₹1L count.

**Out-of-sample protocol.** Leaderboard rule: choose on 2021-11 → 2024-12, report the pick once for 2025-01 → 2026-11.
Also report gross P&L before costs for the pick. If gross is positive but net is negative, costs are the problem, not the
idea. Kill the idea if fewer than 6 of 24 cells are profitable OOS.
