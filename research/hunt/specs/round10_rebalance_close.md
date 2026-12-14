# round10_rebalance_close: is the last hour wider on passive index-rebalance days, and is that priced?

Owner: rules specialist. Status: spec + engine support (`opt_engine rebal-study`, unit-tested), not yet run.

## Why this is new
Closest past ideas: round4_calendar_flows and round4_flow_calendar (turn-of-month and pre-holiday close-to-close
returns; both failed) and round4_event_crush (RBI / Budget / FOMC days). Those used month-turn dates or macro events
and a direction over one or more days. This uses the days when index funds must trade the close to follow MSCI,
FTSE, the Sensex review and the Nifty 50 review, and asks only whether the last hour is wider than on an ordinary
month-end; the trade is a long straddle for that hour. Checked HANDOFF.md, LEADERBOARD.md and the specs for "MSCI",
"FTSE", "rebalanc" and "index review": no hits.

## Dates (sources)
- MSCI: "All changes will be implemented as of the close of February 28, 2025" (MSCI press release, Feb 2025 review);
  the reviews are in Feb, May, Aug and Nov and implement at the close of the month's last business day.
  https://www.msci.com/eqb/pressreleases/archive/MSCI_Feb25_QIRPR.pdf (MSCI's review calendar lists effective dates
  such as 1-Sep-2027 and 1-Dec-2027: https://www.msci.com/eqb/pressreleases/archive/ir_dates.pdf)
- Nifty 50: niftyindices.com lists the effective date as "Semi-annually - Last working day of March and September";
  5paisa on the Sep 2026 change: effective "after the close of trading on September 29" (so funds trade the close of
  the day before the last working day). https://niftyindices.com/resources/index-rebalancing-schedule ,
  https://www.5paisa.com/news/bse-to-join-nifty-50-wipro-to-exit-from-september-30-in-index-rejig
- FTSE: additions "effective June 22, 2026" (a Monday), i.e. traded at the close of the third Friday of the review
  month (Angel One). Sensex: "Sensex Rejig On Monday" in June 2025 (Outlook Business), again the third Friday's close.
  https://www.angelone.in/news/market-updates/tata-capital-lenskart-groww-meesho-icici-prudential-amc-and-lg-electronics-india-added-to-ftse-all-world-and-all-cap-indices-effective-june-22-2026 ,
  https://www.outlookbusiness.com/markets/sensex-rejig-on-monday-bel-trent-to-attract-over-700-mn-inflows-nestle-indusind-bank-to-exit
- The engine computes these from the trading calendar (unit-tested on 2025). Holidays and one-off shifts mean a date
  can be off by a day; `--events FILE` replaces any label's list if better dates are found.
Size: MSCI's Aug 2026 rebalance drew "$4.2 billion" in the closing auction, about 30 times the average, and 60 of 210
auction stocks touched their price bands (5paisa, https://www.5paisa.com/blog/msci-rejig-cas-turnover). A Business
Standard headline put inflows into Trent and BEL at about $700 million on the June 2025 Sensex rejig. These are stock-level
facts; whether the index's last hour moves more is exactly what is not known, because the flows into and out of
index members partly offset.

## Step 1: index pre-check (decides everything)
```
opt_engine rebal-study --cache data/cache/nifty_5y.bin  --split 20250101 --lot 65 > results/hunt/round10_rebal_nifty.json
opt_engine rebal-study --cache data/cache/sensex_upx.bin --split 20250101 --lot 20 > results/hunt/round10_rebal_sensex.json
```
About 50 event days in the NIFTY file (2021-11 to 2026-11), about 10 in the SENSEX file. The window is 14:30 ->
15:29, read from the synthetic index (median K + C - P, strikes fixed at 14:30) so the days after the 3-Aug-2026
closing auction are measured the same way. Check `event_days` against any published dates you can reach.
Gate: `rv_bps/event_vs_month_end/all` ratio >= 1.4 with Welch t >= 2.5 (the month-end control keeps turn-of-month
flows out), the `is` and `oos` ratios both >= 1.2, and `rv_bps/event_vs_other/all` ratio >= 1.4. `move_bps` cells are
reported alongside. If the gate fails, log it and stop.

## Step 2: the option trade (only if Step 1 passes)
`straddle_buy/any_event/all`: buy the ATM call and put at the 14:30 close, sell both at 15:29 (1 lot, costs as in the
other round-10 specs; a NIFTY ATM straddle with an hour left is roughly ₹5-15k a lot outside expiry). Pass: mean ₹ a
trade > 0 with t >= 2, positive in `is` and `oos`, worst >= -₹3,000, SENSEX same sign. The per-label cells (msci, ftse,
sensex, nifty) are context only; picking the best label afterwards is data snooping.
Honest limit: about 8 event days a year, so even a real edge is an add-on to another book; it cannot reach 3 % a month
alone unless it averages about ₹4,500 a trade.

## Pass bar (unchanged)
₹1 lakh, 1 lot, risk 1-2 % a trade, daily stop -3 %, weekly -5 %; OOS >= 3 %/month, t >= 2, worst day >= -3 %, no week
below -5 %, neighbours positive, SPA p <= 0.10.
