# round8_expiry_cycle: does the NIFTY dip the day before an F&O expiry and bounce the day after?

Owner: rules specialist. Status: spec + script (research/hunt/round8_expiry_cycle.py), not yet run.

## Why this is a new source of edge
Every round so far traded the expiry day itself (credit spreads, flies, settlement, pin, the 12:30 trend buy). None
traded the days around it. Vipul (2005), "Futures and options expiration-day effects: the Indian evidence", Journal of
Futures Markets 25(11), 1045-1065, reports for NSE stocks that prices "tend to get marginally depressed a day prior to
expiration" and strengthen significantly the day after, which it puts down to arbitrage unwinding and short-sale limits
in the cash market (abstract read on RePEc: https://ideas.repec.org/a/wly/jfutmk/v25y2005i11p1045-1065.html).
A 2025 arXiv paper (Gavhale, "F&O Expiry vs. First-Day SIPs", https://arxiv.org/html/2507.04859v1) cites the same
dip-then-rebound pattern and finds SIPs bought on monthly expiry days beat first-day SIPs over 1-3 years, a weak
(daily closes, long-horizon) and indirect source.
Only one earlier spec touched the day after expiry: round5_fii_positioning's FII_SER rule, which also needed an FII
reading and fired once. The plain pattern has not been tested.

Counter-evidence: Vipul's sample is 2001-2004, with monthly expiries only and far less arbitrage capital; weekly
expiries since 2019 spread the unwinding over the month. Round 4's turn-of-month specs (close in time to the monthly
expiry) failed at t 1.0-2.0.

## Step 1: pre-check (decides everything)
```
python3 research/hunt/round8_expiry_cycle.py precheck
```
From data/r13/idx_daily.parquet (NIFTY 2015 on):
- Expiries:
  - Monthly is the last Thursday of the month up to 2025-08, then the last Tuesday.
  - Weekly-only is every other Thursday from 2019-02-11, when NIFTY weekly options started, then Tuesdays.
  - A holiday moves an expiry to the previous trading day.
- Cells: {monthly, weekly} x {T-1, T, T+1} x {intraday 09:20 -> 15:20, close-to-close}. Each cell is the excess over
  all untagged days, with a Welch t, in 2015-2020 and in 2021 on.
- Outputs: results/hunt/round8_expiry_cycle.json and results/hunt/round8_expiry_dates.json.

Gate: only two cells are tradeable with an intraday option, the T+1 intraday (buy a CE) and the T-1 intraday (buy a
PE, the dip). For either, in the monthly or weekly set, the excess must:
- be >= 15 bps in the trade's direction with t >= 2.5 in 2015-2020 (weekly: 2019-2020),
- have the same sign with t >= 1.5 in 2021 on.
That makes four tradeable cells, so 2.5 rather than 2. The T cells and the close-to-close cells are context only.

## Step 2: options (only for a cell that passed)
```
python3 research/hunt/round8_expiry_cycle.py configs monthly/T+1      # name each passing cell
opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round8_expiry_cycle_nifty.jsonl --out results/hunt/raw/round8_cycle.json --with-daily
python3 research/hunt/round3_snoop.py results/hunt/raw/round8_cycle.json --match R8C --out results/hunt/round8_cycle_spa.json
```
There are 4 configs per cell:
- Buy a CE (T+1) or a PE (T-1) at 09:20, exit at 15:15, ATM or one strike in the money, with a 30 % or 40 % stop.
- Premium is about ₹6-10k at 65 a lot, so the stop risks about ₹2-4k. The 30 % ATM config is the one inside the 2 %
  rule.
- Dates are from 2021-11, the start of the option data. IS runs 2021-11..2024-12, OOS from 2025-01.
Monthly cells give about 60 trades in five years, so even a real effect may not reach t >= 2 out-of-sample. In that
case it goes to the paper-trade list, not to money.

## Pass bar (unchanged)
- Capital and risk: ₹1 lakh, margin within ₹1 lakh, 1-2 % risk a trade, daily stop -3 %, weekly -5 %.
- Pass: OOS >= 3 %/month, t >= 2, worst day >= -3 %, no week below -5 %, neighbours positive, SPA p <= 0.10.
