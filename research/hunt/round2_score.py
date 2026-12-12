#!/usr/bin/env python3
"""Round-2 scoring (all specs in research/hunt/specs/round2_*.md except the risk robustness test, which has its own script).
Writes results/hunt/round2_<spec>.json for: trend_buy_norm, priced_vs_realised, walk_forward, 1dte_fly, settle_hold, two_expiry,
sar_spread, monthly_strangle. Fit 2021-11..2024-12, test 2025-01 onward (settle_hold: to 2026-07-31). Needs the raw sweeps in results/hunt/raw.
Usage: python3 research/hunt/round2_score.py
"""
import collections, json, math, os, re, statistics, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "r15"))
import leaderboard as L
from score import load, score
R, RAW = L.R, L.RAW
SPLIT = L.SPLIT


def tstat(rows):
    p = [r[1] for r in rows if r[1] != 0]
    if len(p) < 2:
        return -99
    sd = statistics.pstdev(p)
    return statistics.mean(p) / sd * math.sqrt(len(p)) if sd else -99


def put(spec, d):
    json.dump(d, open(os.path.join(R, f"round2_{spec}.json"), "w"), indent=1)
    return d


def split(rows):
    return [x for x in rows if x[0] < SPLIT], [x for x in rows if x[0] >= SPLIT]


def join(*rs):
    acc = {}
    for rows in rs:
        for d, p, m in rows:
            a = acc.setdefault(d, [d, 0.0, 0]); a[1] += p; a[2] = max(a[2], m)
    return sorted(acc.values())


def trend_buy():
    n, s = load(os.path.join(RAW, "round2_trend_buy_nifty.json")), load(os.path.join(RAW, "round2_trend_buy_sensex.json"))
    out = {}
    for fam, pre in (("dte0", " d0 "), ("dte1", " d1 "), ("joined_by_t", None)):
        if pre is None:
            continue
        pool = {k: v for k, v in n.items() if pre in k}
        elig = {k: v for k, v in pool.items() if (lambda i: sum(x[1] != 0 for x in i) >= 40 and min(x[1] for x in i) >= -3000)(split(v)[0])}
        if not elig:
            out[fam] = {"pick": None}
            continue
        pick = max(elig, key=lambda k: tstat(split(elig[k])[0]))
        i, o = split(pool[pick])
        sx = s.get(pick.replace("nifty", "sensex"))
        # plateau: neighbours differing in one parameter by one step
        m = re.match(r"R2B nifty (d\d) t(\d+) z([\d.]+) (\w+) sl(\d+)", pick)
        ts, zs = ["1130", "1230", "1330"], ["0.3", "0.5", "0.7"]
        nb = []
        d_, t_, z_, k_, sl_ = m.groups()
        for dt_ in (-1, 1):
            j = ts.index(t_) + dt_
            if 0 <= j < 3: nb.append(f"R2B nifty {d_} t{ts[j]} z{z_} {k_} sl{sl_}")
            j = zs.index(z_) + dt_
            if 0 <= j < 3: nb.append(f"R2B nifty {d_} t{t_} z{zs[j]} {k_} sl{sl_}")
        nb.append(f"R2B nifty {d_} t{t_} z{z_} {'itm1' if k_ == 'atm' else 'atm'} sl{sl_}")
        nb.append(f"R2B nifty {d_} t{t_} z{z_} {k_} sl{'35' if sl_ == '60' else '60'}")
        nbo = {k: score(split(pool[k])[1], 100000).get("per_month_pct") for k in nb if k in pool}
        so, sc = score(o, 100000), score(i, 100000)
        out[fam] = {"pick": pick, "is": L.brief(sc), "oos": L.brief(so), "oos_tstat": round(tstat(o), 2), "neighbours_oos_pct_per_month": nbo,
                    "neighbours_positive": f"{sum(v > 0 for v in nbo.values())}/{len(nbo)}",
                    "sensex_same_params": L.brief(score(sx, 100000)) if sx else None,
                    "pass": bool(so and so["per_month_pct"] >= 1.5 and so["trades"] >= 40 and tstat(o) > 2 and so["worst_day_pct"] >= -3 and so["worst_week_pct"] >= -5)}
    # joined d0 + d1 picks
    if out.get("dte0", {}).get("pick") and out.get("dte1", {}).get("pick"):
        jr = join(n[out["dte0"]["pick"]], n[out["dte1"]["pick"]])
        out["joined"] = {"oos": L.brief(score(split(jr)[1], 100000)), "oos_tstat": round(tstat(split(jr)[1]), 2)}
    allc = L.evaluate("round2_trend_buy_norm_cells", {**n, **{k: v for k, v in s.items()}}, "all cells, round-1 style IS pick by %/mo (NIFTY+SENSEX; SENSEX is OOS only)")
    os.remove(os.path.join(R, "round2_trend_buy_norm_cells.json"))
    out["cells_fitting_and_profitable_oos"] = allc["configs_fitting_and_profitable_oos"]
    out["cells_total"] = allc["configs"]
    return put("trend_buy_norm", out)


def regime():
    g = load(os.path.join(RAW, "round2_regime.json"))
    pair = lambda a, b: join(g[a], g[b])
    cells = {}
    for n in (4, 8, 13):
        for thr in ("0.9", "1.0", "1.1"):
            cells[f"gate n{n} thr{thr}"] = pair(f"RG sell rich n{n} thr{thr}", f"RG buy cheap n{n} thr{thr}")
            cells[f"swapped n{n} thr{thr}"] = pair(f"RG sell cheap n{n} thr{thr}", f"RG buy rich n{n} thr{thr}")
    cells["sell all"], cells["buy all"] = g["RG sell all"], g["RG buy all"]
    res = {k: {"is": L.brief(score(split(v)[0], 100000)), "oos": L.brief(score(split(v)[1], 100000)), "oos_tstat": round(tstat(split(v)[1]), 2)} for k, v in cells.items()}
    dec = res["gate n8 thr1.0"]
    ok = bool(dec["oos"] and dec["oos"]["per_month_pct"] >= 1.5 and dec["oos_tstat"] > 2 and dec["oos"]["worst_day_pct"] >= -3 and dec["oos"]["worst_week_pct"] >= -5)
    days = json.load(open(os.path.join(R, "round2_regime_days.json")))
    return put("priced_vs_realised", {"declared_cell": "gate n8 thr1.0", "declared": dec, "beats_sell_all": dec["oos"]["per_month_pct"] > res["sell all"]["oos"]["per_month_pct"],
                                    "beats_buy_all": dec["oos"]["per_month_pct"] > res["buy all"]["oos"]["per_month_pct"],
                                    "swapped_gate_n8_thr1.0": res["swapped n8 thr1.0"], "sell_all": res["sell all"], "buy_all": res["buy all"], "pass": ok,
                                    "all_cells": res})


def wf():
    out = {}
    for tag, f in (("W18", "round2_wf_w18.json"), ("W24", "round2_wf_w24.json"), ("round1_pool_only_W18", "round2_wf_round1only.json")):
        j = json.load(open(os.path.join(R, f)))
        picks = collections.defaultdict(list)
        for m, slot, name, *_ in j["picks"]:
            picks[slot].append(name)
        changes = {s: sum(a != b for a, b in zip(v, v[1:])) for s, v in picks.items()}
        s = j["score_from_2025"]
        out[tag] = {"oos_from_2025": L.brief(s), "pick_changes_per_slot": changes, "months_per_slot": {k: len(v) for k, v in picks.items()},
                    "pass": bool(s["per_month_pct"] >= 1.5 and s["trades"] >= 70 and s["worst_day_pct"] >= -3 and s["worst_week_pct"] >= -5)}
    out["pass"] = out["W18"]["pass"] and out["W24"]["pass"]
    return put("walk_forward", out)


def one_dte():
    s = load(os.path.join(RAW, "round2_1dte_fly.json"))
    o = L.evaluate("round2_1dte_fly", s, "NIFTY day before expiry; gross-before-cost not available from the engine daily series")
    pos = sum(1 for v in s.values() if score(split(v)[1], 100000).get("per_month_pct", 0) > 0)
    o["cells_profitable_oos"] = f"{pos}/{len(s)}"; o["killed_by_spec_rule"] = pos < 6
    json.dump(o, open(os.path.join(R, "round2_1dte_fly.json"), "w"), indent=1)
    return o


def settle_hold():
    s = load(os.path.join(RAW, "round2_settle_hold.json"))
    o = L.evaluate("round2_settle_hold", s, "NIFTY expiry day to 2026-07-31; settlement proxy = spot-bar average, official-close check not possible here")
    wins = {"is": 0, "oos": 0}; rows = []
    for k, v in s.items():
        if not k.endswith("xsettle"):
            continue
        c = s[k[:-6] + "1515"]
        r = {}
        for tag, idx in (("is", 0), ("oos", 1)):
            a, b = score(split(v)[idx], 100000), score(split(c)[idx], 100000)
            r[tag] = round(a.get("per_month_pct", 0) - b.get("per_month_pct", 0), 2)
            wins[tag] += r[tag] > 0
        r["name"] = k[:-7]; r["worst_day_settle"] = score(split(v)[1], 100000).get("worst_day_pct"); r["worst_day_1515"] = score(split(c)[1], 100000).get("worst_day_pct")
        rows.append(r)
    o["settle_beats_1515_pairs"] = wins; o["pairs"] = rows; o["pass_rule_16_of_24_both_halves"] = bool(wins["is"] >= 16 and wins["oos"] >= 16)
    json.dump(o, open(os.path.join(R, "round2_settle_hold.json"), "w"), indent=1)
    return o


def sim_specs():
    s = load(os.path.join(RAW, "round2_sim.json"))
    for spec, pre in (("sar_spread", "SAR"), ("monthly_strangle", "MSTR")):
        o = L.evaluate("round2_" + spec, {k: v for k, v in s.items() if k.startswith(pre + " ")}, "Python simulator, proxy contracts (store holds only the nearest two weekly expiries); approximate SPAN")
        json.dump(o, open(os.path.join(R, f"round2_{spec}.json"), "w"), indent=1)




ROUND2 = [
    ("round2_halffly_robust", "FAIL", "Walk-forward (18m train / 3m test, stitched 2023-05..2026-11, 184 trades): +1.08 %/mo but worst day -3.49 % (5 days below -3 %), margin Rs 1.04L, P(mean<=0) 0.146, neighbour share 0.96, Sensex twins mean -0.80 %/mo (2/13 positive); reference cell with 2x slippage +0.56 %/mo all-period but +0.03 % OOS. Quant's t-stat selector on the same grid: +1.24 %/mo (+1.40 OOS) but day -3.3 %, margin Rs 1.04L.",
     "Fails 3 of 6 pass bars (day/margin limits, bootstrap, Sensex twins; the bar needs all). Round-1 cells were mostly selection luck; per the spec, stop lifting this family."),
    ("round2_side_rule", "FAIL", "Cells positive in both halves: switch6 472/1440 (33 %, median OOS -0.17 %/mo), switch12 855/1440 (59 %, median OOS +0.70 %), drift 0/1440 (median OOS -1.57 %). Sensex: 0 cells.",
     "switch12 clears the 50 % share bar but its median OOS (+0.70) only equals the fixed call side's (+0.70; put side -0.77), so it does not beat it; drift and switch6 fail. Use no side switch; the call-vs-put choice remains a hindsight choice (and the put config is what works in 2025-09+)."),
    ("round2_halffly_lift", "FAIL", "16 lift groups (later entries, OTM1, width by straddle, gates flat/down, 60 % target): best stitched walk-forward +0.78 %/mo (flat gate), none beats the plain spread (+1.08) by 0.3; non-expiry call spread -0.5 to -1.3 %/mo. Two-sleeve book not built because the Sensex twins lose.",
     "No lift is kept."),
    ("round2_two_expiry", "FAIL (spec rule)", "2025-09..2026-11 (15 months, 59 Sensex trades): only 1 of 4 fixed configs is profitable on SENSEX alone (put w100 lsl30 sl1500 x15:15: +1.3 %/mo). That put config joined (NIFTY+SENSEX, 122 trades) gives +2.35 %/mo, worst day -2.51 %, worst week -3.84 %, margin Rs 73k, 8/15 profitable months. The three call configs lose -1.6 to -3.1 %/mo (one breaks the weekly cap at -7.3 %).",
     "Spec needs >= 2 of 4 Sensex-profitable: fails. The single put config fits every limit and is the best number of round two, but it is one of four fixed configs in a 15-month, mostly-one-side-lucky sample; call-side now loses. Paper-trade evidence only."),
    ("round2_settle_hold", "PARTIAL: rule passes, pick fails", "Holding to the 15:00-15:30 settlement proxy beats the 15:15 exit in 24/24 pairs both halves (spec bar 16/24), but the IS-picked cell (call w150 lsl50 sl1500) is -0.57 %/mo OOS (83 trades, to 2026-07-31); 6 cells are fitting and profitable OOS, 2 pass all criteria; best hindsight cell +2.0 %/mo needs Rs 1.38L margin.",
     "Saves exit costs, but it is a cost saving on a thin edge, not an edge. Proxy not checked against official closes (no file here), and the Rs-1L fit only holds for narrow wings."),
    ("round2_trend_buy_norm", "FAIL", "IS pick by t-stat: NIFTY dte0 t12:30 z0.7 ITM1 sl35: +2.08 %/mo OOS on 42 trades, worst day -2.41 %, 5/5 neighbours positive OOS, but OOS t-stat 1.67 (< 2) and the same params on SENSEX -0.82 %/mo (23 trades). dte1 pick -0.20 %/mo (2/5 neighbours). Joined d0+d1 +1.88 %/mo, worst week -4.79 %, t 1.42. 49/144 cells (NIFTY+SENSEX) fit and are profitable OOS.",
     "Near miss: positive and plateau-stable on NIFTY expiry day, but misses the t > 2 bar and SENSEX does not confirm. Premium-only margin (no SPAN), so capital is not the issue."),
    ("round2_priced_vs_realised", "FAIL", "Declared cell (N=8, thr 1.0): IS -0.22 %/mo, OOS +0.80 %/mo, t 1.0, worst day -3.21 %. It beats 'sell all' (+0.44) but not 'buy all' (+1.38); the swapped gate is +0.38 OOS and +1.37 IS, so the gate does not separate regimes.",
     "Gate adds no reliable value; OOS below 1.5 %/mo and t < 2."),
    ("round2_walk_forward", "FAIL", "Monthly t-stat selector over the declared pool, 2025-01 on: W18 -0.65 %/mo (98 trades, day -3.04 %, week -4.10 %, 9/23 months); W24 -0.66 %/mo; round-1-only pool -1.44 %/mo. Pick changes: nifty_d0 17 times in 43 months (W18).",
     "No stable edge in the pool: picks flip every 2-3 months and the honest track record is negative."),
    ("round2_1dte_fly", "FAIL (killed)", "0 of 24 cells profitable OOS (spec kills below 6). IS pick fly300 t10:30 lsl50 sl1500: -2.12 %/mo OOS, day -3.58 %; margin Rs 86k so it does fit capital.",
     "Fits Rs 1 lakh the day before expiry but costs eat it; kill. Gross-before-cost not available from the engine series."),
    ("round2_sar_spread", "FAIL", "Signal itself (1 lot spot points, no costs, 3-min HA Supertrend): PF 1.20 (buffer 0.1 %) / 1.36 (0.2 %), 1,316-1,966 flips. Options version (17 proxy configs, IS 2021-24): best hindsight +5.5 %/mo OOS but worst day -12.3 %, worst week -22.4 %; none is IS-eligible.",
     "Signal has some edge (PF 1.36 passes 1.3 at buffer 0.2 only), but a stop-and-reverse spread held through gaps breaks the -3 % day / -5 % week limits by 4x. Does not fit Rs 1 lakh."),
    ("round2_monthly_strangle", "FAIL", "16 proxy configs (weekly proxy of the 15-delta strangle with wings): margin up to Rs 2.5L, worst day -12 % to -27 %, IS -2 %/mo for the best OOS cell (+3.8 %/mo OOS, day -12.4 %, week -11.4 %).",
     "Margin and tail risk do not fit Rs 1 lakh."),
    ("round2_why_failed (diagnostic)", "info", "Gap-and-Go: the repo's audit is matched on 155 of its 182 trades (same side, strike, exit), gross on matched trades +Rs 78.9k vs audit net +Rs 77.8k; its +Rs 87.9k needs 0.1 %/side slippage, while the engine's 0.5 % costs about Rs 21k more, and one lot still breaks the day and week limits (worst trade -Rs 6.7k, week -Rs 9.6k). Trailing straddle: with no costs and exact stops it is +Rs 101k (2021-23) and +Rs 155k (2024-26) naked; engine costs and 1 % stop slip turn the all-days wing version to -Rs 136k / -Rs 182k.",
     "The sources' profits come from cost and fill assumptions, not from the signals; neither is fixable inside Rs 1 lakh."),
]


def round2_section():
    md = ["", "# Round 2 (run 2026-12-12 on the same data; 2025-01-01 split)", "",
          "Pass rules are each spec's own pre-declared bar (round2_halffly_robust: walk-forward >= +1.0 %/mo, fits all limits, bootstrap P <= 0.10, neighbour share >= 0.60, Sensex twins > 0, reference cell > 0 at 2x slippage).",
          "**Nothing passes. Closest: round2_two_expiry (one put config +2.35 %/mo joined, fits all limits, but fails its own Sensex rule and is a 15-month sample) and round2_trend_buy_norm (NIFTY expiry-day option buy +2.1 %/mo OOS, t 1.67, SENSEX negative).**", "",
          "| Spec | Result | What the numbers say | Verdict |", "|---|---|---|---|"]
    for spec, res, nums, v in ROUND2:
        md.append(f"| {spec} | {res} | {nums} | {v} |")
    md += ["", "Round-2 caveats:",
           "- SENSEX cache starts 2025-09, so Sensex is out of sample only and has ~59 expiry trades; BANKNIFTY not run (no data).",
           "- insta_time_dilation spec was not part of this request and was not run.",
           "- settle_hold and the rules_* settlement proxy are unverified against official closes; hold-to-settlement uses the spot-bar average, not constituents' VWAP.",
           "- Lift configs were run although the robust test failed, only to document that none helps; per the spec nothing should be lifted.",
           "- SAR/MSTR run on weekly proxy contracts (store holds the nearest two weeklies), so they are not the sources' monthly trades.",
           "- Raw round-2 series are in results/hunt/raw (git-ignored). Reproduce: round2_grid.py, round2_risk_grid.py, round2_regime.py, the batch-sweeps listed in the specs, round2_sim.py, round2_why.py, round2_risk_robust.py, round2_wf.py, risk_overlay.py (two-expiry), then `python3 research/hunt/round2_score.py`."]
    return "\n".join(md) + "\n"


def write_leaderboard():
    L.leaderboard()
    p = os.path.join(R, "LEADERBOARD.md")
    open(p, "a").write(round2_section())


if __name__ == "__main__":
    for f in (trend_buy, regime, wf, one_dte, settle_hold, sim_specs, write_leaderboard):
        f()
