# round13_wiki_attention: do spikes in Wikipedia attention to Nifty / Sensex precede days of unusual movement?

Owner: round 13 session. Code: `research/hunt/round13_ideas.py wiki`.

## Why this is new
Retail attention was not used in any round (the Google "fear" index was dropped in round 10 because the Trends history cannot be pulled reliably from a cloud container).
Wikimedia's pageviews REST API is free, daily, back to 2015-07 and answers from this container, so the attention test is runnable.

## Source
Moat, Curme, Avakian, Kenett, Stanley and Preis, "Quantifying Wikipedia usage patterns before stock market moves", Scientific Reports 3:1801 (2013), read via search abstract: rises in views of
financially related pages preceded falls in the Dow Jones. A student thesis (Erasmus University) found weak evidence for implied volatility, none for historical volatility (not peer reviewed).
US index; no India study found. The effect may have decayed since 2013.

## Signal (known before 09:20 of D)
a(D) = mean over the pages NIFTY_50 and BSE_SENSEX (English Wikipedia, user agent only, all-access) of ln(views on calendar day D-1) minus the mean of ln(views) on the same weekday over the previous 8 weeks.
Terciles of a, cuts from IS (2015-08 to 2024-12; halves split 2021-01).

## Gate: as round13_realised_correlation (q, r_day, r_cc), IS 2015-2024.
