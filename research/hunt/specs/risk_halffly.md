# risk_halffly: one-sided expiry-day credit spread (half of the Strategy B iron fly)

**Base strategy:** S3 / Strategy B, the expiry-day NIFTY iron fly (r15: about +₹2.1k/month per lot, worst day −₹3.9k, margin up to ₹2.1L).

**The change and why.** The fly can't fit ₹1 lakh at any wing width. NSE charges exposure margin (about 1.92 % of notional)
plus SEBI's extra 2 % expiry-day ELM on *every short index option lot*, hedged or not (NSE Clearing margins page; Zerodha
support: "even if your position is hedged"). At NIFTY 25,900 × lot 65 that is about ₹66k per short lot, so any 2-short
structure (fly, condor, strangle) needs at least ₹1.32L on expiry day before SPAN. Engine model: fly w100 ₹1.39L,
w200 ₹1.45L, ₹3-wing ₹2.1L. A one-short structure fits: ATM credit spread ≈ ₹66k + width × 65 × 1.03 → w100 ₹73k,
w150 ₹76k, w200 ₹79k. In the engine the fly's two sides already stop independently (leg SL, partial square-off), so each side
should carry roughly half the fly's P&L and roughly half its worst day (target ≤ −₹2.5k).

**Rules (one trade a day, NIFTY weekly expiry day only, `dte [0]`):**
- 09:20: sell 1 lot ATM PE (put side) or ATM CE (call side); buy 1 lot of the same type as the wing.
- Wing: ₹3 premium (B's), or 100 / 150 / 200 points beyond the short.
- Short leg stop: 50 % (B) or 30 % above entry premium; on a stop only the short exits, the wing stays to the exit time (engine/B behaviour).
- Overall MTM stop ₹1,500 or ₹2,500; no re-entry after 14:30.
- Time exit 15:15 or 14:45 (before the last-30-minute settlement window).
- "both" = the full fly with the same settings, as the control (it will not fit ₹1L; it shows how much of the fly each half keeps).

**Sizing for ₹1 lakh:** 1 lot (65). Max structural loss = (width − credit) × 65; the overall stop must keep a day under −₹3,000 including slippage.

**Margin estimate:** ₹73-80k (engine model, NIFTY 25,900). Check live: public SPAN calculator, 1 lot ATM short + wing, expiry day; report the gap to the engine's `margin` column.

**Parameters to sweep (pre-declared, 96 configs):** side {put, call, both} × wing {prem3, w100, w150, w200} × leg SL {50, 30} × overall SL {1500, 2500} × exit {15:15, 14:45}.

**Run (Strategy env, 5-year NIFTY cache):**
```
python3 research/hunt/risk_grid.py
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/risk_halffly.jsonl --out results/hunt/risk_halffly.json --with-daily
python3 research/hunt/risk_overlay.py results/hunt/risk_halffly.json --kill 4000
```

**Out-of-sample protocol:** choose only on in-sample (before 2024-07-01): best IS %/month among configs with IS worst day ≥ −3 % and peak margin ≤ ₹1L. Report that config's OOS (2024-07-01 → 2026-11) once, plus the full table. Also report the put/call split by year (NIFTY's up-drift may favour the put side; check it holds in 2022 and 2026).
