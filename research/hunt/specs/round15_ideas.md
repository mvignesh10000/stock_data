# round15 (session-designed): five ideas from families not in TESTED_FAMILIES.md

Common design: index-level gate first (q = ln(realised / VIX-implied) over the window, or signed return), IS ..2024-12 with halves, OOS 2025-01 on,
Newey-West t with the usual controls (ln VIX, ln yesterday's realised, |gap|). Gate bars as round 13 (q diff >= 0.06 with t and NW t >= 2.5, same sign
in both IS halves and OOS; direction >= 15 bps t 2.5). Only a passed gate goes to the options stage (engine batch-sweep, SPA_c, margin <= Rs 1 lakh).
Tests counted: A 4 (2 targets x 2 windows), B 3, C 3, D 6 (3 entry times x 2 targets), E 2 -> 18; clean bar |t| >= 3.0.

A. nikkei_lead (Asia lead, same day): Tokyo closes 11:30 IST, so the Nikkei 225 close-to-close return of day D is known at 11:30 IST. Signal = Nikkei return
   minus beta x S&P return of the previous US session; targets: Nifty 11:30 -> 15:15 signed return and |return| over implied. Why new: TESTED_FAMILIES lists
   S&P and Europe only; "Asian session leads" was dropped for lack of intraday data, but the daily close is a clean 11:30 IST observation (FRED NIKKEI225).
B. macro_shock (cross-asset vol cue): prior-day absolute changes of WTI crude, US 10-year yield and USD/INR (FRED, daily), z-scored on a trailing year, summed
   -> q. Why new: the file records USD/INR, crude, yields as tested only through the residual-gap direction idea; as volatility cues they were never run
   (only VIX).
C. holiday_calm: sessions before a market holiday or long weekend (holidays inferred from calendar gaps) and the first session after one -> q (target sell side:
   low participation lowers realised vs a VIX that is smooth). Why new: pre-holiday was tested as direction/flows and non-trading-day flies, never as a
   same-session q target.
D. calm_morning_sell (intraday persistence): at entry E in {10:30, 11:15, 12:30}, signal m = ln(realised 09:20..E / VIX-implied over the same minutes); calm = IS bottom
   tercile; target q_pm = realised E..15:15 / implied. Why new: all vol-timing specs used previous-day or pre-open information; the same-day morning realised
   level has not been used to decide a mid-session premium sale (time-of-day tests were unconditional).
E. results_season: sessions from the 15th to month-end of Jan, Apr, Jul, Oct (corporate result weeks) -> q. Why new: heavyweight gap flagged single news events;
   the seasonal density of earnings news is a calendar variable never tested.
