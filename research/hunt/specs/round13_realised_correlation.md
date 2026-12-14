# round13_realised_correlation: do falling stock-to-stock correlations tell an index-option seller that the index will under-deliver?

Owner: round 13 session (no round13 specs were pushed, so designed here). Code: `research/hunt/round13_ideas.py corr`.

## Why this is new
TESTED_FAMILIES has index-level volatility timers (VIX level, IV vs RV, rv20, vov, narrow range) and two cross-section ideas that used
single names or sectors (round 8 sector_dispersion: sector dispersion in the morning; round12 heavyweight_gap: one stock's gap).
None measures the **average pairwise correlation of the 50 constituents** (from their own 1-minute returns), which is the quantity that
separates index variance from the variance of its parts. An index option seller is short correlation. If recent realised correlation
has dropped, the index has less variance than its parts imply, and VIX (which was built from index options) may still price the old correlation.

## Source
Driessen, Maenhout and Vilkov, "The price of correlation risk: evidence from equity options", Journal of Finance 64(3), 2009, pp. 1377-1406
(read as abstract and bibliographic pages only): priced correlation risk from index and single-stock option prices; the premium cannot be
exploited with realistic trading frictions. S&P 100 data, not India; the Nifty version is untested. Counter-evidence is the abstract itself (frictions).

## Signal (known before 09:20)
rho_d for each past session = (N^2 Vp - sum s_i^2) / ((sum s_i)^2 - sum s_i^2) from 5-minute close-to-close returns of the Nifty 50 stocks
(Vp = realised variance of the equal-weight basket, s_i^2 = stock i's realised variance, N >= 40 stocks with >= 70 of 74 bars).
z(D) = (mean rho over the 5 sessions before D - mean over the 60 sessions before that) / sd over those 60. Terciles of z, cuts from IS only.

## Gate (index level; options only if it passes)
Target q = ln(realised Nifty vol 09:20-15:15 / India VIX-implied move at 09:20) (as rounds 8, 10, 12). Top tercile minus bottom tercile of z:
IS |diff| >= 0.06 with |t| >= 2.5, NW(5) regression of q on z with ln VIX, ln yesterday's realised vol and |gap| as controls |t| >= 2.5,
same sign in both IS halves and in OOS (2025-01 on). Also reported: r_day and r_cc (bps; direction gate 15 bps, |t| >= 2.5).
IS = 2021-06 (first stock date) to 2024-12. If it passes: Round-8 cells (straddle buy if q > 0, iron fly sell if q < 0) on the flagged tercile.
Tests in the round: 4 specs x 3 targets = 12; read t >= 2.9 as clean.
