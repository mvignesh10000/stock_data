# round4_flow_calendar: SIP and salary money at the turn of the month, and the pre-holiday day

## Why this is new
Every earlier spec traded an intraday or overnight price pattern. This one trades a known, dated cash flow into Indian
equities that does not depend on price at all.

## Hypothesis and sources
- Monthly SIP contributions were Rs 32,490 crore in September 2026 (5paisa, citing AMFI data), most of it debited in the
  first days of the month, plus salary-day retail buying. Mechanical buying at a known time should lift index returns around
  the turn of the month (TOM).
- TOM is reported as significant for Nifty 50 and Sensex, April 2007 - February 2023, using t-tests and Mann-Whitney tests
  (Satish & Bheemanagouda, Review of Finance and Banking 15(2), 2023). Gavhale (arXiv 2507.04859, 2025, Nifty 2003-24) finds
  the day a SIP is invested changes returns by 0.5-2.5 % a year over 1-5 year horizons, i.e. dates within the month matter.
  Classic evidence: Lakonishok & Smidt (1988) and Ariel (1987, 1990) for TOM and pre-holiday returns in US data.
- Caveat: TOM is a well-known anomaly and may have been arbitraged away; the pre-check below decides before any option trade.

## Part A: index pre-check (research/hunt/round4_calendar.py prints it first)
Close-to-close NIFTY returns on TOM days (-1..+3) and pre-holiday days vs all other days, IS (to 2024-12) and OOS.
Pass: diff >= +5 bp a day in both halves and t >= 2 over the full sample. If TOM or pre-holiday fails, its Part B is not
eligible (still reported).

## Part B: trade
- TOM: enter 15:20 on day -2, exit 15:20 on day +3. Pre-holiday: enter 15:20 the day before the holiday, exit 15:20 next trading day.
- Bull put spread: sell the put at ATM (off 0) or 100 points below ATM (off 100), buy the put 50 points lower; nearest weekly
  expiring after the exit day; skip if (50 - credit) x 65 > Rs 3,000, so the maximum loss is at most Rs 3,000 by construction.
- Margin about Rs 20-35k (hedged spread), well inside Rs 1 lakh; about 1 TOM trade a month and 1 pre-holiday trade.
- Runs in the Python simulator because the hold spans several days (opt_engine is intraday only).

## How to run
```
python3 research/hunt/round4_calendar.py    # results/hunt/round4_calendar.json
```

## Out-of-sample protocol
1. Rules are fixed above; off 0 is the declared config, off 100 is a neighbour.
2. Report IS and OOS for TOM, pre-holiday and both joined, and the worst day and week.
3. Pass: Part A passes, OOS >= +0.5 %/mo from this sleeve alone (it trades 1-2 times a month, so it is meant to stack with
   another sleeve), PF >= 1.3, worst day >= -3 %, worst week >= -5 %.
