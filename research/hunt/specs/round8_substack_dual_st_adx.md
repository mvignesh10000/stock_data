# round8_substack_dual_st_adx: two-timeframe SuperTrend with an ADX filter, intraday on Nifty

Owner: thread from the Quantinuous Substack read (2026-12-14). Status: spec only, not run. Code to write:
`research/hunt/round8_substack.py stadx A|B`.

## Source (claims, unverified)
Quantinuous.net, "One Simple Strategy for Intraday, Swing & Positional (+34% Move)", 2026-12-06,
https://quantinuous.substack.com/p/one-simple-strategy-for-intraday . Written for momentum stocks, with timeframe pairs
15m/3m (intraday), 1h/15m (swing), weekly/daily (positional). No backtest: three example trades (Divi's +34 %
positional, Solara +4 % swing, a Bosch intraday stop). The author says it fails in sideways markets.

## Overlap with earlier work
round2_sar_spread used one 3-minute Heikin-Ashi SuperTrend(10,3) with a 0.1-0.2 % buffer, stop and reverse: signal PF
1.20-1.36 in spot points before costs, options versions lost. New here: plain candles, a higher-timeframe SuperTrend
that must agree, the ADX > 20 and rising filter with DI confirmation, the fresh-flip rule, and flat (not reversed) after
an exit. Part A has to show the ADX and two-timeframe filters add something over round 2's single SuperTrend.

## Rules (source; gaps filled and named)
- NIFTY spot, plain OHLC bars from 1-minute data. Higher timeframe H and lower timeframe L in {(15m, 3m), (60m, 15m)}.
  SuperTrend(10, 3) on both (Wilder ATR, state carried across days); ADX and +DI / -DI (14, Wilder) on L.
- Long when, on a completed L bar: SuperTrend(H) bullish (from the last completed H bar), SuperTrend(L) bullish,
  ADX(L) > a and ADX(L) > its previous bar's value, +DI > -DI. Short mirrored. a in {20, 25} (20 is the source's).
- Fresh-flip rule (source): if H is already bullish, enter only on the L bar where SuperTrend(L) has just flipped to
  bullish (with the other conditions true on that bar or within the next 3 L bars; "within 3 bars" is my gap fill).
  Variant `nofresh`: enter on any L bar where all conditions hold.
- Intraday pair: entries 09:45-14:30 only (source: after 9:45; 14:30 cut-off is mine); exit on an L close beyond
  SuperTrend(L) against the trade, or 15:15. Swing pair: same, held overnight, no time exit.
- An exit is not a reversal (source): after an exit, a new trade needs all entry conditions again.

## Part A, index pre-check (gate; spot points, no options)
On data/r13/idx_min.parquet (2015 on). Per trade: signed return in bps from entry close to exit, and the count of trades.
Report per pair x a x {fresh, nofresh}, for 2015-20, 2021-24 (IS) and 2025-26 (OOS), plus two controls on the same bars:
C1 = SuperTrend(L) alone (no H, no ADX), C2 = both SuperTrends, no ADX.
Gate, for at least one of the 8 cells (count all 8 when reading t):
1. IS 2021-24 mean trade >= +12 bps with t >= 2.5 (12 bps is about 30 Nifty points, the round-trip cost of a two-leg
   option trade plus slippage), and > 0 in 2015-20.
2. It beats both controls in IS by >= 4 bps a trade (otherwise ADX and the second timeframe add nothing over round 2).
3. Short side mean > 0 in IS (otherwise it is a disguised long bet).
4. OOS 2025-26 mean > 0 (sign only).
If no cell passes, stop and log.

## Part B, options (only for cells that pass Part A)
Rs 1 lakh, 1 lot. Two structures per passing cell: (i) buy the 1-strike in-the-money option in the trade's direction,
nearest expiry that is not today, exit with the signal, Rs 2,000 trade cap; (ii) credit spread on the protected side:
sell ATM, buy 100 points further out, nearest expiry that is not today, exit with the signal, Rs 2,000 cap. Swing pair
cells hold overnight, so they use structure (ii) only and roll at 15:15 on expiry day like round4_daily.py. SENSEX
twin from 2025-09. Engine cannot build SuperTrend/ADX, so run in the Python sim (round2_sim.py has the SuperTrend code
to reuse; drop its Heikin-Ashi step).

## Pass bar (declared before any run)
Walk-forward IS 2021-11..2024-12, OOS 2025-01 on. IS pick among Part-B cells with margin <= Rs 1 lakh, IS worst day
>= -3 %, week >= -5 %, >= 30 IS trades. OOS: >= 3 %/month, t >= 2, worst day >= -3 %, no week below -5 %, neighbours
(other a, other fresh flag) positive, SENSEX twin not losing, still positive at 2x slippage, SPA_c p <= 0.10 over all
Part-B cells run.
