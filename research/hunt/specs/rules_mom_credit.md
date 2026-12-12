# rules_mom_credit: does the day's move carry into the settlement window?

**Rule exploited.** Settlement on the 15:00-15:30 average (circular HO/47/11/11(3)2025-MRD-POD2/I/23843/2026) turns the last
half-hour's direction straight into expiry P&L, and expiring contracts can no longer be traded after 15:30.

**Edge (hypothesis).** "Market intraday momentum": the first half-hour return predicts the last half-hour return (Gao, Han, Li,
Zhou, JFE 2018, S&P 500; Li et al. 2021 found it in 12 of 16 international markets). On Indian expiry days, short-gamma
hedgers chasing the move in the last hour could add to it. If continuation holds, after a strong day the put side (for an up
day) is over-priced relative to where settlement lands.

**Rules (`mode: mom_credit`):**
- At entry time compute r = spot / spot(09:20) − 1. If |r| ≥ mom_thr_pct: `with` sells the side opposite to the move
  (rise → put spread), `against` sells the same side (fade). Short strike beyond P − 0.5·sd (puts) / P + 0.5·sd (calls),
  long ± 50, credit ≥ 2 pts. Hold to settlement. 1 lot, margin about ₹70k.

**Sweep (18 configs, ids `mom`):** entry {14:30, 15:00, 15:15} × thr {0.3, 0.6, 1.0} % × {with, against}.

**Pre-check (in `momentum` of results/hunt/rules_settle_study.json).** Before trusting option results, report corr(r(09:20→15:00), r(15:00→settlement
proxy)) on all trading days and on expiry days, IS and OOS, from the 1-minute index data. No continuation → drop this spec.

**Data / run / OOS:** as rules_avg_credit.
