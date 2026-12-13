# insta_time_dilation: 'Time Dilation Theory' candle count (xaxis_9), Rs 1 lakh, NIFTY

Python simulator (research/sim, same fills and charges as opt_engine: Rs 20/order, 0.5 % slippage, STT 0.15 % on sold premium, fees, GST), 1-minute NIFTY spot + weekly option premiums. In-sample 2021-11..2024-12, out-of-sample 2025-01..2026-11 (23 months). Code: research/hunt/insta_tdt.py, insta_tdt_report.py.

## Reading of the spec used (the simplest where it was silent)
- Bars are 09:15-anchored resamples (5m/15m/60m; 60m ends with a 15-minute bar). The bar series is continuous across days, so a swing and its count survive the night; trades never do (no entry after 14:45, flat by 15:15, H = bars of the signal timeframe).
- Swing low at bar i = lowest low of bars i-2..i+2 (ties count), confirmed at bar i+2; the latest confirmed swing (high or low) is the active one. `all` counts every bar from candle 1; `skipopp` skips opposite-colour bars; doji is neither colour (`doji` variant: counts as candle 1 for both, never opposite).
- Signal at the close of candle N when its High (up-leg) is the highest since i (Low for down-leg). Up-leg buys the ATM PE, down-leg the ATM CE, current weekly expiry, expiry day included.
- Stop on 1-minute closes beyond the signal bar's extreme; option -40 % or -Rs 2,000 per lot (cap2000); one position at a time; margin = premium only.

## Result

**IS pick:** TDT 5m c13 H13 all | IS 0.0 %/mo (100 tr) | OOS -1.57 %/mo (54 tr, Rs -645/trade), worst day -2.61 %, week -3.5 %, margin Rs 13642. Twin ctrl: OOS -17.14 %/mo. **Pass bar (>= 1.5 %/mo on >= 40 trades and beats ctrl): FAIL, Tier 3.**
- Neighbours (adjacent tf / H) OOS %/mo: 5m c13 H5 all -0.86, 15m c13 H13 all -0.06 -> 0/2 positive.
- 2x slippage on the pick: IS -0.19 %, OOS -1.76 %/mo.
- doji variant of the pick: IS 0.01 %, OOS -1.57 %/mo (54 trades).

**Best OOS cell (hindsight, not a pick):** TDT 60m c9 H5 all | IS -0.59 %/mo (63 tr) | OOS 2.09 %/mo (30 tr, Rs 1546/trade), worst day -2.6 %, week -3.91 %, margin Rs 40043; twin ctrl OOS -3.7 %/mo.
- at 2x slippage: IS -0.7 %, OOS 1.97 %/mo. Neighbours OOS: 15m c9 H5 all -1.5, 60m c9 H3 all 1.56, 60m c9 H13 all 2.09
- doji variant: IS -0.59, OOS 2.09 %/mo (30 trades).

Cells profitable OOS: 6/72 (TDT 60m tdt H3 all, TDT 60m tdt H5 all, TDT 60m tdt H13 all, TDT 60m c9 H3 all, TDT 60m c9 H5 all, TDT 60m c9 H13 all); IS-profitable: 3/72; IS-eligible: 24.

## tdt / c13 / c9 vs ctrl twins (same tf, H, count), out of sample
- Cells beating their ctrl twin in OOS %/mo: tdt 15/18, c13 18/18, c9 18/18; per trade: tdt 12/18, c13 11/18, c9 16/18.
- Median paired difference (cell minus twin, %/mo OOS): tdt 3.42, c13 4.7, c9 5.05.
- ctrl cells take 6 counts so they trade 2-4x as often; each trade loses on average, which is why ctrl looks worst in %/mo. The per-trade columns remove that.

| cell | OOS %/mo | ctrl twin OOS %/mo | diff | OOS Rs/trade | twin Rs/trade | OOS trades | twin trades |
|---|---|---|---|---|---|---|---|
| TDT 15m tdt H5 all | -2.51 | -9.21 | 6.7 | -225 | -580 | 247 | 352 |
| TDT 5m tdt H3 all | -9.43 | -16.97 | 7.54 | -489 | -832 | 427 | 452 |
| TDT 5m tdt H3 skipopp | -4.05 | -6.44 | 2.39 | -300 | -355 | 299 | 401 |
| TDT 5m tdt H5 all | -10.88 | -19.56 | 8.68 | -564 | -958 | 427 | 452 |
| TDT 5m tdt H5 skipopp | -4.71 | -8.22 | 3.51 | -349 | -454 | 299 | 401 |
| TDT 5m tdt H13 all | -10.34 | -17.14 | 6.8 | -536 | -840 | 427 | 452 |
| TDT 5m tdt H13 skipopp | -6.81 | -5.91 | -0.9 | -505 | -326 | 299 | 401 |
| TDT 5m c13 H3 all | -0.6 | -16.97 | 16.37 | -244 | -832 | 54 | 452 |
| TDT 5m c13 H3 skipopp | -0.03 | -6.44 | 6.41 | -113 | -355 | 6 | 401 |
| TDT 5m c13 H5 all | -0.86 | -19.56 | 18.7 | -354 | -958 | 54 | 452 |
| TDT 5m c13 H5 skipopp | -0.08 | -8.22 | 8.14 | -311 | -454 | 6 | 401 |
| TDT 5m c13 H13 all | -1.57 | -17.14 | 15.57 | -645 | -840 | 54 | 452 |
| TDT 5m c13 H13 skipopp | -0.11 | -5.91 | 5.8 | -421 | -326 | 6 | 401 |
| TDT 5m c9 H3 all | -2.44 | -16.97 | 14.53 | -199 | -832 | 272 | 452 |
| TDT 5m c9 H3 skipopp | -1.01 | -6.44 | 5.43 | -194 | -355 | 115 | 401 |
| TDT 5m c9 H5 all | -2.6 | -19.56 | 16.96 | -212 | -958 | 272 | 452 |
| TDT 5m c9 H5 skipopp | -1.2 | -8.22 | 7.02 | -232 | -454 | 115 | 401 |
| TDT 5m c9 H13 all | -2.73 | -17.14 | 14.41 | -222 | -840 | 272 | 452 |
| TDT 5m c9 H13 skipopp | -1.62 | -5.91 | 4.29 | -312 | -326 | 115 | 401 |
| TDT 15m tdt H3 all | -2.66 | -9.24 | 6.58 | -239 | -581 | 247 | 352 |
| TDT 15m tdt H3 skipopp | -1.98 | -3.76 | 1.78 | -345 | -389 | 127 | 214 |
| TDT 15m tdt H5 skipopp | -3.06 | -2.33 | -0.73 | -533 | -241 | 127 | 214 |
| TDT 15m tdt H13 all | -2.35 | -5.98 | 3.63 | -211 | -376 | 247 | 352 |
| TDT 15m tdt H13 skipopp | -3.12 | -2.58 | -0.54 | -544 | -267 | 127 | 214 |
| TDT 15m c13 H3 all | -0.31 | -9.24 | 8.93 | -344 | -581 | 20 | 352 |
| TDT 15m c13 H3 skipopp | -0.17 | -3.76 | 3.59 | -620 | -389 | 6 | 214 |
| TDT 15m c13 H5 all | -0.27 | -9.21 | 8.94 | -302 | -580 | 20 | 352 |
| TDT 15m c13 H5 skipopp | -0.18 | -2.33 | 2.15 | -655 | -241 | 6 | 214 |
| TDT 15m c13 H13 all | -0.06 | -5.98 | 5.92 | -71 | -376 | 20 | 352 |
| TDT 15m c13 H13 skipopp | -0.18 | -2.58 | 2.4 | -655 | -267 | 6 | 214 |
| TDT 15m c9 H3 all | -1.5 | -9.24 | 7.74 | -272 | -581 | 122 | 352 |
| TDT 15m c9 H3 skipopp | -0.45 | -3.76 | 3.31 | -206 | -389 | 48 | 214 |
| TDT 15m c9 H5 all | -1.5 | -9.21 | 7.71 | -272 | -580 | 122 | 352 |
| TDT 15m c9 H5 skipopp | -0.64 | -2.33 | 1.69 | -295 | -241 | 48 | 214 |
| TDT 15m c9 H13 all | -2.57 | -5.98 | 3.41 | -466 | -376 | 122 | 352 |
| TDT 15m c9 H13 skipopp | -0.35 | -2.58 | 2.23 | -160 | -267 | 48 | 214 |
| TDT 60m tdt H3 all | 0.21 | -3.12 | 3.33 | 52 | -507 | 88 | 136 |
| TDT 60m tdt H3 skipopp | -0.53 | -0.86 | 0.33 | -338 | -264 | 35 | 72 |
| TDT 60m tdt H5 all | 1.19 | -3.7 | 4.89 | 298 | -603 | 88 | 136 |
| TDT 60m tdt H5 skipopp | -0.81 | -1.48 | 0.67 | -512 | -454 | 35 | 72 |
| TDT 60m tdt H13 all | 1.19 | -3.7 | 4.89 | 298 | -603 | 88 | 136 |
| TDT 60m tdt H13 skipopp | -0.81 | -1.48 | 0.67 | -512 | -454 | 35 | 72 |
| TDT 60m c13 H3 all | -0.16 | -3.12 | 2.96 | -1716 | -507 | 2 | 136 |
| TDT 60m c13 H3 skipopp | 0.0 | -0.86 | 0.86 | 0 | -264 | 0 | 72 |
| TDT 60m c13 H5 all | -0.16 | -3.7 | 3.54 | -1716 | -603 | 2 | 136 |
| TDT 60m c13 H5 skipopp | 0.0 | -1.48 | 1.48 | 0 | -454 | 0 | 72 |
| TDT 60m c13 H13 all | -0.16 | -3.7 | 3.54 | -1716 | -603 | 2 | 136 |
| TDT 60m c13 H13 skipopp | 0.0 | -1.48 | 1.48 | 0 | -454 | 0 | 72 |
| TDT 60m c9 H3 all | 1.56 | -3.12 | 4.68 | 1150 | -507 | 30 | 136 |
| TDT 60m c9 H3 skipopp | -0.03 | -0.86 | 0.83 | -62 | -264 | 12 | 72 |
| TDT 60m c9 H5 all | 2.09 | -3.7 | 5.79 | 1546 | -603 | 30 | 136 |
| TDT 60m c9 H5 skipopp | -0.22 | -1.48 | 1.26 | -406 | -454 | 12 | 72 |
| TDT 60m c9 H13 all | 2.09 | -3.7 | 5.79 | 1546 | -603 | 30 | 136 |
| TDT 60m c9 H13 skipopp | -0.22 | -1.48 | 1.26 | -406 | -454 | 12 | 72 |

## Per-cell table (all 72)

| cell | IS %/mo | IS trades | OOS %/mo | OOS trades | OOS Rs/trade | worst day % (all) | worst week % (all) | OOS worst day | OOS worst week | profitable months OOS | peak margin | 2x slip OOS %/mo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 15m tdt H5 all | -3.68 | 493 | -2.51 | 247 | -225 | -3.91 | -7.91 | -3.89 | -6.75 | 5/23 | 15174 |  |
| 5m tdt H3 all | -9.37 | 711 | -9.43 | 427 | -489 | -5.25 | -11.4 | -4.96 | -11.4 | 1/23 | 6016 |  |
| 5m tdt H3 skipopp | -3.39 | 478 | -4.05 | 299 | -300 | -2.77 | -7.34 | -2.77 | -6.2 | 4/23 | 4812 |  |
| 5m tdt H5 all | -10.13 | 711 | -10.88 | 427 | -564 | -6.14 | -11.31 | -5.18 | -11.31 | 0/23 | 6927 |  |
| 5m tdt H5 skipopp | -3.94 | 478 | -4.71 | 299 | -349 | -2.94 | -7.22 | -2.94 | -6.12 | 2/23 | 6378 |  |
| 5m tdt H13 all | -8.75 | 711 | -10.34 | 427 | -536 | -7.01 | -14.16 | -7.01 | -14.16 | 2/23 | 16887 |  |
| 5m tdt H13 skipopp | -4.11 | 478 | -6.81 | 299 | -505 | -3.82 | -7.22 | -3.41 | -7.22 | 4/23 | 9782 |  |
| 5m c13 H3 all | -0.2 | 100 | -0.6 | 54 | -244 | -1.71 | -2.29 | -1.71 | -2.29 | 5/23 | 4199 |  |
| 5m c13 H3 skipopp | -0.1 | 18 | -0.03 | 6 | -113 | -0.89 | -0.89 | -0.69 | -0.69 | 2/23 | 2220 |  |
| 5m c13 H5 all | -0.33 | 100 | -0.86 | 54 | -354 | -2.61 | -2.39 | -2.61 | -2.39 | 2/23 | 4199 |  |
| 5m c13 H5 skipopp | -0.1 | 18 | -0.08 | 6 | -311 | -0.89 | -0.89 | -0.69 | -0.69 | 1/23 | 2322 |  |
| 5m c13 H13 all | 0.0 | 100 | -1.57 | 54 | -645 | -2.61 | -3.5 | -2.61 | -3.5 | 2/23 | 13642 | -1.76 |
| 5m c13 H13 skipopp | -0.13 | 18 | -0.11 | 6 | -421 | -1.43 | -1.43 | -1.43 | -1.43 | 1/23 | 2322 |  |
| 5m c9 H3 all | -2.72 | 478 | -2.44 | 272 | -199 | -2.6 | -4.18 | -2.28 | -3.97 | 2/23 | 3885 |  |
| 5m c9 H3 skipopp | -0.81 | 185 | -1.01 | 115 | -194 | -1.67 | -4.21 | -1.67 | -4.21 | 3/23 | 4812 |  |
| 5m c9 H5 all | -2.65 | 478 | -2.6 | 272 | -212 | -2.65 | -4.42 | -2.65 | -4.42 | 3/23 | 6378 |  |
| 5m c9 H5 skipopp | -1.05 | 185 | -1.2 | 115 | -232 | -2.11 | -4.21 | -2.11 | -4.21 | 6/23 | 4812 |  |
| 5m c9 H13 all | -3.07 | 478 | -2.73 | 272 | -222 | -4.34 | -5.61 | -4.34 | -5.61 | 2/23 | 9782 |  |
| 5m c9 H13 skipopp | -0.93 | 185 | -1.62 | 115 | -312 | -2.11 | -4.21 | -2.11 | -4.21 | 4/23 | 9508 |  |
| 5m ctrl H3 all | -15.28 | 761 | -16.97 | 452 | -832 | -9.11 | -20.31 | -9.11 | -14.9 | 1/23 | 5171 |  |
| 5m ctrl H3 skipopp | -5.89 | 647 | -6.44 | 401 | -355 | -5.0 | -7.7 | -5.0 | -7.7 | 3/23 | 5143 |  |
| 5m ctrl H5 all | -15.17 | 761 | -19.56 | 452 | -958 | -9.11 | -21.77 | -9.11 | -13.9 | 1/23 | 12761 |  |
| 5m ctrl H5 skipopp | -5.79 | 647 | -8.22 | 401 | -454 | -4.56 | -8.2 | -4.56 | -7.71 | 1/23 | 9562 |  |
| 5m ctrl H13 all | -12.93 | 761 | -17.14 | 452 | -840 | -10.67 | -22.61 | -10.67 | -18.99 | 1/23 | 23410 |  |
| 5m ctrl H13 skipopp | -6.48 | 647 | -5.91 | 401 | -326 | -4.8 | -11.32 | -4.8 | -11.32 | 5/23 | 15723 |  |
| 15m tdt H3 all | -3.82 | 493 | -2.66 | 247 | -239 | -3.91 | -6.94 | -3.89 | -6.39 | 5/23 | 15174 |  |
| 15m tdt H3 skipopp | -1.45 | 242 | -1.98 | 127 | -345 | -3.36 | -4.33 | -2.66 | -4.33 | 3/23 | 7332 |  |
| 15m tdt H5 skipopp | -1.35 | 243 | -3.06 | 127 | -533 | -4.16 | -5.73 | -2.66 | -5.73 | 3/23 | 10832 |  |
| 15m tdt H13 all | -2.88 | 493 | -2.35 | 247 | -211 | -4.76 | -8.05 | -4.76 | -8.05 | 7/23 | 40043 |  |
| 15m tdt H13 skipopp | -0.75 | 243 | -3.12 | 127 | -544 | -4.16 | -5.78 | -2.66 | -5.73 | 4/23 | 30114 |  |
| 15m c13 H3 all | -0.34 | 58 | -0.31 | 20 | -344 | -2.35 | -3.17 | -2.24 | -3.17 | 4/23 | 3399 |  |
| 15m c13 H3 skipopp | -0.09 | 13 | -0.17 | 6 | -620 | -1.04 | -1.04 | -1.04 | -1.04 | 0/23 | 1497 |  |
| 15m c13 H5 all | -0.32 | 58 | -0.27 | 20 | -302 | -2.35 | -3.73 | -2.24 | -3.73 | 3/23 | 6627 |  |
| 15m c13 H5 skipopp | -0.12 | 13 | -0.18 | 6 | -655 | -1.04 | -1.04 | -1.04 | -1.04 | 0/23 | 1497 |  |
| 15m c13 H13 all | -0.42 | 58 | -0.06 | 20 | -71 | -2.35 | -3.73 | -2.27 | -3.73 | 3/23 | 11932 |  |
| 15m c13 H13 skipopp | -0.14 | 13 | -0.18 | 6 | -655 | -1.67 | -1.67 | -1.04 | -1.04 | 0/23 | 1497 |  |
| 15m c9 H3 all | -1.18 | 219 | -1.5 | 122 | -272 | -2.36 | -4.56 | -2.36 | -4.56 | 3/23 | 5905 |  |
| 15m c9 H3 skipopp | -0.45 | 105 | -0.45 | 48 | -206 | -2.31 | -3.16 | -1.21 | -1.43 | 5/23 | 3227 |  |
| 15m c9 H5 all | -1.06 | 219 | -1.5 | 122 | -272 | -2.64 | -4.56 | -2.64 | -4.56 | 6/23 | 6770 |  |
| 15m c9 H5 skipopp | -0.67 | 105 | -0.64 | 48 | -295 | -2.31 | -3.16 | -1.21 | -1.81 | 4/23 | 4441 |  |
| 15m c9 H13 all | -0.73 | 219 | -2.57 | 122 | -466 | -2.64 | -4.56 | -2.64 | -4.56 | 2/23 | 14245 |  |
| 15m c9 H13 skipopp | -0.2 | 105 | -0.35 | 48 | -160 | -2.31 | -3.16 | -1.21 | -1.81 | 3/23 | 16798 |  |
| 15m ctrl H3 all | -7.81 | 628 | -9.24 | 352 | -581 | -6.69 | -14.41 | -6.59 | -14.41 | 3/23 | 15761 |  |
| 15m ctrl H3 skipopp | -3.81 | 395 | -3.76 | 214 | -389 | -7.22 | -5.13 | -4.67 | -4.94 | 3/23 | 9495 |  |
| 15m ctrl H5 all | -8.6 | 628 | -9.21 | 352 | -580 | -6.82 | -15.32 | -6.82 | -15.32 | 3/23 | 21442 |  |
| 15m ctrl H5 skipopp | -3.8 | 395 | -2.33 | 214 | -241 | -8.01 | -5.21 | -4.67 | -5.19 | 5/23 | 21442 |  |
| 15m ctrl H13 all | -7.52 | 628 | -5.98 | 352 | -376 | -6.77 | -13.11 | -6.77 | -13.11 | 5/23 | 30712 |  |
| 15m ctrl H13 skipopp | -3.41 | 395 | -2.58 | 214 | -267 | -8.01 | -7.14 | -4.67 | -7.14 | 8/23 | 40043 |  |
| 60m tdt H3 all | -0.07 | 153 | 0.21 | 88 | 52 | -4.87 | -6.94 | -4.87 | -6.94 | 10/23 | 40043 |  |
| 60m tdt H3 skipopp | -0.01 | 76 | -0.53 | 35 | -338 | -2.77 | -2.77 | -2.77 | -2.77 | 7/23 | 27224 |  |
| 60m tdt H5 all | -0.49 | 153 | 1.19 | 88 | 298 | -4.87 | -7.16 | -4.87 | -6.94 | 10/23 | 40043 | 0.85 |
| 60m tdt H5 skipopp | -0.33 | 76 | -0.81 | 35 | -512 | -2.77 | -2.82 | -2.77 | -2.77 | 6/23 | 28714 |  |
| 60m tdt H13 all | -0.49 | 153 | 1.19 | 88 | 298 | -4.87 | -7.16 | -4.87 | -6.94 | 10/23 | 40043 |  |
| 60m tdt H13 skipopp | -0.33 | 76 | -0.81 | 35 | -512 | -2.77 | -2.82 | -2.77 | -2.77 | 6/23 | 28714 |  |
| 60m c13 H3 all | 0.3 | 8 | -0.16 | 2 | -1716 | -1.76 | -1.76 | -1.76 | -1.76 | 0/23 | 16029 |  |
| 60m c13 H3 skipopp | -0.0 | 3 | 0.0 | 0 | 0 | -0.57 | -0.57 | 0.0 | 0.0 | 0/23 | 3321 |  |
| 60m c13 H5 all | 0.01 | 8 | -0.16 | 2 | -1716 | -1.76 | -1.76 | -1.76 | -1.76 | 0/23 | 16234 |  |
| 60m c13 H5 skipopp | -0.05 | 3 | 0.0 | 0 | 0 | -0.8 | -0.8 | 0.0 | 0.0 | 0/23 | 3321 |  |
| 60m c13 H13 all | 0.01 | 8 | -0.16 | 2 | -1716 | -1.76 | -1.76 | -1.76 | -1.76 | 0/23 | 16234 |  |
| 60m c13 H13 skipopp | -0.05 | 3 | 0.0 | 0 | 0 | -0.8 | -0.8 | 0.0 | 0.0 | 0/23 | 3321 |  |
| 60m c9 H3 all | -0.43 | 63 | 1.56 | 30 | 1150 | -2.6 | -3.91 | -2.6 | -3.91 | 9/23 | 40043 |  |
| 60m c9 H3 skipopp | -0.03 | 20 | -0.03 | 12 | -62 | -2.54 | -2.54 | -1.56 | -1.56 | 4/23 | 10387 |  |
| 60m c9 H5 all | -0.59 | 63 | 2.09 | 30 | 1546 | -2.6 | -3.91 | -2.6 | -3.91 | 9/23 | 40043 | 1.97 |
| 60m c9 H5 skipopp | -0.2 | 20 | -0.22 | 12 | -406 | -2.54 | -2.54 | -1.75 | -1.75 | 3/23 | 11292 |  |
| 60m c9 H13 all | -0.59 | 63 | 2.09 | 30 | 1546 | -2.6 | -3.91 | -2.6 | -3.91 | 9/23 | 40043 |  |
| 60m c9 H13 skipopp | -0.2 | 20 | -0.22 | 12 | -406 | -2.54 | -2.54 | -1.75 | -1.75 | 3/23 | 11292 |  |
| 60m ctrl H3 all | -1.8 | 253 | -3.12 | 136 | -507 | -6.21 | -8.65 | -6.21 | -8.65 | 3/23 | 27224 |  |
| 60m ctrl H3 skipopp | -1.0 | 116 | -0.86 | 72 | -264 | -4.87 | -6.48 | -4.87 | -6.17 | 6/23 | 16029 |  |
| 60m ctrl H5 all | -2.09 | 253 | -3.7 | 136 | -603 | -6.21 | -8.65 | -6.21 | -8.65 | 3/23 | 28714 | -4.3 |
| 60m ctrl H5 skipopp | -1.39 | 116 | -1.48 | 72 | -454 | -4.87 | -6.48 | -4.87 | -6.17 | 6/23 | 16234 |  |
| 60m ctrl H13 all | -2.09 | 253 | -3.7 | 136 | -603 | -6.21 | -8.65 | -6.21 | -8.65 | 3/23 | 28714 |  |
| 60m ctrl H13 skipopp | -1.39 | 116 | -1.48 | 72 | -454 | -4.87 | -6.48 | -4.87 | -6.17 | 6/23 | 16234 |  |

## Caveats
- 60m cells have few signals (60m ctrl H13 skipopp has 188 trades total; c9/c13 60m only ~90 in 5 years), so any positive 60m number rests on tens of trades and a handful of winners (win rate ~20 %).
- 2x slippage was run only on the pick, the best OOS cell, and the tdt/ctrl cells at 60m H5; the doji variant only on those two cells (spec: doji on the IS pick).
- The spec's own pre-check (no bump at 13, fade no better at 7/9/13 than at control counts) agrees with the result above; the numbers are for a reading of the seller's method, not the seller's actual rules.
