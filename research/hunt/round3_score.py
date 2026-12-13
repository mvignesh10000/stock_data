#!/usr/bin/env python3
"""Round-3 scoring: collects the round-3 sweeps (results/hunt/raw) and the per-script outputs into results/hunt/round3_*.json
and appends a Round 3 section to results/hunt/LEADERBOARD.md. Split 2025-01-01. Run after the sweeps listed in the round3 specs."""
import json, math, os, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "r15"))
import leaderboard as L
from score import load, score
from round2_score import tstat, split, join
R, RAW = L.R, L.RAW
J = lambda f: json.load(open(os.path.join(R, f)))
OUT = {}


def oos(rows, hi=99999999):
    return score([x for x in rows if L.SPLIT <= x[0] <= hi], 100000)


def trend_delta():
    n, s = load(os.path.join(RAW, "round3_trend_delta_nifty.json")), load(os.path.join(RAW, "round3_trend_delta_sensex.json"))
    elig = {k: v for k, v in n.items() if sum(x[1] != 0 for x in split(v)[0]) >= 40 and min(x[1] for x in split(v)[0]) >= -3000}
    pick = max(elig, key=lambda k: tstat(split(elig[k])[0])) if elig else None
    o = {}
    if pick:
        so = oos(n[pick]); sx = s.get(pick.replace("nifty", "sensex").replace("slpts20", "slpts66").replace("slpts30", "slpts99").replace("slpts40", "slpts132"))
        o["pick"] = {"name": pick, "is": L.brief(score(split(n[pick])[0], 100000)), "oos": L.brief(so), "oos_tstat": round(tstat(split(n[pick])[1]), 2),
                     "sensex_same_params": L.brief(oos(sx)) if sx else None}
    depth = {}
    for d in ("itm0", "itm1", "itm2", "itm4"):
        k = f"R3D nifty z0.7 {d} slpts30 x1525"
        v = [x[1] for x in n.get(k, []) if x[0] >= L.SPLIT and x[1] != 0]
        depth[d] = {"oos_trades": len(v), "mean_per_trade": round(sum(v) / len(v)) if v else None, "mean_over_rupee_stop": round(sum(v) / len(v) / (30 * 65), 3) if v else None,
                    "oos_pct_per_month": oos(n[k]).get("per_month_pct") if k in n else None}
    o["depth_prediction_z0.7_30pts_1525"] = depth
    o["snoop_A"] = {k: J("round3_snoop_A.json")[k] for k in ("best", "best_t", "reality_check_p", "spa_c_p")}
    o["cells_fit_and_profitable_oos"] = sum(1 for v in n.values() if oos(v) and oos(v)["per_month_pct"] > 0 and oos(v)["worst_day_pct"] >= -3 and oos(v)["worst_week_pct"] >= -5)
    o["cells"] = len(n)
    if pick:
        p = o["pick"]; o["pass"] = bool(p["oos"]["per_month_pct"] >= 1.5 and p["oos_tstat"] >= 2 and p["oos"]["worst_day_pct"] >= -3 and p["oos"]["worst_week_pct"] >= -5 and o["snoop_A"]["spa_c_p"] <= 0.10)
    return o


def nearmiss():
    n = load(os.path.join(RAW, "round3_settle_nearmiss_nifty.json")); s = load(os.path.join(RAW, "round3_settle_nearmiss_sensex.json"))
    lim = 20260731
    rows, wins = [], 0
    for k in n:
        if k.startswith("R3B") and k.endswith("xsettle"):
            c = k[:-7] + "x1515"
            a, b = oos(n[k], lim), oos(n[c], lim)
            rows.append({"cfg": k[4:-8], "settle": L.brief(a), "settle_tstat": round(tstat([x for x in n[k] if L.SPLIT <= x[0] <= lim]), 2), "x1515": L.brief(b)})
            wins += a["per_month_pct"] > b["per_month_pct"]
    pick = "R3B nifty d0 t1230 z0.7 itm1 sl35 xsettle"
    pk = next(r for r in rows if r["cfg"].startswith("nifty d0 t1230 z0.7 itm1 sl35"))
    sxs = {k: L.brief(oos(v, lim)) for k, v in s.items() if k.startswith("R3B")}
    two = {}
    for x in ("xsettle", "x1515"):
        a, b = n[f"JN put w100 lsl30 sl1500 {x} @nifty"], s[f"JN put w100 lsl30 sl1500 {x} @sensex"]
        f = lambda r: [e for e in r if 20250901 <= e[0] <= lim]
        two[x] = {"nifty": L.brief(score(f(a), 100000)), "sensex": L.brief(score(f(b), 100000)), "joined": L.brief(score(f(join(a, b)), 100000))}
    ok = bool(pk["settle"]["per_month_pct"] >= 1.5 and pk["settle"]["trades"] >= 35 and pk["settle_tstat"] >= 2 and pk["settle"]["worst_day_pct"] >= -3 and pk["settle"]["worst_week_pct"] >= -5
              and pk["settle"]["per_month_pct"] > pk["x1515"]["per_month_pct"] and wins >= 4)
    return {"proxy_gate": "NOT RUN: no UPSTOX_ACCESS_TOKEN in this environment (official closes unavailable), so every settle-hold number is unverified", "trend_buy": rows,
            "settle_beats_1515_configs": f"{wins}/{len(rows)}", "pick_pass": ok, "sensex_pick": sxs, "put_spread_two_expiry_2025-09_to_2026-07": two,
            "gross_vs_net": "not available from the engine daily series"}


def capped():
    j = J("round3_risk_capped.json"); wf = J("round3_risk_capped_wf_check.json")
    n = load(os.path.join(RAW, "round3_risk_capped_nifty.json"))
    ratios = []
    for k, v in n.items():
        sl = float(k.split("|sl=")[1].split("|")[0])
        ratios.append(-min(x[1] for x in v) / sl)
    ref = next((k for k in n if "|side=call|wing=k1|lsl=30|sl=1000|x=settle|e=0920|" in k), None)
    return {"walk_forward": j["nifty short=atm gate=none tgt=0 dte=0 slip=1"]["wf_all"], "sensex_twins": j["sensex_twins"] if "sensex_twins" in j else None,
            "t_stat_selector_check": {"score_from_2025": L.brief(wf["score_from_2025"]), "all": L.brief(wf["score"])},
            "worst_day_over_sl_median_max": [round(statistics.median(ratios), 2), round(max(ratios), 2)],
            "reference_cell_call_k1_lsl30_sl1000_settle": {"name": ref, "oos": L.brief(oos(n[ref])), "is": L.brief(score(split(n[ref])[0], 100000))} if ref else None}


def mbig():
    a = J("round3_mbig_index.json")
    s = load(os.path.join(RAW, "round3_mbig.json"))
    o = L.evaluate("round3_mbig_cells", s, "Strategy M signal on big-move days, overnight; Python simulator")
    os.remove(os.path.join(R, "round3_mbig_cells.json"))
    return {"part_A_index": a, "part_B": o}


ROUND3 = [
    ("round3_capped_spread", "FAIL", "Walk-forward (18m/3m, 184 trades, 2023-05..2026-11, call picked in every fold): +0.55 %/mo, worst day -2.51 %, week -3.42 %, margin Rs 76k (limits finally hold), but bootstrap P(mean<=0) 0.296, 2026 -3.16 %/mo, neighbour share 0.94, Sensex twins 0/9 positive (mean -1.55 %/mo). Worst day was 1.9x the stop on median, 5.5x at the worst cell. Quant's t-stat selector on the same grid +1.12 %/mo OOS (fits). Frozen reference cell call k1 lsl30 sl1000 settle: IS +0.98, OOS -0.42 %/mo with a -3.24 % day.",
     "Needs >= +1.0 %/mo, P <= 0.10 and Sensex twins > 0: fails all three. Capping the loss fixed the limit breaches, not the edge."),
    ("round3_hedged_book", "FAIL", "Pre-declared Nifty call books (spread + trend buy, no cross-part guard simulated): OOS +1.5 to +4.05 %/mo, but worst day -4.9 to -5.0 % (limit broken), parts correlation +0.15 to +0.35 on days both trade (bar <= 0), OOS t 0.95-1.59 (bar 2), Sensex call books -2.2 to -3.9 %/mo (negative). Put books +2.4 to +2.9 %/mo with correlation 0.55-0.68 and days -3.5 to -4.2 %.",
     "The buy does not hedge the call spread; the book is the spread's tail plus the buy's lumpiness. Fails 4 of 6 bars."),
    ("round3_trend_delta", "FAIL", "IS pick (best t-stat, 99 IS trades): NIFTY z0.5 ITM2 stop 40 pts exit 15:25: IS +1.39, OOS +2.63 %/mo on 49 trades, worst day -2.93 %, week -2.93 %, OOS t 1.71 (bar 2), SPA p 0.187 (bar 0.10). Same params on SENSEX -0.61 %/mo (34 trades; reported, not a veto above -1.5). 52 of 64 NIFTY cells fit and are profitable OOS. Depth prediction (z0.7, 30 pts, 15:25; OOS mean per trade / Rs stop): ATM 0.44, ITM1 0.39, ITM2 0.47, ITM4 0.54.",
     "Positive and broad on NIFTY, but not distinguishable from the best of many cells (t < 2, SPA p 0.19). Mild support for the drift idea (deeper ITM does a little better except ITM1), on 42 trades."),
    ("round3_snooping_test", "FAIL (no evidence beyond selection luck)", "Reality check / SPA_c p-values over the whole sample: A (NIFTY dte0 trend buys, 100 cells) best R3D z0.5 ITM2 slpts40 x1525, t 2.04, RC 0.102, SPA 0.187; B control (dte1, 36 cells) RC 0.39, SPA 0.29 (not rejected, as it should); C control (round-1 half-fly, 96 cells) RC 0.15, SPA 0.062 (rejected at 10 %, which the spec says means the test is loose). Power: best cell needs about 139 trades for t = 2 (it has 148 over the sample).",
     "A fails the decision rule (SPA > 0.10): stop this family as a proven edge. C rejecting at 6 % also means a pass here would not have been trusted."),
    ("round3_settle_nearmiss", "FAIL (proxy unverified)", "Proxy check NOT run: no UPSTOX_ACCESS_TOKEN in this environment, so the official daily closes could not be fetched and every hold-to-settlement number is unverified. Trend buy pick with settlement exit (OOS 2025-01..2026-07): +1.42 %/mo vs +1.39 at 15:15, 34 trades, t 1.05, worst day -2.41 %; settle beats 15:15 in 4/6 configs but by only 0.0-0.1 %/mo (it saves almost nothing on a long option). SENSEX pick -1.05 %/mo (19 trades). Two-expiry put spread 2025-09..2026-07: NIFTY -0.63, SENSEX +1.13, joined +0.45 %/mo (settle) vs +0.19 (15:15); no pass bar.",
     "Pick misses +1.5 %/mo, 35 trades and t >= 2. The round-2 joined put result (+2.35 %/mo, 15 months) shrinks to +0.45 %/mo when the window ends 2026-07 and exits at settlement."),
    ("round3_mbig", "FAIL", "Part A (index, no costs): mean overnight points by |r| bucket 0.3-0.6 +10, 0.6-0.8 +29, 0.8-1.0 +66, 1.0-1.5 -4, 1.5+ +19 (5-day filter: +15/+42/+69/-26/+20): rises to 1.0 % then breaks, and the 0.3-0.6 bucket is +22 in 2021-23 but +1 in 2024-26 (bar: monotone and >= 8 points in both halves). Part B (17 configs): IS pick t1.2 w50 -0.24 %/mo OOS on 21 trades; 1 of 17 cells fits and is profitable OOS; the 3 % wing at thr 0.6 earns +3.0 %/mo OOS but with a -9.2 % night and Rs 1.17L margin.",
     "Stop. As the spec predicts: the overnight edge only clears friction in structures whose worst night is beyond -3 % (or beyond Rs 1 lakh margin)."),
    ("round3_forward_test", "PROTOCOL (no backtest)", "Candidate selection by its own rules: hedged book fails -> the NIFTY expiry-day trend buy alone (R2B nifty d0 t1230 z0.7 itm1 sl35: OOS +2.08 %/mo, 42 trades, t 1.67); capped spread fails -> the frozen reference call k1 lsl30 sl1000 settle, which is -0.42 %/mo OOS with a -3.24 % worst day, i.e. it would breach the protocol's own -3 % stop rule in backtest.",
     "Nothing to score. The honest paper-test candidate is the trend buy only; the spread reference should not be forward-tested as specified."),
]


def round3_section():
    md = ["", "# Round 3 (run 2026-12-13; same data, 2025-01-01 split, specs' own pre-declared bars)", "",
          "**Nothing passes. No spec has an out-of-sample edge that survives its own significance bar. Closest: round3_trend_delta (NIFTY expiry-day deep-ITM trend buy, +2.6 %/mo OOS on 49 trades, t 1.71, SPA p 0.19).**",
          "Across the three rounds the near-misses cluster on one idea (buy the option in the direction of the 12:30 expiry-day move) and none clears t = 2 once the number of cells tried is counted.", "",
          "| Spec | Result | What the numbers say | Verdict |", "|---|---|---|---|"]
    for spec, res, nums, v in ROUND3:
        md.append(f"| {spec} | {res} | {nums} | {v} |")
    md += ["", "Round-3 caveats:",
           "- Official-close proxy check (settle_nearmiss step 1) could not run: it needs UPSTOX_ACCESS_TOKEN, which is not set in this environment. All hold-to-settlement results stay unverified.",
           "- The hedged-book account guard (skip the buy if the spread is down Rs 1,500 by 12:30) is not in the backtest, per the spec, which is the harsher case for the day limit.",
           "- SENSEX cache starts 2025-09, so every SENSEX check has 19-59 trades.",
           "- Raw round-3 series are in results/hunt/raw (git-ignored). Reproduce: round3_grid.py, round3_risk_grid.py, round3_mbig.py, the batch-sweeps in the specs, round2_risk_robust.py, round2_wf.py, risk_overlay.py (book), round3_snoop.py (A, B, C), then `python3 research/hunt/round3_score.py`."]
    return "\n".join(md) + "\n"


def write_leaderboard():
    p = os.path.join(R, "LEADERBOARD.md")
    head = open(p).read().split("\n# Round 3")[0].rstrip("\n") + "\n"
    open(p, "w").write(head + round3_section())


if __name__ == "__main__":
    for name, f in (("trend_delta", trend_delta), ("settle_nearmiss", nearmiss), ("capped_spread", capped), ("mbig", mbig)):
        OUT[name] = f()
        json.dump(OUT[name], open(os.path.join(R, f"round3_{name}.json"), "w"), indent=1)
        print(name, json.dumps(OUT[name])[:1800]); print()
    write_leaderboard()
