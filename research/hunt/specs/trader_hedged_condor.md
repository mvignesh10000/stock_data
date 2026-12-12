# trader_hedged_condor: intraday delta condor with a fixed ₹ stop and target per lot

**Strategy.** Sell about 0.20-delta CE and PE, hedge with about 0.07-delta wings, one trade a day, exit on a small fixed
₹ stop or target. A "hedged strangle" that fits ₹1 lakh margin on non-expiry days.

**Source.** u/ProfessionalPark8990, r/IndiaAlgoTrading, 2026 (reddit.com/r/IndiaAlgoTrading/comments/1uy1jg2). Unverifiable,
no P&L; goal stated as 2 %/month. Verbatim points: fixed entry time "like 0950"; stop ₹250 per lot on the sold premium,
target about ₹300 per lot; exit the hedges with the shorts; one trade a day; "on Mondays and Tuesdays, shift to next week
expiry"; monthly money stop. Related ideas: the 20-delta monthly strangle (u/suprasauceJZ, r/IndiaOptionsSelling, Dec 2026)
and the BANKNIFTY 16-delta condor (u/hello_world4004, low credibility). VIX 13-18 band from the 9:20 straddle blogs
(quintalmind, Apr 2026).

**Prior from this repo.** Round 10 found no intraday non-expiry selling that survives costs. What is new here is the exit
(₹250/₹300 bracket on the whole position) and delta-based strikes; judge it on that.

**Underlying.** NIFTY weekly, current expiry, on the listed trading days to expiry (the next-week shift isn't testable for
2021-24: the Dhan next-week chain has only ATM ± 3, so we skip days with 0 days to expiry instead).

**Entry.** 09:50: buy the `wd`-delta CE and PE wings first, then sell the `sd`-delta CE and PE (delta from each option's own
implied vol, Black-Scholes, r = 0). Skip the day if any strike is missing or a short equals its wing.

**Exit.** Close all four legs when the open P&L reaches −sl or +tgt ₹ (1 lot), else at 15:15.

**Sizing for ₹1 lakh.** 1 lot. Planned loss ₹250-400 a day, far inside −₹3,000; gap risk is nil (intraday).

**Margin estimate.** Two hedged shorts on a non-expiry day: about ₹70-90k (2 % exposure on each short + hedged SPAN);
the simulator records it per day.

**Parameters swept (72 configs).** sd {0.15, 0.20, 0.25} × wd {0.05, 0.07} × (sl, tgt) {(250, 300), (400, 300), (250, 500)} ×
days-to-expiry {2-4, 1-4} × VIX filter {none, 13-18}.

**Run.** `python3 research/hunt/trader_sim.py HC` then `python3 research/hunt/risk_overlay.py results/hunt/trader_sim.json`.

**Out-of-sample protocol.** Pick on < 2024-07-01 only; report that config's ≥ 2024-07-01 result once, its 2× slippage
rerun (`--slip2 --only`), and whether the 0.15/0.20/0.25 neighbours agree. With an expectancy of a few hundred rupees a
trade, costs decide this: report gross (zero slippage) too if it fails.
