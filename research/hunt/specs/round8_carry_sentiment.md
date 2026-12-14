# round8_carry_sentiment (risk specialist; written for round 7, run in round 8): is the carry that Nifty options quote a sentiment gauge?

## Why this is a new source of edge
The options quote a forward every minute: F = K + C - P near the money. Its premium over spot, the implied carry
c = ln(F/S) / T (annualised %), should sit near the funding rate minus dividends. When it sits above that, option and
futures buyers are paying up to be long; when below, they pay to be short. That is a crowd-positioning gauge we can read
from data we already have, every day, with no NSE archive.
Round 4's synthetic_lead used only the FAST part of the same forward (deviation from its own 30-minute median, next 1-15
minutes). Round 7's static_arb used one-minute no-arbitrage breaks, which were quote noise. This spec uses the SLOW part: the level vs its 60-session history, the day-on-day change, and the 09:20 -> 12:30
drift, against returns over the next hours and the next day. No round has tested that.

## Sources (and counter-evidence)
- Thenmozhi (IIT Madras), "Futures Trading, Information and Spot Price Volatility of NSE-50 Index Futures Contract", NSE
  research paper 59 (2002): "The futures returns lead the spot index returns by one day and this relationship is robust."
  Read from the paper's abstract. Old data (late 1990s to 2001); markets are far faster now, so it may be arbitraged away.
- "Investor sentiment and futures market mispricing", Finance Research Letters (2023, ScienceDirect S1544612323009315):
  "Overly optimistic sentiment induces futures market overvaluation". Abstract only; the abstract does not name the market
  and says nothing about later returns, so it supports "carry measures sentiment", not "carry predicts".
- "Index futures mispricing: a multi-regime approach to the NIFTY 50 Index futures", Managerial Finance 50(12) (2024):
  daily 2008-07/2023, mispricing moves with NIFVIX, open interest changes and index return, in three regimes. Abstract only.
- Khan (2022), Journal of Mathematics (Wiley, 10.1155/2022/2164974): Nifty spot and futures are cointegrated at 1 minute
  and the SPOT does the correcting. Counter-evidence for an intraday edge in the gap itself; the daily level is untested.
Nothing found shows an option buyer profiting from this in India. That is why the gate comes first.

## Known traps, stated before any test
- Dividends: Nifty dividends bunch in June to September and pull the carry down. The 60-session z-score takes most of
  that out; the change and intraday-drift signals are not affected by it.
- Expiry roll: the reading uses the nearest expiry at least 5 calendar days away, so it never reads a 0-2 day contract
  (where T is tiny and c is noise). The day-on-day change and the intraday drift are only computed when both readings use
  the same expiry.
- Stale quotes: F is the median of 3 strikes (ATM and +-50), each needing a call and a put price at that minute.

## Data
`research/sim` store only (NIFTY chains and 1-min spot, 2021-11..2026-11). Sensex has history from 2025-09 only, so it is
not used for the gate; if a cell passes, run the same script on a Sensex store as a sign check.

## Step 1: gate (no trades, no costs)
```
python3 research/hunt/round8_risk_study.py     # writes results/hunt/round8_risk_study.json ("carry" section)
```
Signals: z_c (15:15 carry, z vs previous 60 sessions), d_c (15:15 carry minus previous day's, same expiry),
i_c (12:30 carry minus 09:20 carry, same expiry).
Targets (index, bps): r_gap 15:15 -> next 09:20, r_c2c 15:15 -> next 15:15, r_next_sess next 09:20 -> 15:15,
r_pm 12:31 -> 15:15 (i_c only).
**Pass:** in-sample (before 2025-01-01) top-minus-bottom quintile spread >= 25 bps (8 bps for i_c -> r_pm) with |t| >= 2.5,
and out-of-sample spread of the same sign and at least half the size. 7 tests; any pass also goes through
`research/hunt/round3_snoop.py` with all 7 counted. If none passes, stop and record "carry level is not a signal".

## Step 2: option trade (only for a passing test)
```
python3 research/hunt/round8_risk_study.py --step2 carry   # writes results/hunt/round8_risk_sim.json
```
Direction is fixed by the in-sample sign. Top quintile -> buy 1 lot ATM CE (or PE if the sign is negative), bottom
quintile -> the other side, on the first expiry after the exit day. Entry/exit: r_gap 15:15 -> next 09:20; r_c2c
15:15 -> next 15:15; r_next_sess next 09:20 -> 15:15; r_pm 12:31 -> 15:15. Whole-position stop ₹1,000 and ₹1,500
(1-1.5 % of ₹1 lakh). Premium only, so margin is about ₹6-12k.

## Risk limits (₹1 lakh)
- Per trade: stop ₹1,000-1,500. An overnight hold cannot be stopped at the open, so the real worst case is the gap.
  The daily-limit check (no day below -3 %) decides it; if only that check fails, the pre-declared fix is a 1-lot debit
  spread (buy ATM, sell 100 points OTM, same expiry), which caps the loss at the debit.
- At most one position at a time; weekly cap -5 % (₹5,000) via risk_overlay.py.
- Pass bar as for every round: OOS >= +1 %/month with t >= 2, margin <= ₹1 lakh, no day < -3 %, no week < -5 %,
  neighbouring stop sizes positive, SPA p <= 0.10.
