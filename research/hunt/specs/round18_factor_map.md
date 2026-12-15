# round18_factor_map (session-designed, round 18): a first-principles factor map for NIFTY option P&L, tested against the option's own price

Written 2026-12-15 before any round-18 number was computed. Read first: `HANDOFF.md` (6i), `TESTED_FAMILIES.md`, `results/hunt/LEADERBOARD.md`,
and the ai_trader repo (`claude/strategy-discovery-v2`): round 20 factor catalog (88 factors, commit 4fb255f) and round 23 F&O scan (commit 9e57c04).
User brief (2026-12-15): think like a quant, many factor families (VIX, GIFT Nifty, ADR, ATR ...), stop copying social-media setups, test against forward option P&L before costs.

## 0. Why a factor map and not another setup
Every setup so far asked "does rule X make money". The hunt's own lesson (rounds 15-17) is that an index-level gate against India VIX is not enough: the weekly option has its own
implied vol, and whatever is visible in the morning is already in it. The only gate that matters is the **option's own price**: a factor is worth something only if it predicts
the change in an ATM straddle's price, frictionless, beyond its dte seasonality. So every test below has a straddle P&L (or the matching directional forward P&L) as its target.

## 1. Factor map (every driver I can name, with data status in this container)
`Done` = covered by an earlier round and **not retested** (rule: do not retest what was covered). `New` = tested here. `No data` = could not be obtained.

| Group | Factor | Status | Data / source |
|---|---|---|---|
| Volatility | India VIX level / percentile (V1), 1-day change (V2) | New for own-price targets (earlier rounds: vs q, vs held-to-expiry S) | Upstox + debashis VIX 1-min |
| Volatility | Term structure: weekly ATM IV over India VIX (30-day) (V3) | New (weekly vs VIX; round 4 term_slope was weekly near vs next) | option files + VIX |
| Volatility | Implied vs realised (10-day Parkinson) (V4) | New for own-price targets (ai_trader o_iv_rv vs S: nothing) | option files + spot |
| Volatility | Skew: IV(put) - IV(call) at +-0.75 sd (V5), its change since yesterday's 15:20 (V6) | New as a **vol** predictor (round 6 smirk was direction) | option files |
| Volatility | Overnight IV repricing: ln IV(09:20) / IV(15:20 yesterday) (V7) | New | option files |
| Range | ATR(14) vs implied daily sd (R1) | New | spot daily + option IV |
| Range | Prior-day range / ATR (R2) | New (NR4/NR7 vs q only) | spot |
| Range | Gap in ATR units (R3), gap in implied sd (G1) | New (gap fade/follow direction done, gap size vs option price not) | spot + IV |
| Range | Opening range (first 5 min, or day so far at 15:20) / ATR (R4) | New (ORB direction done) | spot |
| Range | ATR(5) / ATR(20) (R5) | New | spot |
| Overnight / global | **GIFT Nifty** | **No data**: no Yahoo symbol answers (404), not on Kaggle / NSE here. Proxy = the 09:15 gap itself (R3, G1), which is what GIFT Nifty prices | - |
| Overnight / global | Asia **open** gap (Nikkei, Hang Seng, KOSPI), absolute (G2) and signed (G3) | New (ai_trader used previous-day Asia; round 15 used same-day Nikkei return at 11:30) | Yahoo daily Open/Close |
| Overnight / global | S&P 500 overnight abs return (G4); US VIX change | G4 New; US-VIX spill Done (round 8 / 12) | Yahoo |
| Overnight / global | Global shock index: mean abs z of USD/INR, WTI, US 10y, DXY, Brent 1-day (G5) | New for own price (round 15 macro_shock was vs q) | Yahoo |
| Overnight / global | US futures (ES, NQ) at 09:15 IST, ADR gap (INFY, HDB, IBN) | **No intraday data** (Yahoo futures intraday only ~60 days); ADR gap Done (ai_trader: absorbed by the gap) | - |
| Breadth / internals | 09:20 advance-decline extremity (B1), cross-sectional dispersion of the 50 constituents (B2) | New intraday (ai_trader did end-of-day breadth, 0 of 55) | Kaggle `shreyashautomation/nifty50-1min-data`, ends 2026-06-19 |
| Breadth / internals | Heavyweight dispersion, equal vs cap weight, realised correlation, sector dispersion, sector rotation | Done (rounds 8, 12, 13; ai_trader leadership 1 of 45) | - |
| Flows / positioning | PCR, max pain, OI walls, dealer gamma, futures basis, FII/DII/FPI flows, participant OI, ban list | Done (rounds 4-5, ai_trader 20-23); continuous FII/DII cash and index volume: no data | - |
| Calendar / events | Weekday, dte | Used only as **structural controls** (every target is de-meaned by dte and overnight gap length) | - |
| Calendar / events | RBI, FOMC, Budget, results season, holidays, turn of month | Done (rounds 4, 15; ai_trader: no power) | - |

## 2. Data and conventions
- NIFTY 1-minute spot: debashis `NIFTY 50_minute.csv` (2015-01-09..2026-05-15) joined with the Upstox lake index (2022-01-03..2026-11-08); VIX the same way. Options: Dhan weekly set (2021-11..2024-10, rank 0
  = current weekly ATM+-10 strikes, rank 1 = next weekly ATM+-3) and the Upstox lake (2024-10..2026-11-09 expiries). Minute `m` = 0 at 09:15; a bar's `open` is the price at its minute.
- Entry / exit prices are the **open of the bar** at the stated minute; every factor uses only bars with minute < entry minute (known before entry).
- IS (design) = 2021-11-15 .. 2024-12-31. OOS = 2025-01-01 on (same as rounds 12-17). Yahoo daily series: `query1.finance.yahoo.com/v8/finance/chart` (range 10y, interval 1d).
- Lot = 65 for every Rs figure (hunt convention), so Rs = 65 x index points.

## 3. Targets (all frictionless, the option's own price)
- **Y1 intraday long straddle**: ATM strike K = round(spot at 09:20 / 50) x 50, rank-0 expiry; buy CE+PE at the 09:20 open, sell at the 15:20 open; return = (exit - entry) / entry and Rs per lot.
  Rows where the 09:20 or 15:20 quote of either leg is missing are dropped (count reported).
- **Y2 overnight long straddle**: ATM at the 15:20 open of day d, rank-0 expiry with dte >= 1 at d, sold at the 09:20 open of the next session (same contract). Count reported.
- **Y3 direction** (only for G3): forward return of the synthetic forward (ATM CE minus ATM PE) 09:20 -> 15:20, in bps of spot (the option-side equivalent of a futures P&L); bar 15 bps top-minus-bottom.
- De-meaning: Y1 and Y2 are residualised on the IS mean by (dte capped at 5) for Y1 and by (dte capped at 5, calendar days to the next session) for Y2. The Rs result of a **short** straddle is the negative.
- Factors for Y1 are evaluated at 09:20; for Y2 the same definitions evaluated at 15:20 with the day's data so far (V1-V7, R1-R5, G1-G5, B1-B2; "gap" and "opening range" mean the session gap and the full-session range / ATR).

## 4. Tests and bars
- Factors: V1..V7 (7), R1..R5 (5), G1, G2, G4, G5 (4), B1, B2 (2) = 18, each against Y1 and Y2 = 36 tests, plus G3 vs Y3 = **37 design tests**. If the stock set cannot be read, B1-B2 drop out (35).
- Statistic per test: Spearman rho of the factor against the de-meaned target (daily, non-overlapping), p from the t approximation, plus tercile (cut points from IS) top-minus-bottom mean Rs per lot with Welch t.
- Multiple testing: Benjamini-Hochberg q < 0.10 over all design tests; **and** a family-wise check: block-permutation (blocks of 10 sessions, 2,000 draws) max |rho| over the 37 tests.
- Gate S (statistical): BH q < 0.10 in IS; OOS rho same sign with one-sided p < 0.05; both IS halves (split at 2023-07) same sign.
- Gate E (economic): the top-minus-bottom tercile spread of the frictionless long-straddle (or its negative, for the short side) is >= the round-trip cost of the straddle, in IS **and** OOS
  (cost = brokerage Rs 20 x 4 orders + STT 0.15 % on the sell premium + exchange 0.0353 % of turnover + GST 18 % on brokerage and exchange + slippage max(0.5 %, Rs 0.10) per fill; computed per trade, about Rs 300 expected).
  For G3: spread >= 15 bps in IS and OOS.
- Verdicts: Pass = S and E; Statistical only = S but not E; Fail. A pass only moves to round 19 as an input; a factor that fails here is not combined (rounds 18 to 19 rule: no hindsight rescue).
- Controls reported with every survivor: ln VIX at entry, |gap|, yesterday's realised range (partial rho).

## 5. What would change my mind (stated in advance)
If no factor reaches Gate S the factor map is closed as "the option market's own price already contains everything visible by 09:20 and by 15:20", and round 19 tests only what the round 20 / 23 models of ai_trader leave:
combination in the option's own price, not individual factors. Round 19 specs are written after the round 18 results and before any round 19 number.
