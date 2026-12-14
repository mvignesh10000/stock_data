# round10_value_area (trader specialist): Market Profile "80 % rule" on Nifty

## Why this is new
Closest past ideas: gap fade / gap-and-go (rounds 1-2, 7: the reference is yesterday's close), round6_round_levels (fixed
round numbers) and the ORB specs (today's first range). This spec's reference is **yesterday's value area**: the price
band where Nifty spent 70 % of its time (TPO profile), and the trigger is **acceptance back inside it** (two 30-minute
closes inside after opening outside). No round used time-at-price, a value area or Market Profile (grep of all 77 specs).

## The rule and what is known about it
J. Dalton's "Mind Over Markets" (Market Profile): when the market opens outside the previous day's value area, then
trades back inside for two consecutive half-hour periods, it tends to cross to the other side of the value area.
- NexusFi Academy, "The 80% Rule": rule as above, target the opposite value-area edge; the "80 %" is from Dalton
  Capital's Profile Reports (1987-91), "a heuristic, not a verified constant". One trader's ES test (~1,000 days): of 23
  days that met a loose version, 20 reached the far edge (~87 %), but with strict rules 5 of 8 (62 %) and from above 6 of
  12 (50 %). https://nexusfi.com/a/concepts/80-percent-rule
- Used on Nifty by Indian Market Profile traders, e.g. marketcalls (https://www.marketcalls.in/futures-and-options/nifty-market-profile-4-day-balance.html)
  and TradingView's "80 Rule by EV" script (https://www.tradingview.com/script/obF1eDaW-80-Rule-by-EV/).
The missing piece in every source: how often price would cross the same distance anyway. This spec compares against that.

## Data
`data/r13/idx_min.parquet` only (Nifty 1-min 2015 on; no volume needed, TPO counts time).

## Part A: index gate
```
python3 research/hunt/round10_trader.py va
```
Yesterday's profile: 13 periods of 30 minutes, bins of 0.02 % of the close (>= 1 point), POC = bin with most TPOs, value
area grown from the POC one bin at a time on the heavier side until it holds 70 % of TPOs (VAL, VAH).
Signal: today opens above VAH (side short, target VAL) or below VAL (side long, target VAH), and two consecutive
30-minute period closes are inside the value area; trigger at the second close, earliest 10:15, latest 13:15, one a day.
Outcome to 15:15: hit (target touched) and F = signed return in bps, exiting at the target on first touch, else 15:15.
Control: days that opened inside value; at each period close 10:15-13:15 inside value, toward the farther edge, same
hit/F rule. Each signal's excess = its hit (F) minus the control mean in the same cell (signal distance to target,
in-sample quintile x before/after 11:15).
**Pass:** IS 2015-24 excess hit >= +10 points with t >= 2.5, mean F >= 10 bps with t >= 2.5 and excess F > 0;
excess hit and F positive in 2015-20, 2021-24 and OOS 2025-26. The raw hit rate (to compare with "80 %") is reported.

## Part B: options (only if Part A passes)
```
python3 research/hunt/round10_trader.py grid va
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round10_value_area.jsonl --out results/hunt/raw/round10_value_area.json --with-daily
python3 research/hunt/round10_trader.py score va
```
At the trigger time (one config per 30-minute slot and side, joined per cell) buy the ATM option toward the target, or an
ATM debit spread 100 wide; stop Rs 1,000 / 1,500; with and without a Rs 1,500 profit target; exit 15:15. 8 cells.

## Risk limits and pass bar (Rs 1 lakh)
One trade a day, premium only (margin about Rs 5-15k), stop 1-1.5 %. Standard bar as in every round: IS pick, OOS
>= +1.5 %/month with t >= 2, worst day > -3 %, week > -5 %, neighbours positive, SPA_c p <= 0.10 over 8 cells.
