# round5_positioning_daily: end-of-day put-call ratios and FII futures positions as a next-day signal

## Why this is a new source of edge
No round has used how participants are positioned at the end of the day. Two readings are published or derivable daily:
- the put-call ratio of the weekly chain, by open interest and by volume (from our own cache, no new data);
- NSE's participant-wise open interest: how many index-futures contracts FIIs, clients, DIIs and pros hold long and short
  (published after the close every day; FII "long-short ratio" is quoted daily by Indian market media).
The signal is known by the evening, so the trade is the next day: an intraday option buy that the user's app can run.

## Overlap with the trader's round-5 specs
`round5_fii_positioning` and `round5_client_crowding` (trader, `research/hunt/round5_participant.py`) already test the FII
and client futures positions in depth, with their own fetch. So this spec's main arms are the two put-call ratios, which
no other spec uses. The `fii_ratio` / `fii_chg` arms are a cross-check only: run them if `data/participant/fii.csv` exists
after the trader's fetch, and count them in the same family as the trader's cells when judging luck.

## Sources and counter-evidence
- Jena (2019), Economies 7(1):24, Nifty 2001-2013, daily: OI PCR predicts Nifty returns at about 12 days, volume PCR at
  about 2.5 days, neither in the short run; no trading test and the sign isn't reported (read via fetch). It cites
  Blau and Brough (2015): same-day PCR relates negatively to next-day returns (contrarian), US data, not checked here.
- Unfluke blog (Nov 2026), 705 sessions 2024-2026: FII long % and Nifty move together (correlation 0.46; daily change 0.59),
  same-day only, with no forward test. Its one example: FIIs 9.92 % long on 22-Oct with Nifty 22,688, and Nifty 25,030 by
  6-Nov. Blog, read via fetch; it calls the ratio "a backdrop, not a timing tool".
- Against: Quantsapp's FII long-short extreme futures backtest, Oct-2025 to Sep-2026: 5 trades, all losers, −₹65,542 before
  costs (page read in round 4). Tiny sample, but the only direct test found.

## Engine support (pushed with this spec)
`opt_engine pcr-study` (crates/cli_runner/src/pcr_study.rs). Per day: `pcr_oi` = log(put OI / call OI) at 15:15 on the
cached expiry, `pcr_vol` = log(put / call volume) 09:15-15:15, and with `--participant` the FII index-futures long share
`fii_ratio` and its daily change `fii_chg`. Each becomes a z-score against its previous 60 days (past only). Targets:
`next_intraday` (next day 09:20 to 15:15), `h1`, `h3`, `h12` (close to close). `--dates-out` writes the next trading dates
of each bucket for `allowed_dates`.
Caveat: the cached chain is the nearest weekly expiry, so OI resets when the series rolls; the z-score against 60 days only
partly removes that. Report `pcr_oi` by expiry-cycle position if a cell looks good.

## Participant data (needs the Strategy environment's network; not reachable from the rules thread)
1. Kaggle dataset `manish4348/fno-participants-wise-oi-10years-nse` (`kaggle datasets download -d manish4348/fno-participants-wise-oi-10years-nse -p data/participant --unzip`). Check its date range first.
2. For days it doesn't cover, NSE's archive, one file a day: `https://nsearchives.nseindia.com/content/nsccl/fao_participant_oi_DDMMYYYY.csv`
   (browser User-Agent needed; skip holidays).
Build `data/participant/fii.csv` as `date,fii_long,fii_short` from the FII row's "Future Index Long" and "Future Index
Short" columns (check the header names in the file; the NSE CSV has a title line above the header). Data stays in data/,
not git. If neither source is reachable, run the PCR arms alone and record the FII arms as "not run: no data".

## Step 1: index study (decides everything)
```
opt_engine/target/release/opt_engine pcr-study --cache data/cache/nifty_5y.bin --split 20250101 --participant data/participant/fii.csv --dates-out results/hunt/round5_pcr_dates_nifty.json > results/hunt/round5_pcr_nifty.json
```
**Gate, `next_intraday` only (the tradable target):** any bucket except the middle one (-0.5 < z < 0.5) whose
in-sample mean is >= 25 bps in either direction with t >= 2.5, the same sign and >= 15 bps out-of-sample, and >= 15 days a
year. 25 bps because a day-long ATM buy pays about 3.5 bps of round-trip cost plus a day's time decay.
`h3` and `h12` are reported for the overnight simulators (quant and risk own those); they don't open Step 2 here.
If nothing passes, stop and record it.

## Step 2: option backtest (only for a passing bucket)
Algotest config on that bucket's next-day list (`allowed_dates`, sorted): buy 1 lot ATM CE (if the bucket's mean is up) or
PE (if down) at 09:20, exit 15:15, stop 35 %; and the same as a debit spread (sell the option 2 strikes further OTM).
Four configs at most per passing bucket, declared before running. Pass bar unchanged: out-of-sample >= 3 %/month on
₹1 lakh, t >= 2, worst day >= −3 %, no week below −5 %, and fewer than 12 out-of-sample trades counts as "not enough
evidence", not a pass.
