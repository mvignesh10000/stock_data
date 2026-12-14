# round8_bank_lead (trader specialist): when Bank Nifty moves on its own in the morning, does Nifty follow by 15:00?

## Why this is a new source of edge
Rounds 1-7 read Nifty from its own price, its own options, the calendar, FII positioning or the US close. None looked at
another Indian index during the same session. Banks are about a third of Nifty, and Indian index traders watch Bank
Nifty as the "leader": when banks break out on their own, they expect Nifty to be pulled along later in the day. This
spec tests that intraday, with Bank Nifty's own move (Nifty's part taken out) as the signal and Nifty from the decision
time to 15:00 as the target.

Overlap: the risk specialist's round8_heavyweight_lead uses a basket of 15 large stocks (five of them banks) and needs
Upstox stock data from 2022 only. This spec uses one sector index with history from 2015, so the in-sample window is
10 years, not 3, and it trades a credit spread for the rest of the day, not a 15-30 minute option buy. If both pass,
their signals should be compared on the same days before either goes to paper trading.

## Sources (and what they do not show)
- Devangshu Datta, "Index trading strategies", Business Standard, 26 Apr 2011: Bank Nifty "is often either a bullish or
  bearish influence on the Nifty"; beta about 1.2, correlation about 0.88; suggests trading the pair.
  https://www.business-standard.com/article/markets/index-trading-strategies-111042600088_1.html
- Zerodha Varsity, "The pair trade": the method for trading two correlated series on their spread.
  https://zerodha.com/varsity/chapter/the-pair-trade
- Fyers community, "Bank Nifty vs Nifty ratio chart": retail traders follow the ratio as a lead signal.
  https://fyers.in/community/t/bank-nifty-vs-nifty-ratio-chart/13800
- Mandal and Das 2022 (MPRA 112844): Bank Nifty spot leads its futures on daily data 2005-2019. Daily, spot vs
  futures, not one index leading another. https://mpra.ub.uni-muenchen.de/112844/1/MPRA_paper_112844.pdf
No source shows an intraday Bank Nifty -> Nifty lead that survives costs. The trader lore may only describe the high
correlation, in which case Part A fails, and that is the likely outcome.

## Data (all read-only)
- Nifty 1-minute: `data/r13/idx_min.parquet` (as in HANDOFF; 2015 on).
- Bank Nifty 1-minute, in this order:
  1. Kaggle: first list the files of `debashis74017/nifty-50-minute-data` (the source of `NIFTY 50_minute.csv` and
     `INDIA VIX_minute.csv`) and use a `NIFTY BANK_minute.csv` if there is one; otherwise
     `debashis74017/nifty-bank-minute-data`. `KAGGLE_API_TOKEN=dummy kaggle datasets download -d <slug> -p data/_dl/bank --unzip`.
  2. Upstox v3 historical candles for the dates after the Kaggle file ends (1-minute from 2022-01, one month a request,
     GET only): `python3 research/hunt/round8_trader.py fetch --from <day after the Kaggle file ends>` writes
     `data/hunt/banknifty_upx_1min.parquet`. It needs `UPSTOX_ACCESS_TOKEN` in the environment, sends it only as the
     bearer header and never prints or writes it. Instrument key `NSE_INDEX|Nifty Bank`; if Upstox rejects it, look the
     key up in Upstox's public NSE instrument file.
  Both files can be passed together (`--bank A --bank B`; later files win on the same minute). Record the date range
  `A` prints. If the Bank Nifty data cannot reach 2025 (no token and Kaggle ends earlier), run Part A in-sample only,
  record "bank_lead: OOS data-blocked", and do not run Part B.

## Part A: index gate (no options, no costs)
```
python3 research/hunt/round8_trader.py A --bank "data/_dl/bank/NIFTY BANK_minute.csv" --bank data/hunt/banknifty_upx_1min.parquet
```
At T = 10:00 and 11:00 (last bar before T): rN, rB = return since the day's first open. beta = OLS of rB on rN over
2015-2020. z = rB - beta * rN. rest = Nifty 15:00 / Nifty at T - 1.
Arms: resid0.2 / resid0.4 (s = sign z when |z| >= 0.2 / 0.4 %), diverge (rB and rN opposite sign, both >= 0.15 %;
follow Bank), and a control `own` (s = sign rN when |rN| >= 0.2 %, Nifty's own momentum). Also reported: OLS of rest on z.
F = s * rest in bps.
**Pass (any arm at either T):** IS 2015-24 mean F >= 10 bps with t >= 2.5, positive in both 2015-20 and 2021-24, the
`own` control at the same T at least 5 bps lower, and OOS 2025-26 positive. Otherwise record "Bank Nifty does not lead
Nifty intraday" and stop.

## Part B: option trade (only if Part A passes)
```
python3 research/hunt/round8_trader.py grid --bank <same files>
opt_engine/target/release/opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round8_bank_lead.jsonl --out results/hunt/raw/round8_bank_lead.json --with-daily
python3 research/hunt/round8_trader.py score
```
On signal days, at T sell an ATM credit spread in the signal's direction (s > 0: sell the ATM put, buy the put 2 or 3
strikes lower; s < 0: the same with calls), 1 lot (65), nearest weekly expiry, exit 15:00, whole-position stop
₹1,500 MTM, no re-entry. Cells: T {10:00, 11:00} x arm {resid0.2, resid0.4, diverge} x wing {w100, w150} = 12 cells
(24 configs, up and down joined per cell). Options data start 2021-11, so Part B's IS is 2021-11..2024-12.

## Risk limits (₹1 lakh) and pass bar
- One trade a day, max loss per trade = spread width x 65 minus credit, about ₹4,000-7,000 on w100-w150, cut at the
  ₹1,500 MTM stop (1.5 %); margin is the engine's margin column (must stay under ₹1L). The 2-3 % daily stop is not reached with one trade; weekly cap -5 %.
- Standard bar: IS pick among cells with >= 30 IS trades, margin <= ₹1L, worst IS day >= -3 %, week >= -5 %; OOS
  >= +1.5 %/month with t >= 2, worst day > -3 %, week > -5 %, neighbouring cells positive, SPA_c p <= 0.10 over 12 cells.
