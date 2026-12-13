# round5_client_crowding: fade retail traders' crowded index-futures positions

## Why this is a new source
Same new data as round5_fii_positioning.md (NSE participant-wise OI), other side of the market. SEBI's September 2024
press release headlines that "93 % of individual traders incurred losses in equity F&O between FY22 and FY24"
(https://www.sebi.gov.in/media-and-notifications/press-releases/sep-2024/updated-sebi-study-reveals-93-of-individual-traders-incurred-losses-in-equity-fando-between-fy22-and-fy24-aggregate-losses-exceed-1-8-lakh-crores-over-three-years_86906.html),
which is the usual reason traders give for fading the "Client" category. NSE's file shows how that category is
positioned in index futures each day. No earlier round used it.

## Rule (signal from day t's file; trade at 15:20 on day t+1)
- CLI_EXT: Client long % = long / (long + short) index-futures contracts, 5-day mean, against its trailing 250 trading
  days. At or above the 90th percentile: short for 5 or 20 trading days. At or below the 10th: long for 5 or 20 days.
- One trade at a time. Options, roll and Rs 2,000 trade stop exactly as round5_fii_positioning.md.

## How to run
Same script and data step as round5_fii_positioning.md; this spec is the two `CLI_EXT` rows (h5, h20) in Part A and
their six option cells in Part B.

## Pass bar
Same as round5_fii_positioning.md items 1, 2 and Part B, with the seven Part A cells counted together. In addition the
short arm must be positive on its own in 2021-26: if only the long arm works, the rule is the market's drift with a
filter on top, which round 4's Donchian and RSI(2) results already showed does not beat the drift control.

## What I expect
Retail traders are big option buyers, not necessarily big futures holders, so their futures positioning may be a weak
proxy for crowding; a fail here says little about retail option positioning, which this file does not report.
