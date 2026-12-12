# trader_zero_hero: expiry-day afternoon cheap option buying

**Strategy.** On NIFTY expiry day, buy one cheap OTM option in the afternoon and let it run to a multiple or a 50 % stop.
Small fixed risk, big payoff when the afternoon moves; fits ₹1 lakh easily.

**Sources and credibility.**
- Hero-zero rule, verbatim (u/Exact-Equipment5051, r/NSEbets, reddit.com/r/NSEbets/comments/1n9pdw5): "whatever is the
  trend from morning overall buy opposite of that. Option value should be under 20, SL at 50%, Lots limited, Risk reward
  minimum 1:3 or 1:4"; entry "around 2" or 12:30-13:20.
- u/Aero_acee (r/IndiaAlgoTrading, May 2026, reddit.com/r/IndiaAlgoTrading/comments/1tl90vw): expiry days only, first
  entry after 2 PM, "25% SL and 100% TP". He sells this algo (promotional).
- Against: a former FPI options trader in the same threads ("win rate below 40 %, expectancy around −30 bps");
  u/jubeb19's 6-month test of 2 PM entries ("pure bet no edge"). Low prior: tested because it is cheap and asymmetric.
- Market-structure change: from 7 Dec 2026 expiring index options stop at 15:30 and settle on the 15:00-15:30 VWAP of the
  index constituents (Zerodha Z-Connect note; also reported by Kotak Neo and Free Press Journal, 7 Dec 2026). Our data
  are all from before it, so exits are at 15:10 to stay clear of the new last half hour.

**Underlying.** NIFTY weekly, expiry day only (trading days to expiry = 0).

**Entry.** At `entry`, compare NIFTY with its 09:20 level. `fade` buys a PE after a rise (CE after a fall); `trend` buys
with the move. Strike: OTM option of that type with premium closest to `prem`.

**Exit.** Stop at 50 % of entry premium (checked on 1-minute lows), target at tgt × entry premium, else 15:10.

**Sizing for ₹1 lakh.** 1 lot: ₹650-1,300 outlay, max planned loss ₹325-650 a day.

**Parameters swept (24 configs).** side {fade, trend} × prem {10, 20} × entry {13:00, 13:30, 14:00} × tgt {3×, 4×}.

**Run.** `python3 research/hunt/trader_sim.py ZH`, then score with risk_overlay.py.

**Out-of-sample protocol.** Pick on < 2024-07-01; report OOS once and the 2× slippage rerun. Cheap options carry wide
spreads, so a pick that doesn't survive 2× slippage is rejected.
