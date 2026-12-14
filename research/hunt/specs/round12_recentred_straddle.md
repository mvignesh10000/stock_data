# round12_recentred_straddle: harvest the one index-level edge left (US VIX spill) with a re-centred long straddle

## Why this is new
Closest past ideas: round 8 us_vol_spill (same day filter; bought a fixed ATM straddle 09:20 -> 15:15 and lost, IS -2.35 %/mo),
round 1 trader_trail_straddle (a **short** straddle with a trailing stop) and round 5 intraday_long_vol (fixed long straddle).
No round has **re-centred** a long straddle as the market moves, which is the options-only way of delta hedging ("gamma
scalping"). That matters here because round 8's passing measure was the **path** of the day (realised vol from 1-minute
returns, Q5 minus middle +0.063, IS t 4.45, 2015-20 t 3.50, 2021-24 t 2.76, OOS slope t 2.84), while a straddle held to 15:15
is paid only on where the day ends. Re-centring banks the moves along the way. The user asked for a better version of a
tested idea where possible; this is that, applied to the strongest index-level result we have.

## Sources
- Bakshi & Kapadia, RFS 2003: a delta-hedged option earns realised minus implied variance (on average negative, the
  volatility premium). Re-centring a straddle is a coarse delta hedge.
- Artur Sepp (blog, 2017) on discrete hedging: more frequent hedging lowers P&L noise "but the reduction becomes smaller and
  smaller" while costs grow; hence the three step sizes below.
- **Counter-evidence:** the round 8 straddle on the same days lost in IS; the spill is relative (Q5 days are about 6.5 % higher
  than the middle days in realised over implied), not proof that realised beats implied on those days. Each re-centre costs
  four fills (about 0.5 % slippage each plus Rs 20 an order). On made-up data with realised = implied, every re-centred cell
  lost more than the plain hold, as it should.

## Days
Q5 days = US VIX close-to-close log change (FRED VIXCLS, last two US closes before the India session, gap <= 4 days)
>= **0.0486**, the round 8 in-sample cut, frozen (no new fitting). About 20 % of days.

## Rule (simulator, `round12_risk_study.py --recent`)
- 09:20: buy 1 lot ATM call and put, nearest expiry.
- Whenever spot is k points from the straddle's strike (k = 50, 100 or 150): sell both legs and buy the new ATM straddle.
- Overall stop Rs 1,000 or 1,500 on the day (realised plus open); exit everything at 15:15.
- 12 cells: k x stop on Q5 days, each with an all-days twin, plus the round 8 hold (no re-centre) on Q5 as the base.

## Pass bar
IS pick = best IS %/mo among Q5 cells with peak margin <= Rs 1L, worst day >= -3 %, worst week >= -5 %, >= 30 trades. Then OOS
>= +1 %/mo with t >= 2, no day < -3 %, no week < -5 %, the pick better than both the Q5 hold and its all-days twin in IS and
OOS, SPA_c p <= 0.10 over the cells (`round3_snoop.py`). If no re-centred cell beats the hold in IS, close the spill family.

## Risk limits (Rs 1 lakh)
Long premium only (about Rs 10-25k a lot); the day stop caps the loss at 1-1.5 % whatever the number of re-centres. One
position a day.

## Data and how to run
`data/sim` store and FRED VIXCLS (`python3 research/hunt/round8_quant.py fetch-vix` -> `data/hunt/vixcls.csv`).
```
python3 research/hunt/round12_risk_study.py --recent     # -> results/hunt/round12_risk_sim.json ("recent")
```
Tested on made-up data only: the code runs end to end (12 cells, about 45 s on 1,000 days).
