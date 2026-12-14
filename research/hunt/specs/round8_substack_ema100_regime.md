# round8_substack_ema100_regime: sell a weekly put spread only while Nifty is above its 100-day EMA

Owner: thread from the Quantinuous Substack read (2026-12-14). Status: spec only, not run. Code to write:
`research/hunt/round8_substack.py ema A|B` (Part B can reuse the `Daily` class in round4_daily.py).

## Source (claims, unverified)
Eight Quantinuous posts use one switch: buy momentum stocks only while Nifty closes above its 100-day EMA, otherwise hold
cash. The clearest claims: "Weekly Momentum: Portfolio Protection in Falling Market" (2025-03-02): max drawdown of a
LargeMidcap 250 momentum backtest fell from 48.6 % to 19.14 % with the switch, about 30 % CAGR over 20 years;
"Momentum Portfolio Hedging Strategies That Actually Work" (2025-12-07): EMA100 filter plus a 20 % Nifty futures short,
2008-24, CAGR about 17.2 %, max DD about -18 %; "Dual Momentum..." (2026-09-20): the switch kept the system in cash
Feb-Jun 2020. ETF rotation (2026-10-18) uses the 200-day SMA instead. All are stock-portfolio results with survivorship
bias the author states; none tests the switch on index options.
Links: https://quantinuous.substack.com/p/weekly-momentum-portfolio-protection ,
https://quantinuous.substack.com/p/momentum-portfolio-hedging-strategies ,
https://quantinuous.substack.com/p/dual-momentum-the-strategy-that-sidestepped

## Why it might fit Rs 1 lakh
A short put spread earns when Nifty does not fall through the short strike by expiry. If the EMA100 switch really
removes most of the deep down-weeks (the claim behind the drawdown numbers), a put spread held only in the "on" regime
should lose less often. No earlier spec used a trend-regime switch for a short put spread (round4_rsi2_dip used SMA200
as a side filter for a 1-5 day reversal trade; round 2 regime work used VIX).

## Rules
- Regime from the Nifty 15:19 close each day (data/r13/idx_daily.parquet c, and minute data for 15:19): ON when close >
  EMA(100) of daily closes. Neighbours: EMA(200), SMA(200).
- Each expiry day at 15:15: if ON, open a put credit spread in the next expiry (sell strike K, buy K - w); hold to the
  next expiry day's 15:15 (or settle; report both, settle unverified per HANDOFF), unless the trade cap is hit. If OFF,
  stay flat that week. Mid-week the regime is not re-checked (variant `exit_off`: close at 15:20 on the first day the
  regime turns OFF).
- K = ATM - {0, 100, 200} points; w in {100, 200}. Trade cap Rs 2,000 on marked loss (variant: no cap, gap risk capped by
  the width: max loss (w - credit) x 65).

## Part A, index pre-check (gate; no options)
Expiry-to-expiry weekly Nifty returns (Thursday expiry until 2025-08, Tuesday after; earlier than 2019 use Thursdays),
2015-2026, split by the regime at entry.
1. IS 2015-2024: the rate of weeks falling more than 1.0 % is at most 0.7x as high when ON as when OFF, with a
   two-proportion test p <= 0.05, and the same direction in 2015-19 and 2020-24 separately.
2. IS: mean weekly return ON minus unconditional >= +10 bps (t >= 2 on ON weeks against the unconditional mean).
3. OOS 2025-26: rate of > 1.0 % falls when ON <= the unconditional rate (sign only).
4. ON covers at least 45 % of weeks (otherwise too few trades for a monthly target).
If 1 or 2 fail, stop and log: the switch only helps a long stock book by sitting in cash, not by making the next week
safer.

## Part B, options (only if Part A passes)
Cells: regime {EMA100, EMA200, SMA200} x K {ATM, -100, -200} x w {100, 200} x {cap 2000, exit_off} = 36, plus an
**always-on control** (same structures, every week). Python sim with round4_daily.py's rolled-spread code; 2021-24 Dhan
chains cover ATM +-10 strikes on the current week only, so open in the nearest expiry that is not today (as round 4) and
note stale marks. SENSEX twin from 2025-09 (Sensex has its own weekly expiry; same rule).

## Pass bar (declared before any run)
Walk-forward IS 2021-11..2024-12, OOS 2025-01 on. IS pick among the 36 by IS %/month with the usual IS limits.
OOS: >= 3 %/month, t >= 2 on daily P&L, worst day >= -3 %, no week below -5 %, peak margin <= Rs 1 lakh, beats its
always-on twin both IS and OOS (else the switch adds nothing), 2 of 3 regime neighbours positive OOS, SENSEX twin not
losing, positive at 2x slippage, SPA_c p <= 0.10 over all 36 + controls.

## What I expect
A weekly put spread earns a small credit and loses big in the bad weeks; earlier rounds found overnight spreads lose
(pre-hunt narrow spreads). The question is only whether the switch removes enough bad weeks. A 3 %/month target on
1 lot of a 100-wide spread is about Rs 750 a week, near the whole credit of an ATM spread, so a pass is unlikely;
the gate makes the answer cheap.
