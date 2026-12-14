# round12_lunar_calendar: Amavasya (new moon) and Ramadan sessions on Nifty, direction and volatility

## Source
- IIM Bangalore Management Review, "New moon day anomalies of Amavasya and Muhurat trading: gestalting the role of culture and
  institutions" (June 2023 issue, https://www.iimb.ac.in/imr/previous-issues/new-moon-june-2023.php). From the abstract only
  (authors, data and figures not on that page): returns are "significantly negative" when the new moon falls on a Friday,
  explained as belief-based abstinence; stronger on BSE and in small caps, where retail share is larger.
- Munusamy, "Islamic calendar and stock market behaviour in India", International Journal of Social Economics 45(11), 2018
  (https://ideas.repec.org/a/eme/ijsepp/ijse-09-2017-0404.html, abstract): Ramadan returns higher and a Ramadan effect on
  volatility, but in Shariah indices, "not common indices".
- "Does Ramadan influence the returns and volatility? Evidence from Shariah index in India" (Journal of Islamic Accounting and
  Business Research, https://ideas.repec.org/a/eme/jiabrp/jiabr-03-2016-0025.html, abstract): volatility effect concentrated in
  the first ten days of Ramadan.
- Neither source tested Nifty options or the post-2015 retail F&O era. The retail share of index option volume is far higher
  now, which is the one reason a belief-based effect could have grown rather than faded.

## Why this is new
Calendar work so far covered weekdays, turn of month, SIP and salary days, pre-holiday, expiry cycle, US holidays and cricket
results (rounds 4, 8, 10). No round has used the **lunar calendar**: Amavasya dates move about 11 days a year against the
Gregorian calendar and against the weekly expiry cycle, so they cannot be a re-labelled weekday or tdte effect.

## Signals (known in advance)
- amavasya: sessions whose 09:15-15:30 overlaps the Amavasya tithi by >= 60 minutes. The tithi ends at the astronomical new
  moon (Meeus, Astronomical Algorithms ch. 49; checked against Drik Panchang's 2025 tithi end times, all 12 within 3 minutes,
  https://www.drikpanchang.com/vrats/amavasyadates.html?year=2025) and its start is taken as the end minus 23.6 hours (real
  tithis run about 19-26 hours, so a few edge sessions may be misclassified). About 12-14 sessions a year.
- amavasya_fri: Amavasya sessions on a Friday (the paper's case; about 2 a year, reported, unlikely to reach t 2.5).
- ramadan, ramadan_first10: sessions in Ramadan by the Umm al-Qura calendar (`hijridate`); India often starts a day later,
  which shifts at most one session per year. About 20 sessions a year.

## Pre-check (index level, 2015 on with `--deb`; `round12_quant.py lunar`)
- For each flag, event minus other sessions: r_day (09:20 -> 15:15) and r_cc in bps, and q = ln(realised 09:20-15:15 / India
  VIX-implied move); NW(5) regression of q on the flag with ln VIX, ln yesterday's realised vol and |gap|.
- **Direction gate:** |difference| >= 15 bps (option friction) with |t| >= 2.5 on IS (2015-2024), same sign in 2015-20,
  2021-24 and OOS.
- **Volatility gate:** |q difference| >= 0.10 with |t| >= 2.5 and |NW t| >= 2.5, same sign in both halves and OOS.
- 4 flags x 3 targets = 12 tests; read t >= 2.9 as the Bonferroni-clean bar.

## Options stage (only for a passing flag; `round12_quant.py opt lunar`)
- Direction: the round-10 bull/bear twins (`configs/hunt/round10_dir_nifty.jsonl`, 09:20 -> 15:15: ITM1 option buys stops
  Rs 1,000 / 1,500, 4-strike credit spreads stops Rs 1,500 / 2,000) on flagged sessions, side by sign.
- Volatility: the round-8 cells (straddle buys if q > 0, iron fly sells if q < 0) x (all, expiry, non-expiry), unconditional as
  control. SPA_c on IS. Same pass bar as always; with 12-20 trades a year a pass could only be an add-on filter.

## How to run (Strategy environment)
```
pip install hijridate                                   # Umm al-Qura conversion for the Ramadan flags
python3 research/hunt/round12_quant.py lunar --deb <clean debashis dir>   # results/hunt/round12_lunar_calendar.json
# only if a gate passes (run the engine batch for the cells it needs if the raw files are missing):
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round10_dir_nifty.jsonl \
  --out results/hunt/raw/round10_dir.json --with-daily
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round8_spill_nifty.jsonl \
  --out results/hunt/raw/round8_spill.json --with-daily
python3 research/hunt/round12_quant.py opt lunar        # results/hunt/round12_lunar_calendar_options.json
```
Needs data/r13/idx_min.parquet and data/upstox/index/VIX_1min.parquet. Tested on made-up data and on the 2025 calendar only
(Amavasya sessions matched Drik Panchang's weekday list; hijridate puts 15 Mar 2024 and 5 Mar 2025 in Ramadan, 1 May 2024 not).
