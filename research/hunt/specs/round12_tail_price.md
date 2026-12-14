# round12_tail_price: are the far strikes cheap or rich against the ATM straddle, and does it pay to buy or sell them?

## Why this is new
Closest past ideas: round 6 smirk_signal (risk reversal and put smirk: the **tilt** of the smile, left vs right), round 7
static_arb (no-arbitrage violations between flies and verticals), round 11 hero_zero and round 1 trader_zero_hero (buying
far OTM options on every expiry day, no pricing signal). No round has measured how expensive **both** wings are against the
ATM straddle (the smile's curvature, which is the market's price of fat tails) and used it to choose days for buying wings
or selling them.

## Sources
- Jackwerth & Rubinstein, J. Finance 1996: option prices imply a fat-tailed (high-kurtosis) risk-neutral distribution, read
  from the price of butterflies across strikes.
- Neumann & Skiadopoulos, JFQA 2013 (S&P 500 options): the higher risk-neutral moments (skew, kurtosis) follow predictable
  patterns, but "only the 1-day-ahead skewness forecasts can be economically exploited" and that "vanishes once we incorporate
  transaction costs". **This is the main counter-evidence**: a curvature signal is untested on Nifty weeklies, and the one
  published test of a similar signal found no net profit.
- Practitioners call this the "butterfly" quote of the smile (Malz 1998; Kurbanov 2010 on FX); in FX it is read as the
  market's price of large moves.

## Signal (09:20, nearest expiry)
- K = ATM strike, P = ATM straddle price, w = P rounded to 50 points (at least 50), roughly one expected move.
- W = (call at K + w + put at K - w) / the same two options priced at the ATM straddle's own volatility (Black-Scholes with
  zero rates; only total volatility matters, so no time-to-expiry guess is needed). W > 1 means the market prices fatter tails
  than a flat smile.
- z = W / median(W over the previous 20 sessions with the same days to expiry, capped at 4) - 1. Terciles of z from IS.
- Using the flat-smile price (not P itself) keeps the 50-point strike rounding out of the signal: on a made-up flat smile, the
  plain ratio W/P gave a false "rich minus cheap" spread of +22 % (t 2.9) from rounding alone; the flat-smile version gave
  +1 % (t 0.1).

## Step 1 (chains only, no costs; `round12_risk_study.py`)
- R = return of a long strangle at K + w / K - w, 09:20 -> 15:15, as a fraction of the premium paid. Also kept in bps of spot
  and by days to expiry.
- Buy gate: cheap tercile mean R >= +10 % of premium gross, cheap minus rich >= 10 points with t >= 2.5 in IS
  (2021-11..2024), the same sign in both IS halves (split 2023-07) and OOS, and the cheap tercile still positive OOS.
- Sell gate: rich tercile mean R at least 5 points below the all-days mean, rich minus cheap <= -10 points with t <= -2.5,
  same sign in both IS halves and OOS, and enough rich days with 1+ trading days to expiry.

## Step 2 (only for a gate that passes; `--step2 tail`)
- Buy: 1-lot long strangle K +/- w, 09:20 -> 15:15, overall stop Rs 1,000 or 1,500, on cheap days; all-days twin.
- Sell: 1-lot iron condor, short K +/- w, long 100 or 200 points further out, only with 1-4 trading days to expiry, overall
  stop Rs 1,500 or 2,000, on rich days; all-days twin.
- IS pick and pass bar as in the other round 12 specs: OOS >= +1 %/mo with t >= 2, no day < -3 %, no week < -5 %, peak margin
  <= Rs 1 lakh, the pick better than its all-days twin in IS and OOS, SPA_c p <= 0.10 over the cells tried.

## Risk limits (Rs 1 lakh)
Long strangle: premium only (about Rs 2-6k a lot), stop 1-1.5 %. Condor: margin must stay under Rs 1 lakh by the simulator's
SPAN proxy (two short legs x 2 % exposure plus the capped spread loss; step 2 drops any cell over it); the wings cap the loss
even if the stop slips. Expiry day is excluded from the sell arm because the 2 % ELM pushes two short legs past Rs 1 lakh.

## Data and how to run
The `data/sim` chain store (2021-11..2026-11).
```
python3 research/hunt/round12_risk_study.py --vix-csv "<dir>/INDIA VIX_minute.csv"     # gates (vov and tail together)
python3 research/hunt/round12_risk_study.py --vix-csv "<dir>/INDIA VIX_minute.csv" --step2 tail
```
Tested on made-up data only (flat-smile Black-Scholes chains): no false pass after the rounding fix above.
