# trader_ufly: 09:30 hedged straddle with NIFTY-based stop and target, hold the survivor

**Strategy.** A time-based straddle like the classic 9:20 straddle, but the stops and the target are set on NIFTY's own
move instead of on option premium, and run as an iron fly so it fits ₹1 lakh.

**Sources.**
- u/insomniaccapricorn, r/IndianStreetBets, 2022 (reddit.com/r/IndianStreetBets/comments/wqp2r2), unverifiable, before the
  2024-25 rule changes. Verbatim: "Sell Nifty intraday straddles at exactly 9.30 am. 0.25% of underlying as sl, 0.625% of
  underlying as target. When one hits sl, hold the other one with sl at entry."
- The 9:20 straddle family (AlgoTest blog, tradingqna 7 Feb 2025, marketcalls 13 Dec 2023, quintalmind 8 Apr 2026) and
  u/Admirable_Ad_7770's "straddle_1015" book (r/IndiaAlgoTrading, Nov 2026; backtest table only, Sharpe 7.6 is a red flag).
  Premium-% stop versions are already rejected here (round 10); the underlying-% stop is the new element.

**Underlying.** NIFTY weekly, non-expiry days only (two shorts on expiry day need about ₹1.3 lakh+ after the 2 % expiry ELM).

**Entry.** At `entry`: buy CE at ATM + w and PE at ATM − w, sell ATM CE and PE. Record NIFTY S0.

**Exit.**
- NIFTY ≥ S0 × (1 + sl%): close the call side (short + wing). NIFTY ≤ S0 × (1 − sl%): close the put side.
- The surviving short then gets a stop at its entry premium; when it stops, its wing is closed too.
- NIFTY moves tgt% either way from S0, or 15:15: close everything.

**Sizing for ₹1 lakh.** 1 lot. Max loss is about (w − credit) × 65 on a big trend day, so w = 100 keeps the worst case near
the ₹3k day stop; w = 200 does not, and needs the account stop from risk_overlay.

**Margin estimate.** ₹65-80k (simulator records it).

**Parameters swept (16 configs).** entry {09:30, 10:15} × sl {0.25, 0.35} % × tgt {0.625, 0.8} % × w {100, 200}.

**Run.** `python3 research/hunt/trader_sim.py UFLY`, then score with risk_overlay.py.

**Out-of-sample protocol.** Pick on < 2024-07-01; report OOS once, 2× slippage, and the neighbours.
