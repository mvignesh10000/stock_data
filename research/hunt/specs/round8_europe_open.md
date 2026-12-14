# round8_europe_open: does the NIFTY afternoon move with the European open, and should the 12:30 trend buy follow it?

Owner: rules specialist. Status: spec + engine support (`opt_engine europe-study`) + config generator, not yet run.

## Why this is a new source of edge
The closest near-miss of seven rounds is the expiry-day trend buy entered at 12:30 (round2_trend_buy_norm,
round3_trend_delta: +2.6 %/month out-of-sample, t 1.7, SPA p 0.19). Nobody has asked why 12:30 works. One candidate:
12:30 IST is when Frankfurt (09:00) and London (08:00) open while Europe is on summer time. In European winter they
open at 13:30 IST. India has no daylight saving, so the European open moves an hour against the NIFTY session every
March and October. That gives a test the data cannot fit by accident:
- If European flows drive the afternoon, the NIFTY's volatility step should sit at 12:30 in summer and 13:30 in winter.
- And a morning trend should carry on better from the European open than from the same clock time an hour away.
If both hold, a DST-aware entry (12:30 in summer, 13:30 in winter) is a rule set by an outside clock, not by a search
over entry times, which is what has kept the round-3 cells under SPA.
No earlier spec uses European hours or daylight saving (checked research/hunt/specs for Europe, DST, daylight).

Sources: the opening times and the switch dates (last Sunday of March and of October) are standard and are coded in
crates/cli_runner/src/europe_study.rs with a unit test. I found no study of a European-open effect on the NIFTY: a
search turned up a 2011-18 study of NIFTY futures intraday volatility (Singh and Gangwar, MPRA paper 89689) that
reports only the usual U-shape and does not mention other markets' openings. https://mpra.ub.uni-muenchen.de/89689/
So the link to Europe is my hypothesis, and that is why the test is a shift test rather than a backtest.
Counter-evidence: round5_time_of_day mapped 145 time-of-day cells and found nothing (best t 1.48), though it did not
split by European season.

## Step 1: study (decides everything)
```
opt_engine europe-study --cache data/cache/nifty_5y.bin --split 20250101 --dates-out results/hunt/round8_europe_dates.json \
  > results/hunt/round8_europe_study.json
```
Per day (2021-11 to 2026-11, about 5 summers and 5 winters):
- `vol_shift` = ln(volatility 12:30-12:44 / 12:00-12:29) - ln(volatility 13:30-13:44 / 13:00-13:29), from mean absolute
  1-minute returns. Summer minus winter (Welch t) > 0 says the step follows Europe.
- `cont`: the 09:20 -> E index move signed onto E -> 15:15, in bps, with E = European open that day, against the
  other hour (paired per day), for all days and for expiry days.
Gates, in-sample (before 2025):
1. `vol_shift` summer minus winter > 0 with t >= 2 (the clock effect is real), and positive out-of-sample.
2. `cont/expiry_days` `eu_minus_other_paired` > 0 with t >= 2 in-sample, > 0 out-of-sample. (All-days cell is
   reported for context.)
If gate 1 fails, Europe does not move the NIFTY afternoon: stop and log it, which also says the 12:30 near-miss is
not a European effect. If gate 1 passes and gate 2 fails, log it and stop.

## Step 2: the round-3 trend buy with a DST-aware entry (only if both gates pass)
```
python3 research/hunt/round8_europe_configs.py results/hunt/round8_europe_dates.json
opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round8_europe_open_nifty.jsonl --out results/hunt/raw/round8_europe.json --with-daily
python3 research/hunt/round3_snoop.py results/hunt/raw/round8_europe.json results/hunt/raw/round3_trend_delta_nifty.json --match 'R8E|R3D nifty' --out results/hunt/round8_europe_spa.json
```
The generator copies all 64 round-3 trend-delta configs and changes only the entry (12:30 on summer dates, 13:30 on
winter dates), so each `R8E` config has an `R3D` twin. Summer days are identical in both, so the test is really about
winter days. If the round-3 raw file is gone, rerun its batch-sweep first (command in round3_trend_delta.md).
Report the paired difference per config (winter days only) and the share of the 64 pairs where R8E wins.
Walk-forward as round 3: IS pick on 2021-11..2024-12, OOS from 2025-01.

## Pass bar (unchanged)
₹1 lakh, 1 lot (65), margin within ₹1 lakh; risk 1-2 % a trade, daily stop -3 %, weekly -5 %. Pass: OOS >= 3 %/month,
t >= 2, worst day >= -3 %, no week below -5 %, neighbours positive, SPA p <= 0.10 counting the R3D and R8E sets together.
