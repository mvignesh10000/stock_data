# round12_youtube_hero: three improved versions of the round 11 expiry-day lottery, declared before any run

Owner: round 12 session, 2026-12-14. Status: spec only. Code: `research/hunt/round12_youtube.py hero`. Parent: `round11_youtube_hero_zero`.

## What round 11 showed
All six cells negative IS and OOS (e1 no stop -5.5 points IS, stop50 -2.3 IS / -5.6 OOS); the mean 14:00-15:10 move is below the 14:00 straddle in every year, so the ticket is overpriced on average.

## Variants (base = e1: strike at 14:00, entry line 1.25 x the 14:00 open, buffer 4, target 2E - 4, 50 % stop, flat 15:10; expiry days only)
| id | change | reason |
|---|---|---|
| h1 | **realised-vs-implied filter**: trade only when the 09:15-14:00 spot range divided by the 14:00 ATM straddle is above its expanding median over earlier expiry days (needs 20 earlier days) | the ticket is overpriced on average; on days when the market has already moved more than it was priced for, the last hour may too (volatility clustering); causal median, no fitted number |
| h2 | **later start**: strike and line at 14:30, trigger window 14:30-14:50 | the overpricing may shrink as the clock runs down; the ticket is cheaper in points |
| h3 | **exit = 50 % trail from the peak premium** (floor at the 50 % stop), no fixed 2E target | the 2E cap removes the right tail that a lottery depends on |

## Gates (same as round 11; IS 2021-11..2024-12, OOS 2025-01 on)
IS gross mean per trade >= mean friction, t >= 2, OOS gross mean > 0. 12 cells in the whole round: clean only with IS t >= 2.64.
