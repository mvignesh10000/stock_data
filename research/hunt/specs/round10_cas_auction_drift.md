# round10_cas_auction_drift: does the new closing auction lean one way, and can a 15-minute option trade collect it?

Owner: rules specialist. Status: spec + engine support (`opt_engine cas-study`, unit-tested), not yet run.

## Why this is new
Closest past ideas: round2_settle_hold (holding expiry trades into the 15:00-15:30 settlement average) and
round5_intraday_drift (the 09:20-15:15 drift of continuous trading). Both used a closing mechanism that no longer exists.
From 3 August 2026 the official close of every F&O stock, and so of NIFTY and SENSEX, is set by a closing auction
that runs after continuous trading stops at 15:15. The signal here is the imbalance of that auction (the jump from the
last continuous print to the auction close), a price-setting step that did not exist in rounds 1-9 (checked
HANDOFF.md, LEADERBOARD.md and every spec for "auction", "CAS" and "15:15": no hits).

## The rule (sources)
- Sharekhan's CAS guide (a broker blog, not the circular itself): continuous trading in F&O stocks ends 15:15;
  15:15-15:20 no orders while the reference price is set; 15:20-15:25 limit and market orders with an indicative price;
  15:25-15:30 limit orders only, closing "at a *random time* between 3:28 and 3:30"; matching 15:30-15:35; ±3 % band
  around the 15:00-15:15 VWAP; "derivative (F&O) trading continues until 3:40 PM"; "the reference for mark-to-market
  and final settlement is now the auction price". Phase 1 began 3 August 2026.
  https://www.sharekhan.com/financial-blog/blogs/closing-auction-session-cas-explained-a-comprehensive-guide
- m.Stock: CAS was introduced "for F&O eligible stocks in the cash market earlier in August" (2026).
  https://www.mstock.com/articles/msci-rebalancing-india-closing-auction-system
- I could not open the BSE CAS FAQ (the PDF failed to load) or any NSE circular (archive blocked), so the timings
  rest on broker write-ups that agree with each other.

## Evidence the auction leans one way (weak, small samples)
- Tradetron (a trading-platform blog), 25 auction sessions 3 Aug-4 Sep 2026 against 81 pre-CAS sessions: the move from
  15:13 to the official close had median 33.9 points (14.6 before), mean 49.8 (19.1), over 50 points on 32.0 % of days
  (6.2 %). "18 of 25 auction moves were upward (72%, mean +26 points) while NIFTY fell 678 points". The authors call it
  unexplained and note it weakens to 13 of 20 once the first week is dropped. https://tradetron.tech/closing-auction/
- Multibagg (social posts and broker notes it says are unverified): first four CAS sessions averaged about +0.42 %
  between 15:15 and the close; 3 Aug about +201 points.
  https://www.multibagg.ai/market-pulse/articles/cas-impact-nifty-minute-data-cmsz40wuh4ik30zqmuw8gjlbj
- A plausible reason (my inference, not tested anywhere I found): domestic mutual-fund and passive buying is placed at
  the close and now meets one auction instead of 15 minutes of continuous trading. The counter-case: options keep
  trading from 15:14 and the indicative auction price is public from 15:20, so any known lean should already be in the
  15:14 option prices. The test below enters at 15:14, before the freeze, so it measures exactly that.

## Step 1: data check and index pre-check (decides everything)
```
opt_engine cas-study --cache data/cache/nifty_5y.bin  --ctrl-from 20250101 --half 20261001 --lot 65 --daily-out results/hunt/raw/round10_cas_nifty_daily.json  > results/hunt/round10_cas_nifty.json
opt_engine cas-study --cache data/cache/sensex_upx.bin --ctrl-from 20250901 --half 20261001 --lot 20 --daily-out results/hunt/raw/round10_cas_sensex_daily.json > results/hunt/round10_cas_sensex.json
```
- Data check first: `frozen_share.post` should be near 1 (the printed index does not move 15:16-15:29 after the CAS
  start) and `frozen_share.pre` near 0. If `post` is low, the vendor's minute file does not show the freeze: say so and
  stop (the option bars may still be right, but the window is then not what this spec assumes).
- The auction move is read from the options themselves (median of K + C - P over three strikes fixed at 15:14), so no
  official close is needed; the tradetron tick study found option prices "within ±2 points of the eventual
  settlement" from 15:27. The minute file ends at 15:29, before the random close and the 15:35 print, so the last
  minute is a proxy for the auction price.
- Gate (NIFTY, `auction_bps/non/post_x1w`, i.e. without the launch week): mean >= +5 bps (about 12 points) with
  t >= 2.5, positive in both `post_h1` and `post_h2`, and the pre-CAS control `auction_bps/non/pre` below +2 bps.
  SENSEX `auction_bps/non/post_x1w` must have the same sign (t not required). A mean <= -5 bps with the same
  conditions turns the trade to the put side. Report the `exp` cells too (expiry days are only about 17 per index).

## Step 2: the option trade (only if Step 1 passes)
Read from the same output, cells `call_spread/non/post_x1w` (or `put_spread` on the put side): buy the ATM call and
sell the call 2 strikes higher (100 points NIFTY, 200 SENSEX) at the 15:14 close, sell both at 15:29. 1 lot, slippage
0.5 % a leg (min ₹0.05), ₹20 an order, STT 0.15 % of sold premium, 0.06 % fees. `call_buy` / `put_buy` are reported
for context; the spread is the one traded because its loss is capped near ₹3,000 a lot.
Pass for this spec: mean ₹ a trade > 0 with t >= 2 on NIFTY, `pos` >= 0.55, `worst` >= -₹3,000, both halves positive,
`pct_of_1l_per_month` >= 3, SENSEX same sign. SPA (`round3_snoop.py` on the daily file, `--match '/non/post$'`)
across the 4 drift arms: p <= 0.10.
Honest limit: there are only about 80 CAS sessions (Aug-Nov 2026), so there is no in-sample / out-of-sample split.
A pass makes this a paper-trade candidate to watch forward, not a Tier 1 result.

## Pass bar (unchanged)
₹1 lakh, 1 lot, risk 1-2 % a trade, daily stop -3 %, weekly -5 %; OOS >= 3 %/month, t >= 2, worst day >= -3 %, no week
below -5 %, neighbours positive, SPA p <= 0.10.
