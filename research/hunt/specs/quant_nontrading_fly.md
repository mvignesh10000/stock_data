# quant_nontrading_fly: narrow NIFTY iron fly held over weekends and holidays

## Hypothesis and why the edge should exist
- Option returns are significantly lower over non-trading periods (weekends, holidays): the market does not price the calendar
  time decay that happens while the exchange is shut, so sellers holding through those nights earn it (Jones & Shemesh,
  Journal of Finance 2018, US equity options).
- In India overnight gaps carry 37.8 % (Sharma & Mathurawale) to 42 % (Angarkhe) of realised variance, so overnight selling is not
  free: it needs the extra decay of 2-3 calendar days and a filter for nights when implied vol is rich versus realised.
- Our earlier result: narrow overnight directional spreads lost to wing decay. This idea is the opposite: neutral, short both
  sides, paid by time decay, with the weekend giving 2-3 days of decay for one night of gap risk.
- Two short legs on a non-expiry day need about Rs 70-90k margin (no expiry ELM), which fits Rs 1 lakh.

## Rules
- Underlying: NIFTY only (the Python simulator has NIFTY data; lot 65).
- Entry 15:20 on a day whose next trading day is 2+ calendar days away (`nontrading`); comparison sets: next day 1 calendar day
  away (`weekday`) and `all` nights.
- Contract: nearest expiry after the next trading day, so no short leg is open at the start of its own expiry day.
- Structure: sell CE and PE at ATM + `off` / ATM - `off` (off 0 = iron fly, 100 = iron condor), buy wings `wing` points beyond.
- Skip the night if (wing - credit) x 65 > Rs 3,000 (max loss cap). Optional filter: India VIX / 20-day realised vol >= 1.2.
  Separate test: only nights after VIX jumped >= 1 or 2 points at the open (fear premium), any night type.
- Exit next trading day at 09:20 or 10:15. Sizing 1 lot.

## Sweep (research/hunt/quant_night_fly.py, 76 runs)
nights {nontrading, weekday, all} x off {0, 100} x wing {100, 150, 200} x VRP filter {none, 1.2} x exit {09:20, 10:15}, plus 4 VIX-spike runs.

## How to run (Strategy environment, needs data/sim built by research/sim/store.py and features.py)
```
python3 research/hunt/quant_night_fly.py            # writes results/hunt/quant_night_fly.json
python3 research/hunt/risk_overlay.py results/hunt/quant_night_fly.json --kill 4000 --out results/hunt/quant_night_fly_overlay.json
```
The Rust opt_engine runs single intraday days only, so this overnight hold uses the Python simulator (validated against the engine in research/sim).

## Out-of-sample checks
1. `nontrading` must beat `weekday` with the same structure in both halves (before / from 2024-07-01); otherwise the weekend effect is not the source.
2. Choose wing, offset and exit on data before 2024-07-01; report the same cell from 2024-07-01.
3. Report worst night and the 5 worst nights; any night below -3 % of Rs 1 lakh fails the spec.
4. Pass bar: OOS >= +1 %/month from this sleeve alone (it trades ~1 night a week), PF >= 1.3, >= 65 % profitable months.
