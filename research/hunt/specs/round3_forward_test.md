# round3_forward_test: a pre-registered paper test before any real money

Owner: risk specialist, round 3. This is a protocol for the user's own AI Trader app on paper. Nothing here places
orders, and nothing is sent to the app by this research.

## Why a forward test now
Two rounds of backtests show the same pattern: the near-misses earn +1 to +2.4 %/mo, but each rests on a few dozen
trades, and round2_why showed that the public sources' profits came from fill and cost assumptions, not from the
signals. Another backtest can't settle that. Only live quotes can measure what a fill really costs on expiry day.
So the next useful evidence is a small, rule-bound paper run that measures fills, with the decision rules written first.

## Candidates (pick by round-3 results; decided by these rules, not by preference)
1. If round3_hedged_book passes: the Nifty call book. Otherwise the Nifty expiry-day trend buy alone
   (R2B nifty d0 t1230 z0.7 itm1 sl35), the best plateau-stable result so far, premium-only margin.
2. If round3_capped_spread passes: its last walk-forward pick, frozen. Otherwise the Nifty call capped spread
   k1 lsl30 sl1000 settle, frozen as the plain reference.
No parameter changes during the test. If a rule must change, the test restarts from zero.

## What the app logs for every signal (Upstox live data)
Signal time; the engine's intended price; best bid, best ask and last price for every leg at that minute; the paper fill
price; exit reason; P&L after Rs costs. This gives the real spread and slippage against the engine's 0.5 % entry and
1 % stop assumptions.

## Stop rules (any one ends that candidate)
- Any day below -Rs 3,000 (3 %) on paper, or cumulative paper P&L at or below -Rs 6,000.
- Median measured slippage above 2x the engine's assumption after 8 trades.

## Decision after 16 expiries (about 4 months)
Continue to real money at 1 lot only if all hold: paper P&L > 0 after costs; median measured slippage at or below the
engine's assumption; and the backtest, re-run with the measured slippage, is still >= +1.0 %/mo with no limit breach.
Sixteen trades can't prove an edge. They can disprove the fills, which is the most likely way these strategies fail.
The real-money decision is the user's own; this spec only says what the evidence must show first.

## Data step worth doing in parallel
The Sensex cache starts 2025-09, which is why every Sensex check has ~60 trades. If older Sensex weekly 1-minute option
data can be added to the store (older Friday expiries, lot 10/15/20 by date), the Sensex twins become a real second
sample.
