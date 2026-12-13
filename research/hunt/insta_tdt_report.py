#!/usr/bin/env python3
"""Scores research/hunt/insta_tdt.py output: per-cell table, tdt/c13/c9 vs ctrl pairs, IS pick, neighbours, 2x slippage, doji.
Writes results/hunt/insta_time_dilation/SUMMARY.md (+ summary.json) and a section in results/hunt/LEADERBOARD.md.
Split 2025-01-01 (IS before, OOS from). Run after insta_tdt.py (plain, --slip2 --only ..., --doji ...)."""
import json, os, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "r15"))
import leaderboard as L
R = L.R
RAW = L.RAW
D = os.path.join(R, "insta_time_dilation")
os.makedirs(D, exist_ok=True)

s = json.load(open(os.path.join(RAW, "insta_tdt.json")))
s2 = json.load(open(os.path.join(RAW, "insta_tdt_slip2.json"))) if os.path.exists(os.path.join(RAW, "insta_tdt_slip2.json")) else {}
cells = {n: r for n, r in s.items() if not n.endswith(" doji")}
B = {n: L.blocks(r) for n, r in cells.items()}


def g(n, blk, k, default=0):
    return (B[n][blk] or {}).get(k, default)


def pertrade(n):
    t = g(n, "oos", "trades")
    return round(sum(x[1] for x in cells[n] if x[0] >= L.SPLIT) / t) if t else 0


elig = [n for n in B if L.ok_is(B[n])]
pick = max(elig, key=lambda n: B[n]["is"]["per_month_pct"]) if elig else None
hind = max(B, key=lambda n: g(n, "oos", "per_month_pct", -99))
tw = lambda n: n.replace(" tdt ", " ctrl ").replace(" c13 ", " ctrl ").replace(" c9 ", " ctrl ")

pairs = []
for n in B:
    for k in ("tdt", "c13", "c9"):
        if f" {k} " in n:
            c = tw(n)
            pairs.append({"cell": n, "twin": c, "oos_pct": g(n, "oos", "per_month_pct"), "twin_oos_pct": g(c, "oos", "per_month_pct"),
                          "diff_pct": round(g(n, "oos", "per_month_pct") - g(c, "oos", "per_month_pct"), 2),
                          "oos_per_trade": pertrade(n), "twin_per_trade": pertrade(c), "oos_trades": g(n, "oos", "trades"), "twin_trades": g(c, "oos", "trades")})
beats = {k: [sum(p["diff_pct"] > 0 for p in pairs if f" {k} " in p["cell"]), sum(f" {k} " in p["cell"] for p in pairs)] for k in ("tdt", "c13", "c9")}
beats_pt = {k: sum(p["oos_per_trade"] > p["twin_per_trade"] for p in pairs if f" {k} " in p["cell"]) for k in ("tdt", "c13", "c9")}
med = {k: round(statistics.median([p["diff_pct"] for p in pairs if f" {k} " in p["cell"]]), 2) for k in ("tdt", "c13", "c9")}
profit_oos = [n for n in B if g(n, "oos", "per_month_pct") > 0]


def neighbours(n):
    _, tf, ns, H, cnt = n.split()
    tfs, Hs = ["5m", "15m", "60m"], ["H3", "H5", "H13"]
    out = []
    for dt_ in (-1, 1):
        if 0 <= tfs.index(tf) + dt_ < 3: out.append(f"TDT {tfs[tfs.index(tf) + dt_]} {ns} {H} {cnt}")
        if 0 <= Hs.index(H) + dt_ < 3: out.append(f"TDT {tf} {ns} {Hs[Hs.index(H) + dt_]} {cnt}")
    return out


def row(n):
    return f"{n} | IS {g(n,'is','per_month_pct')} %/mo ({g(n,'is','trades')} tr) | OOS {g(n,'oos','per_month_pct')} %/mo ({g(n,'oos','trades')} tr, Rs {pertrade(n)}/trade), worst day {g(n,'oos','worst_day_pct')} %, week {g(n,'oos','worst_week_pct')} %, margin Rs {g(n,'all','peak_margin')}"


md = ["# insta_time_dilation: 'Time Dilation Theory' candle count (xaxis_9), Rs 1 lakh, NIFTY", "",
      "Python simulator (research/sim, same fills and charges as opt_engine: Rs 20/order, 0.5 % slippage, STT 0.15 % on sold premium, fees, GST), "
      "1-minute NIFTY spot + weekly option premiums. In-sample 2021-11..2024-12, out-of-sample 2025-01..2026-11 (23 months). Code: research/hunt/insta_tdt.py, insta_tdt_report.py.", "",
      "## Reading of the spec used (the simplest where it was silent)",
      "- Bars are 09:15-anchored resamples (5m/15m/60m; 60m ends with a 15-minute bar). The bar series is continuous across days, so a swing and its count survive the night; trades never do (no entry after 14:45, flat by 15:15, H = bars of the signal timeframe).",
      "- Swing low at bar i = lowest low of bars i-2..i+2 (ties count), confirmed at bar i+2; the latest confirmed swing (high or low) is the active one. `all` counts every bar from candle 1; `skipopp` skips opposite-colour bars; doji is neither colour (`doji` variant: counts as candle 1 for both, never opposite).",
      "- Signal at the close of candle N when its High (up-leg) is the highest since i (Low for down-leg). Up-leg buys the ATM PE, down-leg the ATM CE, current weekly expiry, expiry day included.",
      "- Stop on 1-minute closes beyond the signal bar's extreme; option -40 % or -Rs 2,000 per lot (cap2000); one position at a time; margin = premium only.", "",
      "## Result", ""]
if pick:
    ok = g(pick, "oos", "per_month_pct") >= 1.5 and g(pick, "oos", "trades") >= 40 and g(pick, "oos", "per_month_pct") > g(tw(pick), "oos", "per_month_pct")
    md += [f"**IS pick:** {row(pick)}. Twin ctrl: OOS {g(tw(pick),'oos','per_month_pct')} %/mo. **Pass bar (>= 1.5 %/mo on >= 40 trades and beats ctrl): {'PASS' if ok else 'FAIL, Tier 3'}.**"]
    nb = neighbours(pick)
    md += [f"- Neighbours (adjacent tf / H) OOS %/mo: " + ", ".join(f"{x.replace('TDT ','')} {g(x,'oos','per_month_pct')}" for x in nb) + f" -> {sum(g(x,'oos','per_month_pct') > 0 for x in nb)}/{len(nb)} positive."]
    if pick in s2:
        b2 = L.blocks(s2[pick]); md += [f"- 2x slippage on the pick: IS {b2['is'].get('per_month_pct')} %, OOS {b2['oos'].get('per_month_pct')} %/mo."]
    if pick + " doji" in s:
        bd = L.blocks(s[pick + " doji"]); md += [f"- doji variant of the pick: IS {bd['is'].get('per_month_pct')} %, OOS {bd['oos'].get('per_month_pct')} %/mo ({bd['oos'].get('trades')} trades)."]
else:
    md += ["No cell is IS-eligible (worst day >= -3 %, week >= -5 %, >= 30 IS trades)."]
md += ["", f"**Best OOS cell (hindsight, not a pick):** {row(hind)}; twin ctrl OOS {g(tw(hind),'oos','per_month_pct')} %/mo."]
if hind in s2:
    b2 = L.blocks(s2[hind]); md += [f"- at 2x slippage: IS {b2['is'].get('per_month_pct')} %, OOS {b2['oos'].get('per_month_pct')} %/mo. Neighbours OOS: " + ", ".join(f"{x.replace('TDT ','')} {g(x,'oos','per_month_pct')}" for x in neighbours(hind))]
if hind + " doji" in s:
    bd = L.blocks(s[hind + " doji"]); md += [f"- doji variant: IS {bd['is'].get('per_month_pct')}, OOS {bd['oos'].get('per_month_pct')} %/mo ({bd['oos'].get('trades')} trades)."]
md += ["", f"Cells profitable OOS: {len(profit_oos)}/72 ({', '.join(profit_oos)}); IS-profitable: {sum(g(n,'is','per_month_pct') > 0 for n in B)}/72; IS-eligible: {len(elig)}.", "",
       "## tdt / c13 / c9 vs ctrl twins (same tf, H, count), out of sample",
       f"- Cells beating their ctrl twin in OOS %/mo: tdt {beats['tdt'][0]}/{beats['tdt'][1]}, c13 {beats['c13'][0]}/{beats['c13'][1]}, c9 {beats['c9'][0]}/{beats['c9'][1]}; per trade: tdt {beats_pt['tdt']}/{beats['tdt'][1]}, c13 {beats_pt['c13']}/{beats['c13'][1]}, c9 {beats_pt['c9']}/{beats['c9'][1]}.",
       f"- Median paired difference (cell minus twin, %/mo OOS): tdt {med['tdt']}, c13 {med['c13']}, c9 {med['c9']}.",
       "- ctrl cells take 6 counts so they trade 2-4x as often; each trade loses on average, which is why ctrl looks worst in %/mo. The per-trade columns remove that.", "",
       "| cell | OOS %/mo | ctrl twin OOS %/mo | diff | OOS Rs/trade | twin Rs/trade | OOS trades | twin trades |", "|---|---|---|---|---|---|---|---|"]
md += [f"| {p['cell']} | {p['oos_pct']} | {p['twin_oos_pct']} | {p['diff_pct']} | {p['oos_per_trade']} | {p['twin_per_trade']} | {p['oos_trades']} | {p['twin_trades']} |" for p in pairs]
md += ["", "## Per-cell table (all 72)", "", "| cell | IS %/mo | IS trades | OOS %/mo | OOS trades | OOS Rs/trade | worst day % (all) | worst week % (all) | OOS worst day | OOS worst week | profitable months OOS | peak margin | 2x slip OOS %/mo |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
for n in B:
    sl = L.blocks(s2[n])["oos"].get("per_month_pct", "") if n in s2 else ""
    md.append(f"| {n[4:]} | {g(n,'is','per_month_pct')} | {g(n,'is','trades')} | {g(n,'oos','per_month_pct')} | {g(n,'oos','trades')} | {pertrade(n)} | {g(n,'all','worst_day_pct')} | {g(n,'all','worst_week_pct')} | {g(n,'oos','worst_day_pct')} | {g(n,'oos','worst_week_pct')} | {g(n,'oos','profitable_months','')} | {g(n,'all','peak_margin')} | {sl} |")
md += ["", "## Caveats",
       "- 60m cells have few signals (60m ctrl H13 skipopp has 188 trades total; c9/c13 60m only ~90 in 5 years), so any positive 60m number rests on tens of trades and a handful of winners (win rate ~20 %).",
       "- 2x slippage was run only on the pick, the best OOS cell, and the tdt/ctrl cells at 60m H5; the doji variant only on those two cells (spec: doji on the IS pick).",
       "- The spec's own pre-check (no bump at 13, fade no better at 7/9/13 than at control counts) agrees with the result above; the numbers are for a reading of the seller's method, not the seller's actual rules."]
open(os.path.join(D, "SUMMARY.md"), "w").write("\n".join(md) + "\n")
json.dump({"pick": pick, "pick_oos": B[pick]["oos"] if pick else None, "best_oos": hind, "best_oos_blocks": B[hind], "pairs": pairs, "beats_ctrl_pct": beats, "beats_ctrl_per_trade": beats_pt, "median_diff": med,
           "cells": {n: {k: {kk: vv for kk, vv in B[n][k].items()} for k in ("is", "oos", "all")} for n in B}}, open(os.path.join(D, "summary.json"), "w"), indent=1)

# leaderboard section
p = os.path.join(R, "LEADERBOARD.md")
t = open(p).read().split("\n## Instagram time dilation")[0].rstrip("\n") + "\n"
pk = B[pick]["oos"] if pick else {}
t += ("\n## Instagram time dilation (xaxis_9), Tier 3\n\n| Spec | IS-picked cell | IS %/mo | OOS %/mo | OOS trades | OOS worst day / week | Verdict |\n|---|---|---|---|---|---|---|\n"
      f"| insta_time_dilation | {pick} | {B[pick]['is']['per_month_pct'] if pick else '-'} | {pk.get('per_month_pct','-')} | {pk.get('trades','-')} | {pk.get('worst_day_pct','-')} / {pk.get('worst_week_pct','-')} | "
      f"FAIL: IS pick loses OOS; tdt beats its ctrl twin in {beats['tdt'][0]}/{beats['tdt'][1]} cells, c13 {beats['c13'][0]}/{beats['c13'][1]}, c9 {beats['c9'][0]}/{beats['c9'][1]} (OOS %/mo). "
      f"Best OOS cell {hind} ({g(hind,'oos','per_month_pct')} %/mo on {g(hind,'oos','trades')} trades) is hindsight on a tiny sample. See results/hunt/insta_time_dilation/SUMMARY.md. |\n")
open(p, "w").write(t)
print("\n".join(md[:30]))
