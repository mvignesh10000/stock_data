# round2_halffly_lift: lift the one-sided expiry spread toward 3 %/month inside the limits

Owner: risk specialist, round 2. Research only. Run only after round2_halffly_robust.md, and judge every lift against the
walk-forward pick there, not against the hindsight round-1 cell.

## The arithmetic
One lot of the Nifty expiry spread trades ~4 times a month and earns ~+1.2 to +1.8 %/mo if robust. Margin (~Rs 76k)
allows only one lot, and the -3 % day stop rules out bigger stops. So the realistic way to ~3 %/mo is **more expiries per
month, not more size**: a second sleeve on Sensex Thursday doubles trade count without overlapping margin. The entry,
width and target ideas below are smaller, per-trade improvements.

## Lift 1: second sleeve on Sensex Thursday
The rules specialist's round2_two_expiry.md already runs the round-1 cells on both weekly expiries. Two additions from the
risk side, so the book stays inside the weekly cap:
- Use the walk-forward pick from round2_halffly_robust (and its Sensex twin), not the hindsight round-1 cells, as the
  sleeve rules once that test is in.
- Weekly guard: if the Tuesday (Nifty) sleeve loses more than Rs 2,000, skip Thursday (Sensex). Two full stops in one
  week (~Rs 2,500 each with slippage) would otherwise sit right at the -5 % weekly cap. Then the risk_overlay kill switch
  (weekly realised <= -Rs 4,000: no new trades until Monday).
- Evidence limit: Sensex data starts 2025-09, so this sleeve has ~60 trades, all out of sample. Report it as such.

## Lift 2: later entry and adaptive width (configs/hunt/round2_risk_lift.jsonl, 288 configs)
- Entry {09:20, 10:00, 11:00, 12:00, 13:00}: later entries sell less premium but skip the noisy open; the round-1 trend
  spread found a small edge from late entries after a directional morning.
- Short strike {ATM, OTM1}; wing {w150, straddle_width 0.75, 1.0, 1.5}: a wing at ATM +/- k x the ATM straddle at entry
  adapts width to the day's expected move (wider on wild days, tighter on quiet ones). With short OTM1, fixed wings keep
  the same width (one strike further out).
- Morning gate (call side, entries from 10:00): `flat` = enter only if |Nifty move since 09:20| <= 0.2 %; `down` = enter
  only after a falling morning (engine `trend only down`, opt T resolves to CE). Reason: SSRN 7722539 reports a 1.22 intraday
  trend factor and the log shows 09:20->12:00 moves continue (+8.1 bp, t 4.3); a falling morning favours a short call.
- Profit target {none, 60 % of entry premium} (`overall.tgt_prem_pct`): bank decay early and avoid late gamma.
- Leg SL 30 %, overall SL Rs 1,500, exit 15:15 fixed, to keep the grid small and the worst day near -2.5 %.
- Known edge case: with straddle_width 0.75 and a very small straddle, the wing can round onto the short strike; the
  engine then prices a zero-width spread. Report how many such days occur.

## Lift 3: non-expiry call spread, a cheap check (configs/hunt/round2_risk_nonexpiry.jsonl, 16 configs)
DTE 1-4, call and put, wing {w150, straddle_width 1.0}, same exits. Margin ~Rs 42k. The log says non-expiry intraday
selling has no edge, so this is only a check that the expiry-day edge is not just the side. Expect it to fail.

## Pass bar for any lift
Judge by the same walk-forward plateau method (round2_risk_robust.py groups lift configs by short/gate/target). A lift is
kept only if its stitched walk-forward beats the plain spread's by >= 0.3 %/mo, still fits the limits, and its
bootstrap P <= 0.10. The two-sleeve book passes if the combined series is >= +2.5 %/mo OOS with worst week >= -5 %.

## How to run (Strategy environment, after round2_halffly_robust)
```
E=opt_engine/target/release/opt_engine; R=results/hunt/raw
$E batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round2_risk_lift.jsonl      --out $R/round2_risk_lift.json      --with-daily
$E batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round2_risk_nonexpiry.jsonl --out $R/round2_risk_nonexpiry.json --with-daily
python3 research/hunt/round2_risk_robust.py $R/round2_risk_lift.json $R/round2_risk_nonexpiry.json --json results/hunt/round2_risk_lift.json
# two-sleeve book: combine the Nifty and Sensex walk-forward picks' daily series, apply the Tuesday guard, then
python3 research/hunt/risk_overlay.py <combined.json> --kill 4000 --out results/hunt/round2_risk_two_sleeve.json
```
