# round10_cas_expiry_freeze: on expiry day the index is frozen from 15:15 while options trade on. Who is paid for that?

Owner: rules specialist. Status: spec + engine support (`opt_engine cas-study`, same run as round10_cas_auction_drift).

## Why this is new
Closest past ideas: round2_settle_hold / the round-1 settlement-VWAP hold (expiry positions held into the
15:00-15:30 settlement average) and the zero-hero buys of cheap expiry options. Both assumed a settlement price that
drifts in over 30 minutes of continuous trading. Since 3 August 2026 the settlement value is a single closing-auction
price: from 15:15 the underlying stocks cannot be traded or seen move, yet NIFTY and SENSEX options trade until 15:40.
The signal is that blind window (a new exchange rule, not a retuned time filter). Checked HANDOFF.md, LEADERBOARD.md
and all specs for "auction", "CAS" and "freeze": no hits.

## What is known (sources, small samples)
Tradetron's study of the first CAS expiries (a trading-platform blog, https://tradetron.tech/closing-auction/):
- A 50-point out-of-the-money NIFTY option at 15:13 on expiry day cost "₹0.05 – ₹0.30" before CAS and "₹4 – ₹48" with
  CAS, a "twenty- to two-hundred-fold repricing".
- Constituents had zero prints from 15:16 to 15:29 (13,763 an hour earlier). Options-implied index error inside the
  frozen window averaged 34 points (futures 51); errors of 25-120 points are "routine".
- On 8 September 2026 the ATM put went from ₹18.05 to ₹95.95 in one minute (15:20-15:21) while the future moved 5.9
  points. The authors: five or six expiries are "not enough to conclude anything about a trading rule".
Rules: continuous trading in F&O stocks stops at 15:15, auction orders 15:20-15:30 with a random close 15:28-15:30,
settlement on the auction price, F&O trading to 15:40 (Sharekhan's CAS guide, see round10_cas_auction_drift.md).
So the question is plain: after 15:15 the option market prices an auction it cannot see. If the premium for that
14-minute gamble is larger than the auction moves it pays out, sellers of a hedged structure collect it; if smaller,
buyers do. This is not a vol-risk-premium study over the day; it is one window that the new rule created.

## Step 1: run (one command, shared with round10_cas_auction_drift)
```
opt_engine cas-study --cache data/cache/nifty_5y.bin  --ctrl-from 20250101 --half 20261001 --lot 65 --daily-out results/hunt/raw/round10_cas_nifty_daily.json  > results/hunt/round10_cas_nifty.json
opt_engine cas-study --cache data/cache/sensex_upx.bin --ctrl-from 20250901 --half 20261001 --lot 20 --daily-out results/hunt/raw/round10_cas_sensex_daily.json > results/hunt/round10_cas_sensex.json
```
Arms (entered at the 15:16 close, after the freeze starts; 1 lot):
- `fly`: short ATM call + put, long the call and put 2 strikes out (NIFTY 100 points, SENSEX 200). Max loss about
  wing minus credit, near ₹2,500-4,000 a lot, inside the 2-3 % budget.
- `condor1`: shorts 1 strike out, wings 3 strikes out.
- `long_fly`, `long_condor1`: the same bought.
- `_mkt`: closed at the 15:29 option prices; `_settle`: held, valued at intrinsic against the 15:29 synthetic index
  (entry costs only, plus 0.15 % STT on exercised long legs; Zerodha counts STT on intrinsic value, a Lemonn blog says
  settlement value, so this is contested).
Cells: `<arm>/exp/post` (expiry days from 3-Aug-2026, about 17 per index), `<arm>/exp/pre` (the same window before CAS,
the control), and `<arm>/non/post` (non-expiry days, where the same freeze happens with days of time value left).

## Gates
1. Data check as in round10_cas_auction_drift (`frozen_share.post` near 1).
2. Expiry days after CAS, NIFTY: one side (sold or bought, `fly_settle` or `long_fly_settle`) has mean ₹ a trade > 0
   with t >= 2 and `pos` >= 0.6, the `_mkt` twin agrees in sign, and SENSEX agrees in sign. The `pre` control should
   look different (it measures the old continuous window), otherwise the effect is not the auction.
3. `worst` >= -₹3,000 a lot, and `pct_of_1l_per_month` >= 3 counting NIFTY (Tuesday) and SENSEX (Thursday) expiries
   together (about 8-9 trades a month).
4. SPA (`round3_snoop.py` on both daily files, `--match '/exp/post$'`) over the 8 freeze arms: p <= 0.10.
With about 34 expiries in all, a pass is a paper-trade candidate only, to be confirmed forward from December 2026.

## Side finding for the whole hunt (please read)
The engine's settlement proxy (`strategy_api::settle`, the 15:00-15:30 VWAP of the printed index) is wrong for every
expiry from 3 August 2026: the printed index is frozen from 15:15 and the real settlement is the auction price. Any
hold-to-settlement result that includes Aug-Nov 2026 expiries (settle-study, round2_settle_hold, regime-study
`--settle`, arb-study `settle_*` exits, AlgoTest configs that hold to expiry) used the wrong price on those days.
The `_settle` arms here use the 15:29 synthetic instead. I have not changed `settle.rs`.

## Pass bar (unchanged)
₹1 lakh, 1 lot, risk 1-2 % a trade, daily stop -3 %, weekly -5 %; OOS >= 3 %/month, t >= 2, worst day >= -3 %, no week
below -5 %, neighbours positive, SPA p <= 0.10.
