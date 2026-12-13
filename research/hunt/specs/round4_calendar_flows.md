# round4_calendar_flows: month-turn and holiday days, checked on the index before any option trade

## Why this is a new source of edge
Every earlier spec chose trades from the day's own prices. This chooses DAYS from the calendar, where the claimed cause is
money flow, not price: salaries and SIP debits early in the month, fund window-dressing and rebalancing at month end, and
traders closing positions before a holiday. If the effect is real, a directional option buy (or a debit spread) on those
days only would have a reason to win that has nothing to do with the 12:30 trend family.

## Overlap with the other round-4 calendar specs
`round4_flow_calendar` (quant) and `round4_turn_of_month` (risk) test the same calendar idea as OVERNIGHT spreads held
across the month turn, in Python, from daily closes. This spec is the intraday half they leave out: does the effect show
between 09:20 and 15:15 (what the user's intraday app can hold), and do those days move more (for a straddle)? It uses
the 1-minute cache in Rust and needs no new data. Treat all three as one family when counting cells tried.

## Sources (and counter-evidence)
- N. Satish (2023), "Indian Stock Market Regularity: The Turn of the Month Effect" (RePEc rfb/journl v15 i2): reports a
  significant TOM effect in India. Search snippet only.
- Maher et al. (2013), ScienceDirect S1057521913000203: TOM effect in size-sorted Indian indices, linked to large
  institutional trading. Search snippet only.
- Zerodha "In The Money" Substack: on Nifty an extended TOM window did better than a tight one. Snippet only, not a paper.
- Counter-evidence, recent and direct: Quantsapp backtests, Oct-2025 to Sep-2026. Turn-of-month long Nifty futures (buy two
  sessions before month end, sell on the 3rd session): ₹73,254 lost before costs (search snippet). Holiday-effect futures:
  15 trades, -₹29,934 (page read in round 4). So the effect may have faded; the test must show it in the out-of-sample years.

## Engine support (pushed with this spec)
`opt_engine calendar-study` (crates/cli_runner/src/calendar.rs). Tags each cache day `tom-2`, `tom-1`, `tom+1`..`tom+3`,
`tom`, `pre_hol`, `post_hol` or `other`, and reports in bps: `gap` (open vs previous close), `day` (09:20 to 15:15, what an
intraday option holder gets) and `range` (high minus low, 09:20-15:15). Writes each tag's date list with `--dates-out`.
Holidays come from `--holidays FILE` (dates from the NSE holiday list); without it a missing cache day counts as a holiday,
which also catches data gaps, so the file is preferred.

## Step 1: index study (decides everything)
```
cd opt_engine && cargo build --release && cd ..
opt_engine/target/release/opt_engine calendar-study --cache data/cache/nifty_5y.bin --split 20250101 [--holidays data/nse_holidays.txt] --dates-out results/hunt/round4_calendar_dates_nifty.json > results/hunt/round4_calendar_nifty.json
```
**Gate:** a tag with `day_bps` mean >= 15 bps and t >= 2 in-sample, the same sign and >= 10 bps out-of-sample, and at least
8 days a year. `range_bps` higher than `other` by >= 20 % is a separate pass for a long straddle on those days. Gaps can't be
traded intraday, so a strong `gap_bps` alone is recorded but not traded. If nothing passes, stop and record it.

## Step 2: option backtest (only for a tag that passed)
Algotest configs restricted to that tag's dates with `allowed_dates` (sorted list from the dates file), Nifty, 1 lot:
- drift tag: buy ATM CE 09:20, exit 15:15, stop 35 %; and the same as a debit spread (buy ATM CE, sell CE 2 strikes up).
- range tag: buy ATM straddle 09:20, exit 15:15, stop 30 % on each leg.
Six configs at most, declared before running. Build them with jq from the dates file, e.g.
`jq -c --argjson d "$(jq '.tom' results/hunt/round4_calendar_dates_nifty.json)" '.config.strategy.allowed_dates=$d' template.json`.

## Pass bar
Out-of-sample >= 3 %/month on ₹1 lakh with t >= 2, worst day >= -3 %, no week below -5 %. A calendar effect gives few
trades (about 5 TOM days a month), so also report how many months of paper trading would reach t = 2 at the observed
per-trade Sharpe. Fewer than 12 trades out-of-sample is "not enough evidence", not a pass.
