# risk_overlay: account rules that keep ₹1 lakh inside −3 % a day and −5 % a week

**Base strategy:** any one-trade-a-day sleeve (risk_halffly, risk_halffly_pick, or another specialist's spec).

**The change and why.** Lot size can't go below 1, so position size can't shrink a loss. The limits have to come from the
structure (max loss per trade) and from account rules that stop trading after losses.

**Rules the app must run (precise):**
1. Per trade, before entry: (width − credit) × lots × 65 ≤ ₹3,000 *or* an overall MTM stop ≤ ₹2,500 is armed. Reject the trade otherwise.
2. Margin check at entry: required margin (broker API) ≤ ₹95,000 (keeps ≥ ₹5k for MTM). Expiry day: one short option lot at most.
3. Daily stop: square off everything when the day's realised + open P&L ≤ −₹3,000; no new trades that day.
4. Weekly kill switch: when the week's realised P&L ≤ −₹4,000, no new trades until next Monday (leaves room for one more stopped trade without passing −₹5,000).
5. Two sleeves in one week (e.g. a NIFTY Tuesday trade and a SENSEX Thursday trade) are allowed only if each sleeve's max loss ≤ ₹2,500, so two full losses stay inside −₹5,000.
6. Monthly review, not an automatic stop: if a calendar month ends below −₹6,000, pause the sleeve and re-check its out-of-sample record before restarting.

**Sizing for ₹1 lakh:** 1 lot per sleeve; never two short lots open on an expiry day.

**Margin estimate:** largest single sleeve ≤ ₹80k; sleeves never overlap within a day.

**Parameters to sweep:** weekly kill {3000, 4000, 5000} on every series in results/hunt/*.json (`--kill N`).

**Run:** `python3 research/hunt/risk_overlay.py results/hunt/<file>.json --kill 4000` (prints in-sample %/month and the OOS scorecard; writes results/hunt/risk_overlay.json).
Rule 4 is exact on daily series (it only uses P&L booked before the next day's entry). Rule 3 is enforced inside the engine by the overall MTM stop.
