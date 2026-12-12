#!/usr/bin/env python3
"""Scores every spec in research/hunt/specs against a Rs 1 lakh account and writes results/hunt/<spec>.json and LEADERBOARD.md.

Walk-forward: configs are chosen on in-sample days (< 2025-01-01) only: best IS %/month among configs with peak margin <= capital,
IS worst day >= -3 %, IS worst week >= -5 % and >= MIN_TRADES IS trades. The pick is then reported out of sample (>= 2025-01-01).
Pass = peak margin <= capital, no day < -3 %, no week < -5 % (whole period and OOS), OOS %/month > 0. Target = OOS 3-5 %/month.
Usage: python3 research/hunt/leaderboard.py   (after the engine sweeps and the sim runs listed in the specs)
"""
import json, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r15"))
sys.path.insert(0, HERE)
from score import load, score  # noqa: E402
from risk_overlay import kill_switch, pairs  # noqa: E402

ROOT = os.path.join(HERE, "..", "..")
R = os.path.join(ROOT, "results/hunt")
RAW = os.path.join(R, "raw")
CAP, SPLIT, MIN_TRADES = 100_000, 20250101, 30


def blocks(rows):
    return {"all": score(rows, CAP), "is": score([x for x in rows if x[0] < SPLIT], CAP), "oos": score([x for x in rows if x[0] >= SPLIT], CAP)}


def ok_is(b):
    s = b["is"]
    return bool(s) and s["peak_margin"] <= CAP and s["worst_day_pct"] >= -3 and s["worst_week_pct"] >= -5 and s["trades"] >= MIN_TRADES


def passes(s):
    return bool(s) and s["peak_margin"] <= CAP and s["days_below_day_stop"] == 0 and s["weeks_below_week_stop"] == 0


def brief(s):
    return {k: s.get(k) for k in ("trades", "per_month_pct", "worst_day_pct", "worst_week_pct", "max_dd_pct", "profitable_months", "peak_margin")} if s else {}


def evaluate(spec, series, note="", extra=None):
    res = {n: blocks(r) for n, r in series.items() if r}
    elig = {n: b for n, b in res.items() if ok_is(b)}
    pick = max(elig, key=lambda n: elig[n]["is"]["per_month_pct"]) if elig else None
    full_pass = [n for n, b in res.items() if passes(b["all"]) and b["oos"] and passes(b["oos"]) and b["oos"]["per_month_pct"] > 0 and b["is"].get("per_month_pct", 0) > 0]
    oos_pos_fit = [n for n, b in res.items() if b["oos"] and passes(b["oos"]) and b["oos"]["per_month_pct"] > 0]
    best_oos = max(res, key=lambda n: res[n]["oos"].get("per_month_pct", -99) if res[n]["oos"] else -99) if res else None
    out = {"spec": spec, "configs": len(res), "note": note, "split": SPLIT, "capital": CAP,
           "is_eligible_configs": len(elig), "configs_passing_all_criteria_both_halves": full_pass,
           "configs_fitting_and_profitable_oos": len(oos_pos_fit),
           "pick": None if not pick else {"name": pick, "all": brief(res[pick]["all"]), "is": brief(res[pick]["is"]), "oos": brief(res[pick]["oos"])},
           "best_oos_hindsight": None if not best_oos else {"name": best_oos, "is": brief(res[best_oos]["is"]), "oos": brief(res[best_oos]["oos"]), "all": brief(res[best_oos]["all"])},
           "top5_by_is": [{"name": n, "is": brief(elig[n]["is"]), "oos": brief(elig[n]["oos"])} for n in sorted(elig, key=lambda n: -elig[n]["is"]["per_month_pct"])[:5]]}
    if extra:
        out.update(extra)
    json.dump(out, open(os.path.join(R, spec + ".json"), "w"), indent=1)
    return out


def engine(*files, prefix=None, keep=None):
    s = {}
    for f in files:
        s.update(load(os.path.join(RAW, f)))
    return {k: v for k, v in s.items() if (prefix is None or k.startswith(prefix)) and (keep is None or keep(k))}


def main():
    out = []
    ts, qt = engine("quant_trend_spread_nifty.json", "quant_trend_spread_sensex.json"), None
    out.append(evaluate("quant_expiry_trend_spread", ts, "NIFTY 2021-11..2026-11; SENSEX cache only 2025-09..2026-11 (no SENSEX in-sample)"))
    out.append(evaluate("quant_expiry_trend_spread_nifty_only", {k: v for k, v in ts.items() if " nifty " in k}, "NIFTY only (full 5 years)"))
    ps = engine("quant_put_skew_nifty.json", "quant_put_skew_sensex.json")
    o = evaluate("quant_expiry_put_skew", ps, "NIFTY 5y; SENSEX only 2025-09..")
    n = {k: v for k, v in ps.items() if " nifty " in k}
    pe_c = {k: v for k, v in n.items() if " PE " in k}
    twin = 0; cmp_ = []
    for k, v in pe_c.items():
        c = n[k.replace(" PE ", " CE ")]
        a, b = (blocks(v), blocks(c))
        cmp_.append((a["oos"]["per_month_pct"], b["oos"]["per_month_pct"], a["is"]["per_month_pct"], b["is"]["per_month_pct"]))
    o["pe_beats_ce_twin_oos_share"] = round(sum(x > y for x, y, _, _ in cmp_) / len(cmp_), 2)
    o["pe_beats_ce_twin_is_share"] = round(sum(x > y for _, _, x, y in cmp_) / len(cmp_), 2)
    json.dump(o, open(os.path.join(R, "quant_expiry_put_skew.json"), "w"), indent=1)
    out.append(o)
    out.append(evaluate("quant_nontrading_fly", load(os.path.join(RAW, "quant_night_fly.json")), "Python overnight simulator (engine is intraday only); sim margin is approximate SPAN"))
    # r15 S3 reference from the other branch
    try:
        g = json.loads(subprocess.check_output(["git", "show", "claude/narrow-spreads-1lakh:results/r15/grid.json"], cwd=ROOT))
        s3 = {str(r["id"]): [[d[0], d[1], d[5]] for d in r["daily"]] for r in g["results"] if r.get("status") == "SUCCESS" and str(r["id"]).startswith("S3")}
        out.append(evaluate("risk_fly_capital", s3, "reference: r15 S3 expiry-day iron flies (needs ~Rs 1.5-2.1L); IS pick not meaningful, see capital note"))
    except Exception as e:  # noqa
        print("r15 grid missing", e)
    hf = engine("risk_halffly.json")
    out.append(evaluate("risk_halffly", hf, "one-sided expiry-day credit spread, NIFTY"))
    pk = pairs({k: v for k, v in engine("risk_halffly_pick.json").items()})
    out.append(evaluate("risk_halffly_pick", pk, "side picked at 09:20; put/call halves joined"))
    # overlay: weekly kill switch on the half-fly pool
    pool = {**hf, **pk}
    for kill in (3000, 4000, 5000):
        pass
    base = {n: blocks(r) for n, r in pool.items()}
    elig = [n for n, b in base.items() if ok_is(b)]
    best = max(elig, key=lambda n: base[n]["is"]["per_month_pct"]) if elig else None
    ov = {}
    if best:
        for kill in (3000, 4000, 5000):
            ov[f"kill{kill}"] = blocks(kill_switch(pool[best], kill))
    out.append(evaluate("risk_overlay", {f"{best} kill{k}": kill_switch(pool[best], k) for k in (3000, 4000, 5000)} if best else {}, f"weekly kill switch on the IS-best half-fly ({best}); no-kill baseline in `baseline`",
                        {"baseline": {"name": best, **({k: brief(v) for k, v in base[best].items()} if best else {})}}))
    rs = engine("rules_settle.json")
    for spec, pre in (("rules_avg_credit", "avg"), ("rules_lag_credit", "lag"), ("rules_mom_credit", "mom"), ("rules_pin_credit", "pin")):
        out.append(evaluate(spec, {k: v for k, v in rs.items() if k.startswith(pre + " ")}, "settlement-window spreads held to the 15:00-15:30 average proxy; data to 2026-07-31"))
    ts_ = load(os.path.join(RAW, "trader_sim.json"))
    for spec, pre in (("trader_gng", "GNG"), ("trader_hedged_condor", "HC"), ("trader_trail_straddle", "TS"), ("trader_ufly", "UFLY"), ("trader_zero_hero", "ZH")):
        out.append(evaluate(spec, {k: v for k, v in ts_.items() if k.startswith(pre + " ")}, "Python simulator on synthetic-free real 1-min NIFTY chain; sim margin is approximate SPAN"))
    return out


VERDICT = {
    "risk_halffly": "Closest to usable: IS-picked config collapses OOS (+0.05 %/mo, day -3.86 %), but 3 of 96 cells (call spread, w150, leg SL 30, overall SL 1500) fit and earn +1.6-1.8 %/mo OOS with IS +1.2-1.5 % - a hindsight cell, not a pre-declared pick; call side only, 98 OOS trades.",
    "quant_expiry_trend_spread": "Small positive edge on NIFTY (best fitting cell cs2 11:30 r0.2: +1.0 %/mo OOS, 57 trades, 13/23 months); the `long` ATM buy shows +1.7 %/mo OOS but on 17 trades and is not robust (worst day -3.9 % in the best-OOS cell). SENSEX has no in-sample data (cache from 2025-09), so the second-instrument check is not possible. Below the 1.5 %/mo bar of its own spec.",
    "quant_expiry_put_skew": "Reject the skew story: PE beats its CE twin in only 12 % of cells in both halves; the only configs that pass are the CE control (+0.1 to +0.5 %/mo), so the edge is not skew.",
    "rules_avg_credit": "Safe but worthless: 21 cells pass every limit with margin ~Rs 69k, but OOS P&L is +0.0-0.1 %/mo on 13-15 trades; the settle study shows no seller edge above the 1.5-point bar.",
    "rules_lag_credit": "Passes the limits (4 cells) but only 11 OOS trades and +0.06 %/mo; fewer than 25 IS trades, so not evidence.",
    "risk_overlay": "Weekly kill switch (3000/4000/5000) does not rescue the IS-best half-fly: the day -3.9 % breach is intra-week and the week is already -4.0 %; the switch only acts after a loss is booked, so it cannot fix a bad single day.",
    "risk_halffly_pick": "No IS-eligible config; side selection from gap/previous-day return does not beat fixed-side halves (best OOS hindsight +1.1 %/mo with day -3.2 %).",
    "risk_fly_capital": "Reference only: the full fly needs Rs 1.4-2.1 lakh margin and breaches -3 % day at every width; it cannot run on Rs 1 lakh.",
    "quant_nontrading_fly": "No: weekend/holiday overnight fly loses OOS (IS-pick -1.0 %/mo); no config is positive OOS while trading; neither the nontrading effect nor the VRP filter helps.",
    "rules_mom_credit": "No: pre-check shows no continuation into the settlement window (corr 0.04 on expiry days, t 0.6); pick -0.1 %/mo OOS and day -3.0 %.",
    "rules_pin_credit": "No: max-OI strike pins the settlement no better than ATM (within 25 pts 34 % vs 45 %); picks lose OOS.",
    "rules_settle_study": "Edge below cost bar: seller edge is 0-2 points before costs with |t|<2 in most OTM buckets and unstable between IS and OOS; the official-close proxy check could not be run (no official closes in this environment). Do not trade the settlement window on this evidence.",
    "trader_gng": "Fails: no config meets the limits (week -11.8 %, day -3.8 %); best +0.4 %/mo OOS only with a trail, and the author's own rules lose after costs.",
    "trader_hedged_condor": "Fails: negative IS and OOS (-1.1 to -1.4 %/mo) at every setting; the Rs 250/300 bracket is eaten by costs.",
    "trader_zero_hero": "Tiny and unprofitable: IS-pick -0.1 %/mo OOS; margin is only premium (~Rs 4k) so it fits, but there is no edge.",
    "trader_trail_straddle": "Fails badly: -5 %/mo, the Quantsapp listing (+Rs 84k/yr) is not reproduced with realistic stop fills; week -6.8 % in the best cell.",
    "trader_ufly": "Fails badly: -6 to -7 %/mo, margin Rs 1.5 lakh at w200.",
}


def leaderboard():
    rows = []
    for f in sorted(os.listdir(R)):
        if not f.endswith(".json"):
            continue
        j = json.load(open(os.path.join(R, f)))
        if not isinstance(j, dict) or "spec" not in j or f.endswith("_nifty_only.json"):
            continue
        pk, bh = j.get("pick"), j.get("best_oos_hindsight")
        ok_pick = bool(pk) and passes(pk["all"] | {"days_below_day_stop": int(pk["all"]["worst_day_pct"] < -3), "weeks_below_week_stop": int(pk["all"]["worst_week_pct"] < -5)}) and pk["oos"]["per_month_pct"] > 0
        tier = 1 if ok_pick and pk["oos"]["per_month_pct"] >= 1.5 and pk["oos"]["trades"] >= 40 else 2 if j["configs_passing_all_criteria_both_halves"] else 3
        best = max(j["configs_passing_all_criteria_both_halves"], key=lambda n: 0, default=None)
        rows.append((tier, -(pk["oos"]["per_month_pct"] if pk else -99), j["spec"], j, pk, bh))
    rows.sort(key=lambda r: (r[0], r[1]))
    md = ["# Strategy hunt leaderboard (Rs 1,00,000 account)", "",
          "Engine: Rust opt_engine (real costs, slippage, SPAN + exposure + 2 % expiry ELM model) for the intraday specs; the Python simulator "
          "(approximate SPAN margin) for trader_* and quant_nontrading_fly. Walk-forward: config chosen on 2021-11..2024-12 only, reported on 2025-01..2026-11.",
          "Criteria: peak margin <= Rs 1 lakh, no day < -3 %, no week < -5 %, OOS profitable, target 3-5 %/month.",
          "Tier 1 = pre-declared IS pick passes everything and earns >= 1.5 %/mo OOS on >= 40 OOS trades; Tier 2 = some cells pass all criteria but the IS pick does not or the edge is small; Tier 3 = nothing passes.",
          "**No spec reached the 3-5 %/month target and none is Tier 1.**", "",
          "| # | Spec | Tier | IS-picked config | IS %/mo | OOS %/mo | OOS worst day | OOS worst wk | peak margin | cells passing all / total | Verdict |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, (tier, _, spec, j, pk, bh) in enumerate(rows, 1):
        c = f"{pk['name']}" if pk else "none eligible"
        md.append(f"| {i} | {spec} | {tier} | {c} | {pk['is']['per_month_pct'] if pk else '-'} | {pk['oos']['per_month_pct'] if pk else '-'} | "
                  f"{pk['oos']['worst_day_pct'] if pk else '-'} | {pk['oos']['worst_week_pct'] if pk else '-'} | {pk['all']['peak_margin'] if pk else '-'} | "
                  f"{len(j['configs_passing_all_criteria_both_halves'])}/{j['configs']} | {VERDICT.get(spec, '')} |")
    md += ["", "## Notes and caveats",
           "- Split is 2025-01-01 as requested; the specs' own protocols use 2024-07-01, so numbers differ slightly from what they predict.",
           "- IS pick = best IS %/month among cells with margin <= Rs 1 lakh, IS worst day >= -3 %, week >= -5 %, >= 30 IS trades. 'cells passing all' needs both IS and OOS positive and no limit breach over the whole period; picking among them afterwards is hindsight.",
           "- SENSEX engine cache only covers 2025-09..2026-11 (the Upstox lake has SENSEX options only from 2025-09), so SENSEX is out-of-sample only. No BANKNIFTY cache exists; BANKNIFTY configs were not run.",
           "- rules_* specs end 2026-07-31 (settlement-average method); proxy-vs-official-close check not done (no official closes file).",
           "- Peak margin is the engine/simulator model, not live Upstox margin. 'margin 0' for `long` rows means premium-only (no SPAN).",
           "- 2x slippage reruns required by trader_* specs were not done: no trader config survives even at 1x.",
           "- trader_sim.py TS crashed on a short leg without a recorded stop (KeyError); fixed with an `id(l) in self.sl0` guard, then all 33 TS configs ran.",
           "- Raw per-config daily series are in results/hunt/raw (git-ignored; regenerate with the commands in the specs); per-spec JSONs hold the pick, top 5 by IS, and the hindsight-best cell.",
           "- Regenerate: `python3 research/hunt/leaderboard.py`."]
    open(os.path.join(R, "LEADERBOARD.md"), "w").write("\n".join(md) + "\n")


if __name__ == "__main__":
    main()
    leaderboard()
