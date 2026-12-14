# round13_narrow_leadership: when the index has been carried by a few names (cap-weight beats equal-weight), is it more fragile?

Owner: round 13 session. Code: `research/hunt/round13_ideas.py narrow`.

## Why this is new
Closest: round 8 sector_dispersion and sector breadth (one-day morning dispersion, failed), round 8 heavyweight_lead (minute lead-lag, failed), round12 heavyweight_gap
(one stock's day gap as a vol signal; index gate passed, options failed). None uses the **multi-day gap between the cap-weighted index and the equal-weight basket of its
own 50 stocks** (narrow versus broad advance) as a state variable for next-day volatility or direction.

## Source
Practitioner research only, no peer-reviewed predictive test found by search: S&P DJI "Worth the Weight" (equal weight tends to lead when concentration falls) and a CFA Institute
blog on Hartford data 1964-2024 ("elevated concentration ... often come before heightened volatility and drawdowns in the largest stocks"), both read via search summaries. FTSE Russell
argues the spread alone is not a reliable signal. So this is an inference to be tested, not a documented effect for India.

## Signal (known before 09:20)
s(D) = sum over the 10 sessions before D of [mean over the 50 stocks of the daily log close-to-close return minus the Nifty daily log return] (stock returns beyond +-25 % dropped as splits).
Negative s = the index beat the average stock (narrow leadership). Terciles of s, cuts from IS.

## Gate: as round13_realised_correlation (q, r_day, r_cc; same thresholds and halves/OOS rule). Options stage only if a target passes.
