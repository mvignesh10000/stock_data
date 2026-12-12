# risk_fly_capital: what the full expiry-day fly needs, for reference

**Base strategy:** S3 / Strategy B fly, r15 results (results/r15/grid.json, 2021-11 → 2026-11, 1 lot).

**Finding (computed from r15, no new run):** capital needed = max(peak margin 2026, −worst day / 3 %, −worst week / 5 %).

| config | net 5 y | in sample (<2024-07) | OOS (≥2024-07) | worst day | margin 2026 med / max | capital needed | %/month on it |
|---|---|---|---|---|---|---|---|
| ₹3 wings, overall SL 3000 | ₹1.28L | ₹50k | ₹78k | −₹3.9k | ₹1.47L / ₹2.12L | ₹2.12L | 1.0 % |
| w200, SL 3000 | ₹1.09L | ₹35k | ₹74k | −₹4.2k | ₹1.36L / ₹1.47L | ₹1.47L | 1.2 % |
| w100, SL 3000 | ₹64k | ₹40k | ₹24k | −₹4.5k | ₹1.29L / ₹1.40L | ₹1.50L | 0.7 % |
| w200, SL 2000 | ₹40k | ₹36k | ₹4k | −₹3.1k | ₹1.36L / ₹1.47L | ₹1.47L | 0.4 % |

**Read:** the fly's "+2 %/month" is per ₹1 lakh of P&L basis, not per rupee it ties up. On the capital it really needs it earns
about 1-1.2 %/month. Tightening the overall stop to ₹2,000 cuts the worst day but wrecks out-of-sample profit (stopped out by noise).
With ₹1.5L the w200 / SL 3000 fly fits all limits (worst day −2.8 %). With ₹1L only one-sided structures fit (risk_halffly).

**Parameters to sweep:** none; re-run only if a live SPAN check differs from the engine model by more than 10 %.
