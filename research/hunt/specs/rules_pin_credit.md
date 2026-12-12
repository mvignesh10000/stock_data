# rules_pin_credit: expiry pinning to the largest open-interest strike

**Rule exploited.** One weekly expiry per exchange (NIFTY on NSE, Tuesday; SENSEX on BSE, Thursday; SEBI Oct-2024 framework and
NSE/BSE expiry-day circulars, Sept-2025) concentrates expiry-day open interest in one contract a day, and the 30-minute VWAP
settlement window (circular above) makes the last hour's hedging flows decide the payoff. Classic pinning (Ni, Pearson,
Poteshman 2005, US single stocks) says hedging of large OI pulls the close toward heavy strikes.

**Evidence quality.** Weak. Indian sources are retail blogs: "close within ~50 points of Max Pain about 35-45 % of the time"
(niftypapertrade.in, no method given); a Facebook post claims a 39-expiry check in 2026. Treat as a hypothesis; the control
is `avg_credit` at the same time without the OI condition.

**Rules (`mode: pin_credit`):**
- Scan 14:00-14:45 (or 14:45-15:00). K* = strike within ±6 steps of ATM with the largest call + put OI.
- Trade when |spot − K*| ≤ pin_max_dist: spot below K* → sell a put spread below spot; above → sell a call spread above.
  Short strike via the projection (P = spot before 15:00, sd covers the whole window), z {0, 0.5}; long ± 50; credit ≥ 2.
- Hold to settlement. 1 lot, margin about ₹70k.

**Sweep (12 configs, ids `pin`):** window {14:00-14:45, 14:45-15:00} × pin_max_dist {25, 50, 100} × z {0, 0.5}.

**Pre-check (in `pin` of results/hunt/rules_settle_study.json).** Report how often the settlement proxy lands within 25 / 50 points of the 14:30 K* versus within the same distance
of the 14:30 ATM strike (the naive control), IS and OOS.

**Data / run / OOS:** as rules_avg_credit. OI in the cache is the 1-minute OI from Upstox/Dhan; if OI is missing on many days,
report how many days were skipped.
