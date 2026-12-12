# Round 15 results (run 2026-12-12), capital ₹1,00,000
Real 1-min NIFTY data, 5-year engine cache (2021-11..2026-11, 61 months); ZEN rows = 2017-20 monthly options. Scored with research/r15/score.py. Fit = peak margin ≤ capital, no day < −3%, no week < −5%.

| Strategy | % / month | worst day | worst week | max DD | peak margin | fits |
|---|---|---|---|---|---|---|
| S1 overnight put spread w50 | −0.3 to −0.5 | −2.3% | −2.3% | 20-30% | ₹70k | yes (loses) |
| S1 w100 / w150 | −0.2 / +0.1 | −4.2% / −6.1% | −4.0% / −5.9% | 13-15% | ₹75-78k | no (day stop) |
| S2 overnight call spread w50 | −0.5 | −1.7% | −1.9% | 33-34% | ₹71k | yes (loses) |
| S2 w100 / w150 | −0.3 / −0.04 | −3.2% / −4.5% | −3.2% / −4.3% | 28% | ₹75-79k | no |
| S3 expiry-day fly, 3-rs wings, sl 3000 / 2000 | +2.1 / +1.9 | −3.9% | −3.9% | 24-25% | ₹212k | no (margin 2x capital, day < −3%) |
| S3 fly w100 / w200 | +0.1 to +1.8 | −3.1 to −4.5% | same | 30-75% | ₹140-161k | no |
| S4 ORB debit spreads (all 8) | −6.8 to −8.4 | −1.8 to −3.2% | −5.3 to −7.3% | >400% | ₹132k | no |
| ZEN 2017-20 overnight spreads | −0.5 to −0.9 | −1.5 to −4.1% | −1.7 to −3.5% | 27-41% | ₹34-43k | mixed (all lose) |

Findings
- No tested structure meets all constraints with a positive return. Nothing approaches the 3-5%/month target.
- Narrow overnight spreads (S1/S2): negative or flat at every width and on 2017-20 too; the narrow width that fits the stops loses money.
- S3 is the only positive family (about +2%/month before margin), but it needs about ₹2 lakh margin and breaches the −3% day limit, so it does not fit ₹1 lakh.
- S4 (Nifty-proxy ORB debit spreads) loses heavily; the proxy is a poor model of the spread P&L and should not be relied on.
- Caveat: S4 is a proxy and S3 margin is the engine's approximation, not live Upstox margin. Not tested: other S3 sizing (e.g. smaller wing with 1 lot is already the minimum lot).

Data note: KAGGLE_API_TOKEN was not set in this container; Kaggle calls authenticated through the environment's credential proxy (kaggle CLI with a dummy token), so the datasets were downloaded with `kaggle datasets download` and restored by hand, since kaggle_sync.py's python auth rejects the dummy token.
