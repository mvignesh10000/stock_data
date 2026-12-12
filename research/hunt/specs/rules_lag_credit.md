# rules_lag_credit: sell where the live spot has run away from the running settlement average

**Rule exploited.** Same as rules_avg_credit (15:00-15:30 VWAP settlement; circular HO/47/11/11(3)2025-MRD-POD2/I/23843/2026).

**Edge.** Inside the window the settlement is anchored to bars already printed. If at 15:12 the index is 25 points above the
average of 15:00-15:12, the settlement will lag the spot by roughly (bars seen/30) × 25 points even if spot stays put. A call
struck at the spot then looks at-the-money on the screen but is out-of-the-money against settlement. Reddit and Zerodha Q&A
threads describe exactly this ("ITM after 3 pm but expired worthless"), i.e. some flow still prices off spot.

**Rules (`mode: lag_credit`):**
- Scan 15:06-15:25; trade only after at least 5 window bars and when |spot − running average| ≥ lag_pts.
- Side: calls if spot > average, puts if below. Short strike = first strike beyond spot (`short_ref: spot`) or beyond P + z·sd
  (`short_ref: proj`); long = short ± 50. Credit ≥ 2 pts, max loss filter, margin ≤ ₹1 lakh. Hold to settlement.
- Sizing 1 lot; margin about ₹70k.

**Sweep (18 configs, ids `lag`):** lag_pts {10, 20, 30} × (spot, z0) / (proj, z0) / (proj, z0.5) × max_loss {₹3,250, ₹2,000}.

**Data / run / OOS:** as rules_avg_credit (same batch file, `--date-to 20260731`). Report trade count per year: lags of 20-30
points may be rare, and a config with fewer than 25 in-sample trades is not evidence.
