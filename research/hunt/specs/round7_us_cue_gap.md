# round7_us_cue_gap: fade the part of the Nifty opening gap that the US session does not explain

**Idea.** Every Indian morning show starts with "global cues": how the S&P 500 and Dow closed overnight, and where GIFT
Nifty points the open. Traders then treat a gap two ways: a gap that the US move explains is "real", a gap that it does
not explain is "emotional" and tends to fill. This spec measures the unexplained part of the gap (gap minus beta x US
overnight return) and sells a same-day credit spread against it. No round 1-6 spec used any market outside India:
round 1's risk_halffly_pick faded or followed the *raw* gap on expiry days only, and trader_gng traded the raw gap's
direction. The new source is the cross-market cue.

## Sources (what they claim; not verified)
- Advait Rohatgi, "The Impact of the US Equity Market Movements on Overnight Returns in the Indian Stock Market", IJFMR
  8(6), 2026-11-07, 239 days of 2025: S&P 500 return vs Nifty opening gap correlation 0.386, R^2 0.149 ("explains
  roughly 14.9% of the variation in the opening gaps"); 0.433 on high-VIX days vs 0.288 on others; direction agrees
  63.5-63.9 % of the time; the author calls the results "merely descriptive", and one day (7 Apr 2025) drives part of
  the fit: https://www.ijfmr.com/research-paper.php?id=91619
- Amitabh Tiwari and K Shankar (Yahoo Finance India, 8 Oct 2020), 15 years of daily data: S&P 500 and Nifty correlation
  "greater than 0.75" in 9 of 15 years; "Traders in India are more likely to benefit if they track closely Nifty's
  opening and previous day's S&P 500 closing" (no method or test given):
  https://ca.finance.yahoo.com/news/do-us-equity-markets-have-a-bearing-on-indian-stocks-130216346.html
- 5paisa, "How to know if the Nifty will gap up or gap down" (practitioner explainer on global cues and GIFT Nifty):
  https://www.5paisa.com/blog/how-to-predict-nifty-gap-up-gap-down
- OptionX gap-fill blog: "a same-day fill rate of around 40-50% for gap-ups" and "perhaps around 20-30%" for gap-downs,
  from "available data and trader observations", no sample cited:
  https://optionx.trade/blogs/nifty-bank-nifty-gap-fill-strategy
- So the sources only establish that US moves explain part of the gap. That the rest fades is the trader story this
  spec tests; nobody above measured it.

## Data
- Nifty: `data/r13/idx_daily.parquet` (2015 on; columns o, c, p0920, p1500).
- S&P 500 daily closes, 2015-01 to 2026-11, any CSV with a date column and a close column (the script recognises Date /
  observation_date and Close / S&P500 / SP500 / value). Free sources, in order:
  1. Kaggle (works from the Strategy env with `KAGGLE_API_TOKEN=dummy`, see HANDOFF.md section 2): `andrewmvd/sp-500-stocks`
     has `sp500_index.csv` (Date, S&P500), updated daily as far as I remember; check that it reaches 2026-11. If not,
     `kaggle datasets list -s "S&P 500 index daily"` and use any free dataset that covers 2015-01..2026-11.
  2. FRED series SP500 (https://fred.stlouisfed.org/series/SP500, public; its CSV has observation_date, SP500), if the
     host is reachable. From memory it holds only the last 10 years (from about 2016-12), so the beta fit window would
     shrink to 2017-20; say so in the results.
  If neither works, stop and report; do not pay for data.

## Definitions (per India day t)
- u = SPX(last US close dated before t) / SPX(last US close dated before t_prev) - 1: the US move between Nifty's previous
  close and today's open (US closes at 01:30-02:30 IST, before the 09:15 open; Indian holidays fold several US sessions in).
- g = open(t) / close(t_prev) - 1. beta = OLS slope of g on u over **2015-2020 only**. e = g - beta x u.
- r = Nifty 15:00 / 09:20 - 1 (the window the option cells hold).
- Fade return F = -sign(e) x r, in bps, on days with |e| >= 0.3, 0.5 or 0.8 %. Control: the same with the raw gap g.

## Part A, index pre-check (gate)
`python3 research/hunt/round7_trader.py A --spx FILE.csv` -> `results/hunt/round7_us_gap_index.json`
(beta, R^2, slope t of r on e and on u, and F by threshold for 2015-20, 2021-24, IS 2015-24, OOS 2025-26).
Pass only if, for at least one threshold (3 tried):
1. IS 2015-24 mean F >= 10 bps with t >= 2.5, and F > 0 in both 2015-20 and 2021-24;
2. residual F beats raw-gap F in IS (otherwise the US cue adds nothing and this is the round-1 gap fade again);
3. OOS 2025-26 F > 0 (sign check only, not used for selection).
10 bps is about Rs 160 of index move on one lot at Nifty 25,000 times a spread delta near 0.25-0.4, roughly the cost
of a two-leg intraday spread; below it no option cell can pay.

## Part B, options (only if Part A passes)
```
python3 research/hunt/round7_trader.py grid --spx FILE.csv     # configs/hunt/round7_us_gap.jsonl (24 configs)
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round7_us_gap.jsonl \
  --out results/hunt/raw/round7_us_gap.json --with-daily
python3 research/hunt/round7_trader.py score                   # results/hunt/round7_us_gap.json
```
- Days with e >= +thr: sell a call credit spread; e <= -thr: sell a put credit spread. Entry 09:20, exit 15:00, one lot
  (65), Rs 1,500 overall stop on MTM (1.5 % of capital). allowed_dates come from the residual, which is known before
  09:15 (US close and Nifty's previous close).
- Cells: |e| threshold {0.3, 0.5, 0.8} % x wing {100, 150 points} x short strike {ATM, 1 strike OTM} = 12 cells, each
  the join of its call and put configs. One-sided 100-150 point spreads need about Rs 60-80k margin.
- Bar (walk-forward split 2025-01-01, IS 2021-11..2024-12): IS pick = best IS %/month among cells with >= 30 IS trades,
  margin <= Rs 1 lakh, IS worst day >= -3 %, week >= -5 %. Pass if the pick's OOS is >= +1.5 %/month with t >= 2,
  worst day > -3 %, worst week > -5 %, >= 3 of its 4 neighbours (one setting changed) positive OOS, and SPA_c over the
  12 cells on IS days p <= 0.10. The score step prints all of these.
- SENSEX twin: not possible yet (SENSEX options only from 2025-09); report the SENSEX index F for 2025-26 if a SENSEX daily
  table exists, as a sign check.

## What I expect
The open already prices the US move quickly (the gap correlation in the sources), so most of e is Indian news, flows
and noise. If unexplained gaps faded strongly, round 1's raw-gap fade on expiry days would have shown some of it; it
did not. A pass needs the residual to beat the raw gap clearly. A likely result is that F is a few bps, below the
10 bps cost line.
