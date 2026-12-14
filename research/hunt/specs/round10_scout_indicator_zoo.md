# round10_scout_indicator_zoo (scout, round 10): test every popular indicator and candlestick pattern not yet tried, all at once, with a correction for testing many rules

## Why this spec exists
The user asked for indicators and patterns that were never tested, and not to circle. Testing them one per round is the
circle: each round's best of a few lucky rules looks good. This spec runs the whole remaining "textbook" set in **one**
pass, with fixed textbook parameters (no tuning) and a multiple-testing correction, so the family can be closed (or a
real survivor found) in one go.

## Sources
- Bajgrowicz & Scaillet, "Technical trading revisited: false discoveries, persistence tests, and transaction costs"
  (JFE 106(3), 2012; abstract https://ideas.repec.org/p/chf/rpseri/rp0805.html): DJIA daily 1897-2008, false discovery
  rate control; transaction costs "fully offset" in-sample performance, and the best rules could not be picked in
  advance. That is the method used here (FDR next to SPA_c) and the honest prior.
- S. Mobasheer, "Statistical validity of the bullish-engulfing candlestick in large-cap Indian equities" (IJISRT 10(6),
  2025, https://ijisrt.com/statistical-validity-of-the-bullishengulfing-candlestick-in-largecap-indian-equities-evidence-from-five-nifty50-stocks):
  five Nifty 50 stocks, daily 2017-2023, 6-14 events each, no p-value below 0.05 (closest about 0.09-0.10). Small sample;
  the index-level and intraday versions are untested.
- Indian retail use: MACD, Bollinger, Stochastic, CCI, Ichimoku and candlesticks are the standard content of Indian
  trading courses and TradingView Nifty scripts (e.g. the Groww and TradingView pages cited in round10_cpr_width).
- **Why this is new:** tested so far (closed, excluded here): EMA crossovers and EMA100/200 regime, SuperTrend (with and
  without Heikin-Ashi), Parabolic SAR, ADX, Donchian/Turtle, Turtle Soup, RSI(2), NR4/NR7/inside day, ORB, CPR and value
  area (round 10 trader specs), round levels. Never tested in any round (grep of all specs and scripts, 2026-12-14): MACD,
  Bollinger Bands (%b and squeeze), Stochastic, Williams %R, CCI, Keltner, Ichimoku, Aroon, and every candlestick pattern.

## Data (Strategy env)
Nifty 1-min `data/r13/idx_min.parquet` 2015-01-09..2026-11-06, resampled to 15-minute bars (09:15 anchored) and daily
bars (09:15-15:30). NIFTY options 2021-11..2026-11 for the options stage. No external data.

## The zoo (textbook parameters only; long and short versions are separate rules)
Indicators (signal = the event on a closed bar):
1. MACD(12,26,9): signal-line cross. 2. MACD histogram sign change. 3. Bollinger(20,2): close outside the band and the
next bar back inside (reversal). 4. Bollinger(20,2): close outside the band (breakout). 5. Bollinger bandwidth at its
lowest of the last 120 bars, then a close outside the band (squeeze break). 6. Stochastic(14,3,3): %K/%D cross inside
20/80. 7. Williams %R(14): exit from below -80 / above -20. 8. CCI(20): cross of +/-100. 9. Keltner(20, 2 x ATR10) close
outside. 10. Ichimoku(9,26,52): Tenkan/Kijun cross with price on the same side of the cloud. 11. Aroon(25) cross.
Candlesticks (Nison definitions, body/shadow ratios fixed before the run): 12. engulfing, 13. hammer / hanging man,
14. shooting star / inverted hammer, 15. doji at a 20-bar high or low, 16. morning / evening star, 17. harami,
18. three white soldiers / three black crows, 19. piercing line / dark cloud cover, 20. marubozu.
That is 20 rules x 2 sides x 2 timeframes = **80 rules**. Report the event count of each; a rule with fewer than 40 IS
events is reported but kept out of the gate.

## Targets (excess over the unconditional mean at the same time of day / same weekday)
- 15-minute rules (signal bar closing 09:45..13:30): signed return from the next bar's open to 15:15.
- Daily rules (signal at the close of day D): signed return of day D+1 09:20 -> 15:15 (intraday, the user's preference)
  and D close -> D+1 15:15 (report).

## Pre-check (no trades; `research/hunt/round10_scout.py zoo`)
- Per rule: mean excess, t (stationary bootstrap), hit rate. Across all 80 rules on IS: Hansen SPA_c
  (`research/hunt/round3_snoop.py`) and Benjamini-Hochberg FDR at q = 0.10.
- Periods: IS < 2025-01-01 split 2015-20 / 2021-24; OOS 2025 on.
- **Gate (per rule):** BH-significant at q 0.10 on IS (or the zoo's best with SPA_c p <= 0.10); mean excess >= 15 bps
  (15-minute rules) or >= 20 bps (daily rules, next-session target); same sign in both IS halves and OOS, OOS at least
  half the IS size. The bps bars are the option friction measured in rounds 1-9 (12-15 bps a trade). Stop if no rule
  passes; record "the textbook indicator and candlestick set has no edge on Nifty after a many-rules correction".

## Options stage (passing rules only)
- Buy 1 lot ATM option in the signal direction (CE long, PE short) at the next bar's open (15-minute rules) or at 09:20
  next day (daily rules), nearest weekly with tdte >= 1, exit 15:15, stop Rs 1,000 / 1,500. Python sim (signal-driven
  entries). Mirror with the 50-point debit spread (ATM / ATM+100) as a cheaper instrument.
- SPA_c over every options cell; the same rule's "all days at the same time" twin must be clearly worse.

## Pass bar
- OOS >= +1.5 %/mo, OOS t >= 2, no day < -3 %, no week < -5 %, peak margin <= Rs 1 lakh (long options: premium only),
  SPA_c p <= 0.10, 2x slippage positive, SENSEX (2025-09 on) not losing.
- Likely outcome: a handful of rules show t near 2 by chance (80 rules, so about 4 at 5 % by luck), none survive BH or
  SPA_c, and none reach 15 bps. The useful output is the closed list, so later rounds never re-test these one by one.

## How to run (Strategy environment)
```
python3 research/hunt/round10_scout.py zoo --deb <clean debashis dir>   # results/hunt/round10_scout_zoo.json (80 rows)
python3 research/hunt/round10_scout.py zoo-opt                          # only for rules that passed
```
Script does not exist yet; the backtest session writes it from this spec (the indicators are short formulas; no new
package is needed, and none should be installed for it).
