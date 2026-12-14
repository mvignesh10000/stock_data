# round10_scout_path_efficiency (scout, round 10): does a zig-zag morning stay zig-zag in the afternoon (and a straight morning stay straight), whatever the size of the move?

## Sources
- Pre-hunt Round 8 (`EXPERIMENT_LOG.md`, our own data, 252 expiry days 2022-26): the expiry-day fly's losers are
  **whipsaw** days (range minus net move >= 0.7 %: 39 days, average -Rs 1.1k..-1.4k, 28-31 % winners) and moderate moves,
  while big trend days are its best days. That was a description after the fact; nobody checked whether whipsaw is
  visible by midday.
- Baltussen, Da, Lammers & Martens, "Hedging demand and market intraday momentum" (JFE 142(1), 2021; abstract at
  https://econpapers.repec.org/RePEc:eee:jfinec:v:142:y:2021:i:1:p:377-403): over 60 futures 1974-2020 the return up to
  the last 30 minutes predicts the last 30 minutes, which they tie to short-gamma hedging ("Hedging short gamma exposure
  requires trading in the direction of price movements"). The flip side (long-gamma dealers trade against moves and make
  the path zig-zag) is the mechanism this spec looks for, measured from the path itself instead of from OI.
- Kaufman's efficiency ratio is a common "chop filter" in trading scripts (e.g. https://www.tradingview.com/script/eAcgh1QK/),
  and Lo-MacKinlay variance ratios are the textbook test of serial dependence. No source we found tests whether the
  morning's ratio carries into the afternoon of the same index day.
- **Why this is new:** closest past ideas are the morning-trend family (pre-hunt R14, rounds 1-3 trend buy: they use the
  *size and sign* of the morning move), round4_dealer_gamma (gamma from option OI, used to time the fly) and
  round6_nr_expansion (yesterday's range). The CPR, value-area and open-volume specs of this round predict size or
  levels. This spec uses only the **straightness of the path** (net move divided by distance travelled, and the variance
  ratio), with the move size held fixed in the regression, and targets the afternoon's straightness, which is what
  decides whether a fly with leg stops survives.

## Data (Strategy env)
Nifty 1-min `data/r13/idx_min.parquet` 2015-01-09..2026-11-06; India VIX 1-min as round 8; NIFTY options 2021-11..2026-11.

## Signals (at 12:30; repeat at 11:30)
- ER_am = |ln(P12:30 / P09:20)| / sum |1-min log returns| over 09:20-12:30 (0 = pure zig-zag, 1 = straight line).
- VR_am = var(non-overlapping 15-min returns) / (15 x var(1-min returns)) over 09:20-12:30 (< 1 mean-reverting, > 1
  trending); ac5 = first-order autocorrelation of 5-min returns, reported.
- Daily version: ER and VR of the whole previous session (does yesterday's path type carry to today?).
- Controls in every regression: |ln(P12:30/P09:20)| / VIX-implied move (size of the morning move), morning realised /
  implied, ln VIX 12:30, tdte dummies. Quintile cuts from IS days only.

## Targets
- ER_pm and VR_pm over 12:31-15:15 (does the path type persist?).
- W_pm = (afternoon high - low - |net afternoon move|) / VIX-implied afternoon move (the whipsaw that kills leg stops).
- q_pm = ln(realised 12:31-15:15 / VIX-implied), as `round8_quant.py`.

## Pre-check (no trades; `research/hunt/round10_scout.py path`)
- ER_am and VR_am against ER_pm, W_pm, q_pm at 12:30 and 11:30; daily ER/VR against next-day ER and W: 10 tests.
- NW regressions with the controls; Q1-minus-Q5 tail means.
- Periods: IS < 2025-01-01 split 2015-20 / 2021-24; OOS 2025 on.
- **Gate:** for W_pm (the trade-relevant target): tail spread >= 0.15 implied-move units with |t| >= 2.5 on IS, the signal
  NW |t| >= 2.5 with controls in, same sign in both IS halves and OOS, OOS at least half the IS size. ER_pm and q_pm
  persistence are reported (they explain the result) but do not open the options stage by themselves. Stop if nothing
  passes.

## Options stage (only if the W gate passed; Python sim for the stop variants, engine for the rest)
- Hypothesis: straight mornings -> straight afternoons -> the 12:30 short fly gets run over on one side; zig-zag mornings
  -> zig-zag afternoons -> leg stops get hit twice, but a fly **without** leg stops survives.
- Cells at 12:30 (and 11:30), exit 15:15, 1 lot NIFTY:
  1. Zig-zag bucket: sell ATM iron fly, wings 4 / 6 strikes, overall stop only (Rs 1,500 / 2,000), no leg stops.
  2. Same bucket, same fly with leg stops 30 % / 50 % (the control the hypothesis says should be worse).
  3. Straight bucket: buy the ATM straddle, stop Rs 1,000 / 1,500.
  Day groups all / tdte 0 / tdte 1-4. Unconditional twins of each cell. SPA_c over every cell.
- IS pick rule as in HANDOFF section 1.

## Pass bar
- OOS >= +1.5 %/mo, OOS t >= 2, no day < -3 %, no week < -5 %, peak margin <= Rs 1 lakh, SPA_c p <= 0.10, the bucket
  clearly better than its unconditional twin, 2x slippage positive, SENSEX (2025-09 on) not losing.
- Likely outcome: some persistence in ER (path type does carry a little within a day), but most of it is the size of the
  morning move again (closed family), and W_pm differences are too small to beat 4-leg fly costs.

## How to run (Strategy environment)
```
python3 research/hunt/round10_scout.py path --deb <clean debashis dir>   # results/hunt/round10_scout_path.json
python3 research/hunt/round10_scout.py path-opt                          # only if gate.pass
```
Script does not exist yet; the backtest session writes it from this spec.
