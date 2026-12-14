# round7_static_arb: can a ₹1 lakh account collect option prices that break their own no-arbitrage floors?

Owner: rules specialist. Status: spec + engine support (`opt_engine arb-study`), not yet run.

## Why this is a new source of edge
Rounds 1-6 (about 60 specs) all bet on a forecast: where the index goes, or whether options are rich or cheap.
None looked for prices that are wrong on their own terms. Some option structures have a payoff that cannot fall below
a fixed floor whatever the index does, so buying one below that floor is a locked-in gain, if the fill is real:

| Arm | Trade | Floor at expiry | Mispriced when |
|---|---|---|---|
| `guts` | buy call K1 + buy put K2, K1 < K2 | K2 - K1 | cost < K2 - K1 |
| `fly_call`, `fly_put` | buy K-w, sell 2 x K, buy K+w | 0 | the fly is offered at a credit |
| `vert_*_lo` | buy the nearer-to-money leg, sell the farther | 0 | the nearer leg is cheaper |
| `vert_*_hi` | sell the nearer leg, buy the farther | -width | the spread costs more than its width |

The `guts` arm has no short leg at all, so its margin is just the premium (about ₹13k for a 200-point pair at 65 a
lot). Flies and verticals are fully hedged; their exchange margin is small but must be checked in a broker margin
calculator before any live use.

The rules angle: India adds an exchange-set cost that a textbook arbitrage ignores. Long options held to expiry and
exercised pay STT, so retail holders of deep in-the-money options tend to sell them in the last hour, which can push
those options below intrinsic. How big that cost is depends on the rule text, and the sources disagree:
- Zerodha's support page (read 2026-12-14): options exercised pay "0.15% of intrinsic value", and option sales pay 0.15 %
  of premium, both "from 1 April 2026 as per Budget 2026-27" (previously 0.125 % and 0.1 %).
  https://support.zerodha.com/category/account-opening/resident-individual/ri-charges/articles/how-is-the-securities-transaction-tax-stt-calculated
- A Lemonn blog post (weaker source) computes the same 0.15 % on the whole settlement value (index x quantity).
  https://lemonn.co.in/blog/knowledge-hub/stt-trap-options-expiry/
The study reports both (`settle_intr`, `settle_value`); on settlement value, holding to expiry costs about 39 points
a leg on NIFTY and no hold-to-expiry trade can work, so the `close` exit (sell before the end) is the one to trust
until the rule is confirmed from the Finance Act text or a contract note.

Prior evidence: Vipul (2009), "Box-spread arbitrage efficiency of Nifty index options: the Indian evidence",
Journal of Futures Markets 29(6), 544-562. Its abstract (RePEc) says profitable box-spread violations after costs were
"quite frequent" but did not persist even two minutes. https://ideas.repec.org/a/wly/jfutmk/v29y2009i6p544-562.html
That is the main counter-evidence: a 1-minute close is not a quote you can hit, and today's NIFTY chain is far more
liquid and more arbitraged than in the paper's sample. The floors themselves are Merton's (1973) pricing bounds,
cited from memory.

## Step 1: study (this is the test; there is no separate signal)
```
opt_engine arb-study --cache data/cache/nifty_5y.bin  --split 20250101 --daily-out results/hunt/raw/round7_arb_daily.json > results/hunt/round7_arb_nifty.json
opt_engine arb-study --cache data/cache/nifty_5y.bin  --split 20250101 --slip 0.01     > results/hunt/round7_arb_nifty_2xslip.json
opt_engine arb-study --cache data/cache/nifty_5y.bin  --split 20250101 --min-edge 3    > results/hunt/round7_arb_nifty_edge3.json
opt_engine arb-study --cache data/cache/sensex_upx.bin --split 20260501 --lot 20       > results/hunt/round7_arb_sensex.json
```
How it works (crates/cli_runner/src/arb_study.rs):
- Every minute from 09:20 to 15:10, it checks every structure on strikes within 10 steps of the money, widths 1-4 steps.
- It reads the mispricing from closes, and every leg must have traded in that minute.
- It fills at the next minute's closes. Every leg must trade then too, and each leg pays slippage of max(0.5 %, ₹0.10).
- Costs: ₹20 an order, STT 0.15 % on premium sold, and 0.06 % for exchange fees, stamp duty and GST.
- Each structure is taken once a day, and at most 3 trades a day for each arm.
- Exits: `close` sells everything at 15:15, or at 15:25 on expiry day. On expiry day there are also `settle_intr` and
  `settle_value` (hold to the settlement proxy).
- Per cell it reports signals, fills, `persist_next_minute` (the share of mispricings still there one minute later),
  and ₹ per day, t, ₹ and % of ₹1 lakh per month, and the worst day, in-sample and out-of-sample.

## Pass bar for a cell (all of these, with no cell picked after seeing out-of-sample)
- In-sample: at least ₹3,000 a month per lot (3 % of ₹1 lakh) with t >= 2, and `persist_next_minute` >= 0.5.
- Out-of-sample: at least ₹3,000 a month with t >= 2, worst day >= -₹3,000, and no week below -₹5,000.
- The 2x-slippage run stays positive, and the `--min-edge 3` run agrees in sign.
- Count all 21 cells (7 arms x 3 exits) as tried in an SPA test on the daily P&L, p <= 0.10:
  `python3 research/hunt/round3_snoop.py results/hunt/raw/round7_arb_daily.json --match . --out results/hunt/round7_arb_spa.json`
- The SENSEX run (out-of-sample only) is not losing.
`settle_value` cells cannot pass until the STT basis is confirmed. A `settle_intr` pass stays provisional for the same
reason.

## Step 2 (only if a cell passes): forward check with real quotes
The 1-minute chain has no bid or ask, so any pass is provisional. The next step is paper trading in the user's app.
It reads the Upstox market depth (best bid and ask) for the legs of each signal, and logs whether the structure could
have been bought at or below its floor for 20 sessions. There are no orders in that step. Live money only follows a
paper run that shows fills.

## Limits (unchanged)
₹1 lakh, 1 lot. Every structure is held only when its price is below its floor, so the loss on a trade, if the fill
is as modelled, is only the costs; the real risk is a fill that the data shows but the market would not have given.
Capital tied up: a 4-step NIFTY `guts` pays about 200 points x 65 = ₹13,000 of premium; at most 3 trades a day per
arm keeps the total under ₹1 lakh. Daily stop -3 %, weekly -5 %, as for every spec.
