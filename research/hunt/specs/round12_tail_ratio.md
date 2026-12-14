# round12_tail_ratio: is the tail rich or cheap today? Sell wings or sell the body accordingly

Owner: trader specialist. Code: `research/hunt/round12_trader.py tail` (Part A), `grid tail`, `score tail` (Part B).

## Idea
Option sellers on Indian Telegram and YouTube argue every morning about whether to sell a strangle or an iron fly.
The honest way to decide is price: are the wings one expected move away dear or cheap compared with the ATM straddle?
Measure it each morning as x = ln(R / R_bs):
- R = (call one straddle above spot + put one straddle below spot) / ATM straddle, the market's price of the tails per
  rupee of body;
- R_bs = the same ratio from Black-Scholes with the straddle's own implied vol (a flat smile).
x > 0 means the market charges more for the tails than a flat smile would (fat tails priced in); x < 0 means less.
Two arms:
- rich tail (high x) → sell the wings (short strangle / hedged condor): buyers pay a jump premium, as Kim and Kim
  found for S&P 500 options.
- cheap tail (low x) → sell the body and buy the cheap wings (iron fly).

## Why this is new
- Closest past idea: round 6 smirk (rr = put IV − call IV at 1.5 % OTM, sk = put IV − ATM IV), used to predict index
  DIRECTION; it failed (smirk_signal z_rr t 2.26). x is the symmetric CURVATURE of the smile (both wings against the
  body, scaled to the day's expected move) and it is used to choose which option structure to sell, not direction.
  Curvature is mathematically close to sk − rr/2, so I say plainly it shares inputs with round 6; the target and the
  trade are what is new.
- Closest vol-timing ideas (family B: VIX level, IV vs RV, term slope, straddle momentum) all use the LEVEL of implied
  vol. This uses the SHAPE, and the regressions control for the level (iv) so it can't pass on the level alone.
- Flies and condors were tested unconditionally (family A); this picks between them by the tail price each day.

## Sources
- Kim and Kim, "Delta-hedged gains and risk-neutral moments", Journal of Risk 19(2), 2016 (abstract only, read via
  fetch): delta-hedged gains on S&P 500 calls are negatively related to ex ante skewness and kurtosis, which the
  authors read as buyers paying for an expected jump. https://www.risk.net/journal-of-risk/2475510/delta-hedged-gains-and-risk-neutral-moments
- Lee, Chen and Ryu, International Review of Economics and Finance 105 (2026), KOSPI200 options (read via fetch):
  implied kurtosis has only weak (10 %) in-sample power for index RETURNS and fails out of sample without their
  stabilisation. Evidence against using it for direction, which is why this spec uses it for structure choice.
  https://orca.cardiff.ac.uk/id/eprint/183863/1/1-s2.0-S1059056025009621-main.pdf
- No Nifty-specific study found; the expected effect on Nifty is my inference.

## Data
1-min NIFTY option closes from `data/parquet/{NIFTY_UPX,NIFTY_OHLC,NIFTY_DHAN}`, nearest expiry, 50-point strikes within
ATM ± 10 steps (same loader as round12_lottery_wings). 2021-11 on.

## Part A gate (no engine)
Read x at 09:20 (arm `o`) and at 10:15 (arm `h`), each in tdte buckets 0, 1, ≥ 2 (12 tests; say so when judging).
Targets from the next bar to 15:15, Rs a lot after the round 11 friction model and per rupee of premium:
`strangle` (sell the two wings at ±1 straddle), `straddle` (sell ATM), `fly` (sell ATM, buy the wings).
Per arm and bucket: terciles of x (cuts from IS), and OLS of `strangle_ret` and `fly_ret` on x with controls iv and |gap|.
- rich_wings passes when the IS x coefficient on strangle_ret has t ≥ 2.5 (positive), IS top-minus-bottom tercile of
  strangle ≥ +Rs 200 a lot, and both are positive OOS.
- cheap_fly passes when the x coefficient on fly_ret has t ≤ −2.5, IS top-minus-bottom tercile of fly ≤ −Rs 200 a lot
  (the fly does better on low-x days), and both are negative OOS.
With 12 tests, treat a single pass near t 2.5 as weak and ask for the Part B SPA p ≤ 0.10 before believing it.

## Part B (only for an arm that passed)
`grid tail`: rich → iron condor, sell CE/PE n steps OTM (n 3, 4, 5) and buy 3 steps farther, on top-tercile days;
cheap → iron fly, sell ATM, buy wings n steps out (n 3, 4, 5), on bottom-tercile days. Entry 09:21 (arm o) or 10:16
(arm h), exit 15:15, overall stop Rs 1,500 / 2,000. Run with `opt_engine batch-sweep ... --batch-file
configs/hunt/round12_tail_ratio.jsonl --out results/hunt/raw/round12_tail_ratio.json --with-daily`, then `score tail`.

## Risk and size
One lot, defined risk (150-250 point wings), margin well under Rs 1 lakh, stop near 1.5-2 % of capital a day.

## Smoke test
On made-up data with a planted "rich wings" day factor the fly arm recovered it (IS x coefficient t −4.0 on fly_ret,
tdte 1); the strangle arm was too noisy to see it at that sample size. The made-up data says nothing about Nifty.
