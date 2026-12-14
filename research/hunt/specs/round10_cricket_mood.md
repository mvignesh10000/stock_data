# round10_cricket_mood: does Nifty fall the session after India loses an international cricket match?

## Source
- Edmans, Garcia & Norli, "Sports Sentiment and Stock Returns", Journal of Finance 62(4), 2007, 1967-1998
  (https://leeds-faculty.colorado.edu/garcia/paper91v32.pdf). Abstract: "a loss in the World Cup elimination stage leads to
  a next-day abnormal stock return of -38 basis points" and "We also document a loss effect after international cricket,
  rugby, and basketball games." Their cricket table (ODIs 1975-2004, 7 nations incl. India): losses -0.187 (t -1.85),
  portfolio -0.331 (t -2.26), trimmed -0.301 (t -3.02); wins -0.057 (t -0.73). They call cricket the most robust of the four sports.
- Srinivasan, "Cricket and the capital market: Winning does not matter but losing hurts", Asian Review of Accounting 12(2),
  2004 (https://research.iimb.ac.in/fac_pubs/1169): India ODI losses go with a significant drop in Indian daily returns; wins
  show nothing; home losses hurt more.
- Smyth & Mishra (Monash), reported by Business Standard, Oct 2010
  (https://www.business-standard.com/amp/article/markets/stock-markets-fall-when-india-loses-odis-new-study-110100700123_1.html):
  Nifty fell 0.231 % on average the day after an India ODI loss; flat after wins. (Newspaper summary; I did not see the paper.)
- Every one of these samples ends by about 2010, so 2015-2026 is a clean out-of-sample check of a published effect.

## Why this is new
Closest past ideas are the calendar/event specs (round4_event_crush, round4_turn_of_month, round8_expiry_cycle): those use
market or policy calendars that everyone can see coming. This signal is an investor-mood shock from outside finance whose
direction is unknown until the match ends. No round 1-9 spec used non-market data about mood.

## Data
- cricsheet.org (public, CC BY 4.0): `odis_male_json.zip` (2,643 men's ODIs) and `t20s_male_json.zip` (3,674 men's T20Is)
  from https://cricsheet.org/downloads/ (`round10_quant.py fetch-cricket`). India's matches are picked from `info.teams`;
  result from `info.outcome.winner`; ICC events (World Cup, Champions Trophy, Asia Cup, T20 World Cup) from `info.event.name`.
  Tests are left out (5-day matches, the result often known in Indian market hours). The parsed list is written to
  `results/hunt/round10_cricket_events.json` (small, commit it).
- Event session = first NSE session after the match's last local date (no more than 4 calendar days later). Sessions with both
  a loss and a win are dropped. Known flaw: a day match in Australia / NZ ends during Indian market hours on the same date,
  so part of its effect may land a day early; that weakens, not inflates, the test.

## Pre-check (index level; `round10_quant.py cricket`)
- Excess = mean on loss sessions minus mean on all other sessions, in bps (Welch t), for r_gap (open vs previous close),
  r_day (09:20 -> 15:15, the part a 09:20 option can earn) and r_cc. Same for wins (placebo) and important (ICC) losses.
- IS 2015-2024 (split 2015-20 / 2021-24), OOS 2025 on.
- **Gate:** loss r_day excess <= -15 bps with t <= -2 on IS, negative in both IS halves and OOS, and the win excess at most
  half the loss excess in size. If the effect sits in r_gap only, it cannot be traded (the loss is known only after the
  close) and the spec FAILS.
- Expect about 15-20 loss sessions a year, so OOS t > 2 needs a large effect; say so if the sign holds but t is short.

## Options stage (only if the gate passes)
- Unconditional engine runs, NIFTY 09:20 -> 15:15, dte 0-4, 1 lot (`configs/hunt/round10_dir_nifty.jsonl`, 8 cells):
  buy ITM1 PE / CE (overall stop Rs 1,000 / 1,500) and bear-call / bull-put credit spreads 4 strikes wide (stop Rs 1,500 / 2,000).
- On loss sessions take the bear twins (PE buy, bear-call spread); all losses and ICC losses only = 8 cells, SPA_c on IS
  (`round10_quant.py opt cricket`).
- Pass bar: OOS >= +1.5 %/mo of the account, t > 2, no day < -3 %, no week < -5 %, margin <= Rs 1 lakh, SPA_c p <= 0.10.
  With only 15-20 trades a year it cannot reach 3-5 %/mo alone; a pass makes it an add-on to another strategy.

## How to run (Strategy environment)
```
python3 research/hunt/round10_quant.py fetch-cricket
python3 research/hunt/round10_quant.py cricket                # results/hunt/round10_cricket_mood.json
# only if gate.pass:
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round10_dir_nifty.jsonl \
  --out results/hunt/raw/round10_dir.json --with-daily
python3 research/hunt/round10_quant.py opt cricket            # results/hunt/round10_cricket_options.json
```
Needs data/r13/idx_min.parquet. Tested on made-up data only (a planted -30 bps loss effect came back as -16 bps vs -2.6 on
other days, within noise for 207 events).
