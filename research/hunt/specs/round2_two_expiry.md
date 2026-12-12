# round2_two_expiry: run the expiry-day credit spread on both weekly expiries (NIFTY Tuesday, SENSEX Thursday)

**Rule and source.** SEBI's Oct-2024 index-derivatives measures cut each exchange to one weekly index expiry; since
1-Sep-2025 NIFTY weekly options expire on Tuesday (NSE) and SENSEX weekly options on Thursday (BSE). Lots: NIFTY 65, SENSEX 20.
That gives two separate expiry days a week, on different days. With ₹1 lakh only one ~₹75k spread can be open at a time, and
the two days never overlap, so one account can trade both (secondary sources: Zerodha Z-Connect 3-Oct-2024; NSE/BSE expiry-day
circulars as summarised by brokers; I didn't open the exchange circulars themselves).

**Why it can help.** The round-1 near-miss earns about +1.6 %/month from roughly one trade a week. If SENSEX's expiry day
shows the same pattern, a second trade each week roughly doubles the monthly return at the same margin and the same
per-day risk. Per-week risk adds up, so the weekly cap (−5 %) is the limit to watch. It's also the cleanest out-of-sample
test available, because no SENSEX data was used to pick these settings.

**Rules.** The four round-1 `risk_halffly` cells below, unchanged, on each index's own expiry day (`dte [0]`):
| config | side | width NIFTY / SENSEX | leg SL | overall SL | exit |
|---|---|---|---|---|---|
| JN call w150 lsl30 sl1500 x1445 | CE | 150 / 500 | 30 % | ₹1,500 | 14:45 |
| JN call w150 lsl30 sl1500 x1515 | CE | 150 / 500 | 30 % | ₹1,500 | 15:15 |
| JN put w100 lsl30 sl1500 x1515 | PE | 100 / 300 | 30 % | ₹1,500 | 15:15 |
| JN call w150 lsl50 sl2500 x1445 (round-1 IS pick) | CE | 150 / 500 | 50 % | ₹2,500 | 14:45 |
SENSEX widths are scaled by about 3.3 (the SENSEX/NIFTY ratio) and rounded to its 100-point strikes. Rupee stops are the
same on both, which is about the same number of NIFTY-equivalent points (23 × 65 ≈ 76 × 20). Entry 09:20, partial
square-off, no re-entry after 14:30, 1 lot.

**Sizing for ₹1 lakh.** 1 lot of one index at a time. Margin about ₹73-80k (NIFTY), about ₹76-78k (SENSEX: 1.92 % + 2 % of
about ₹17L notional, plus about ₹10k SPAN for a 500-point spread). On a day where both expire, for example after a holiday
shift, the overlay adds the margins, and that day fails the ₹1L limit. Count how often that happens.

**Run (Strategy environment).**
```
(cd opt_engine && cargo build --release)
for ix in nifty:nifty_5y sensex:sensex_upx; do n=${ix%%:*}; c=${ix#*:}
  opt_engine/target/release/opt_engine batch-sweep --cache data/cache/$c.bin --batch-file configs/hunt/round2_two_expiry_$n.jsonl --out results/hunt/round2_two_expiry_$n.json --with-daily
done
python3 research/hunt/risk_overlay.py results/hunt/round2_two_expiry_nifty.json results/hunt/round2_two_expiry_sensex.json --from 20250901 --kill 4000 --out results/hunt/round2_two_expiry.json
```
`risk_overlay.py` sums `JN <config> @nifty` and `JN <config> @sensex` by date into `JN <config>` (one account) and keeps each
part. `--from 20250901` limits everything to the period both caches cover.

**Out-of-sample protocol.** No choosing: all four configs were fixed by round 1 on NIFTY. Report for 2025-09 → 2026-11:
SENSEX alone, NIFTY alone and the joined account (%/month, worst day, worst week, months profitable, peak margin). Pass if
SENSEX alone is profitable for at least 2 of the 4 configs and the joined account stays within −3 % a day and −5 % a week.
About 60 SENSEX expiries is a small sample, so a pass here needs to hold up in paper trading before real money.
