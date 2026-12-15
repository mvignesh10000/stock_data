# round16_refine (session-designed, round 16): three refinements of the calm-morning seller, specified before any run

Written 2026-12-15 before the option cells were run. Signal, day sets and splits are those of round 15 (`round15_ideas.py morning`): at entry E in
{10:30, 11:15, 12:30}, m = ln(realised 09:20..E / VIX-implied over the same minutes); CALM = IS bottom tercile of m at that E (cuts fixed on IS days only,
IS = ..2024-12, OOS = 2025-01 on). Nothing about the signal is re-fitted. Entry E, exit 15:15, overall MTM stop Rs 1,500 (as round 15), 1 lot of 65, engine
costs and margin unless a cell says otherwise. Non-calm days contribute 0 (so %/mo is over all months, as in round 15).

Why these three: round 15 found the calm-morning afternoon realised/implied gap (+0.33..+0.38) but 27 calm fly/condor series lost 0.8-1.9 %/mo IS and at
best -0.13 %/mo OOS. Two facts from the engine code frame the refinements (checked in `oms_simulator`, not guessed): (1) slippage per fill is
max(price x pct, min_slippage_pts = Rs 0.10), so a wing priced Rs 5-15 pays the Rs 0.10 floor, not 0.5 %: lowering the percentage alone changes only the
ATM legs; (2) brokerage is Rs 20 per order, so a four-leg fly costs Rs 160 per round trip before STT, a two-leg structure Rs 80.

## A. Two-leg structures (fewer orders, less wing cost; margin must stay <= Rs 1 lakh)
Structures (strikes in 50-point steps, "oN" = N strikes out of the money, "wN" = long wing N strikes beyond the short):
A1 put spread atm w4 (sell PE atm, buy PE otm4); A2 call spread atm w4; A3 put spread o2 w4 (sell PE otm2, buy PE otm6); A4 call spread o2 w4;
A5 naked strangle o6 (sell CE otm6 + PE otm6); A6 naked strangle o10.
x 3 entries = **18 cells**, tdte all. Each side is its own cell: the calm signal has no direction, so no side is chosen by hindsight. A5/A6 are expected to
exceed Rs 1 lakh margin (naked legs); they are included so the margin is measured, not assumed, and they count in the multiplicity.

## B. Same fly, cheaper execution (sensitivity of the round-15 fly to friction)
Fly n4 and fly n6 (round 15 cells) x 3 entries x two execution levels:
S1 = entry_slippage_pct 0.25, min_slippage_pts 0.05 (half of the default on every leg, wings included);
S2 = entry_slippage_pct 0.10, min_slippage_pts 0.05 (near-touch fills). Default (0.5 %, Rs 0.10) is the round-15 reference, re-run on the extended data
and not counted. No bid/ask history was available this session (the 1-second bid/ask Kaggle sets returned 403), so S1/S2 are sensitivities, **not**
calibrated fills; a pass here would only say "worth recording real spreads", never "tradable".
= 2 x 3 x 2 = **12 cells**.

## C. Expiry day only
tdte0 subset of the nine round-15 structures (fly n4, fly n6, condor short otm3/long otm7 x 3 entries), default costs = **9 cells**. (The tdte0 slices
were inside round 15's SPA but never singled out.) Intersections of C with S1/S2 are reported but are not eligible to pass.

## Diagnostics (not tested, cannot pass, only decompose the loss)
D0 frictionless (slippage 0, min 0, all costs 0) and D1 statutory costs only (slippage 0, engine costs) for the nine round-15 structures, calm days all and tdte0:
shows how much gross edge exists and what share each friction takes. Calm vs busy vs unconditional rows as in round 15.

## Multiple testing, fixed now
Cells in this round: 18 + 12 + 9 = **39**. The calm-morning family already had 27 calm series tried in round 15 on the same OOS days, so the family
size is **N = 66**. Bonferroni two-sided 5 % over 66: **|t| >= 3.37** is the clean bar (the 39-cell figure would be 3.22; the larger N is used because OOS
days are reused). The series are strongly correlated (same days, same signal), so Bonferroni is conservative; SPA_c (IS) over the 39 round-16 series is
the less conservative companion test.

## Gates (same as earlier rounds, pre-registered)
P1 (risk), both IS and OOS: peak margin <= Rs 1 lakh, worst day >= -3 % of Rs 1 lakh, worst week >= -5 %, >= 30 IS trades and >= 20 OOS trades.
P2 (edge) on the IS pick = best IS %/mo among series that pass P1, one pick per refinement (A, B, C): IS %/mo > 0, OOS %/mo >= 1.0, OOS t >= 2.0.
Tier 2 = P1 + P2 for a pick. Tier 1 = Tier 2 and IS t >= 3.37 and SPA_c p <= 0.10 and OOS %/mo >= 1.5 and >= 2/3 of neighbouring cells (same structure, other entries
or execution level) positive OOS. Hindsight best cells are listed but never count. If no series has IS %/mo > 0, the calm-morning seller is closed as a family
and the next idea must change the signal or the instrument, not the structure.
