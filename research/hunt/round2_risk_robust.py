#!/usr/bin/env python3
"""Round 2 robustness test for the one-sided expiry-day credit spread (research/hunt/specs/round2_halffly_robust.md,
round2_side_rule.md). Reads opt_engine batch-sweep outputs (run with --with-daily) of configs/hunt/round2_risk_*.jsonl.

Checks, all pre-declared in the specs:
  1. Rolling walk-forward: train 18 months, test the next 3, step 3. Pick the cell with the best *plateau* score on the
     train window (mean %/mo of the cell and its one-step neighbours) among cells that fit the limits there. Stitch tests.
  2. Fixed splits 2024-07-01 and 2025-01-01: share of each cell's neighbours that are positive in both halves.
  3. Yearly %/mo of the walk-forward picks and of the round-1 call w150 cell.
  4. Monthly bootstrap of the stitched walk-forward series: P(mean month <= 0).
  5. Side rule without hindsight: each month trade the side (call/put) whose same-parameter cell made more over the
     trailing 6 or 12 months; and the drift rule (call when Nifty's trailing 60-day return < 0) if features.parquet loads.
Usage: python3 research/hunt/round2_risk_robust.py OUT_nifty.json [OUT_sensex.json ...] [--json results/hunt/round2_risk_robust.json]
"""
import collections, datetime as dt, json, os, random, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "r15"))
from score import score  # noqa: E402

CAP = 100_000
AXES = {"wing": [["w100", "w150", "w200", "w250"], ["sw0.75", "sw1.0", "sw1.5"], ["k1", "k2", "k3"]], "lsl": [["20", "30", "40", "50"]],
        "sl": [["1000", "1500", "2000", "2500"]], "x": [["1430", "1445", "1500", "1515", "settle"]],
        "e": [["0920", "0930", "0945", "1000", "1100", "1200", "1300"]]}
REF = "R2|ix=nifty|side=call|wing=w150|lsl=30|sl=1500|x=1515|e=0920|short=atm|gate=none|tgt=0|dte=0|slip=1"
PASS = dict(wf_pct=1.0, boot_p=0.10, nb_share=0.60)


def parse(i):
    return dict(kv.split("=", 1) for kv in i.split("|")[1:])


def key(p):
    return "R2|" + "|".join(f"{k}={v}" for k, v in p.items())


def load(paths):
    out = {}
    for path in paths:
        for r in json.load(open(path))["results"]:
            if r.get("status") == "SUCCESS" and str(r["id"]).startswith("R2|"):
                out[r["id"]] = sorted([int(d[0]), d[1], d[5]] for d in r["daily"])
    return out


def neighbours(i, series):
    p, out = parse(i), []
    for ax, orders in AXES.items():
        for vals in orders:
            if p.get(ax) in vals:
                j = vals.index(p[ax])
                for k in (j - 1, j + 1):
                    if 0 <= k < len(vals):
                        q = key(dict(p, **{ax: vals[k]}))
                        if q in series:
                            out.append(q)
    return out


def window(rows, a, b):
    return [r for r in rows if a <= r[0] < b]


def fits(s, min_trades):
    return s and s["trades"] >= min_trades and s["peak_margin"] <= CAP and s["worst_day_pct"] >= -3 and s["worst_week_pct"] >= -5


def ymd(d):
    return d.year * 10000 + d.month * 100 + d.day


def add_months(n, k):
    y, m = divmod(n // 10000 * 12 + n // 100 % 100 - 1 + k, 12)
    return y * 10000 + (m + 1) * 100 + 1


def walk_forward(series, train=18, test=3, min_trades=25):
    d0 = min(r[0] for rows in series.values() for r in rows)
    d1 = max(r[0] for rows in series.values() for r in rows)
    a, stitched, picks = d0 // 100 * 100 + 1, [], []
    while add_months(a, train) <= d1:
        t0, t1 = add_months(a, train), add_months(a, train + test)
        sc = {i: score(window(rows, a, t0)) for i, rows in series.items()}
        ok = {i for i, s in sc.items() if fits(s, min_trades)}
        plateau = {i: sum(sc[j]["per_month_pct"] for j in [i] + neighbours(i, series) if sc.get(j)) / (1 + len(neighbours(i, series)))
                   for i in ok}
        if plateau:
            best = max(plateau, key=plateau.get)
            stitched += window(series[best], t0, t1)
            picks.append({"train_from": a, "test_from": t0, "pick": best, "plateau_pct": round(plateau[best], 2)})
        a = add_months(a, test)
    return stitched, picks


def bootstrap(rows, n=10_000, seed=7):
    mo = collections.defaultdict(float)
    for r in rows:
        mo[r[0] // 100] += r[1]
    v = list(mo.values())
    if not v:
        return None
    rnd = random.Random(seed)
    return round(sum(sum(rnd.choice(v) for _ in v) <= 0 for _ in range(n)) / n, 3)


def yearly(rows):
    y = collections.defaultdict(list)
    for r in rows:
        y[r[0] // 10000].append(r)
    return {k: score(v)["per_month_pct"] for k, v in sorted(y.items())}


_POS = {}


def positive_both(rows, split):
    k = (id(rows), split)
    if k not in _POS:
        _POS[k] = all(score(window(rows, *w)).get("per_month_pct", 0) > 0 for w in ((0, split), (split, 99999999)))
    return _POS[k]


def stability(series, split):
    out = {}
    for i in series:
        nb = neighbours(i, series)
        if nb:
            pos = [positive_both(series[j], split) for j in nb]
            out[i] = round(sum(pos) / len(pos), 2)
    return out


def side_switch(series, look):
    """Each month trade call or put, whichever same-parameter cell made more over the trailing `look` months."""
    out = {}
    for i in series:
        p = parse(i)
        if p["side"] != "call" or key(dict(p, side="put")) not in series:
            continue
        c, q = series[i], series[key(dict(p, side="put"))]
        mc, mq = collections.defaultdict(float), collections.defaultdict(float)
        for r in c:
            mc[r[0] // 100] += r[1]
        for r in q:
            mq[r[0] // 100] += r[1]
        months = sorted(set(mc) | set(mq))
        pick = {}
        for k, m in enumerate(months[look:], look):
            past = months[k - look:k]
            pick[m] = "call" if sum(mc[x] for x in past) >= sum(mq[x] for x in past) else "put"
        out[key(dict(p, side=f"switch{look}"))] = sorted([r for r in c if pick.get(r[0] // 100) == "call"] +
                                                         [r for r in q if pick.get(r[0] // 100) == "put"])
    return out


def drift_switch(series):
    """Call side when Nifty's trailing 60-trading-day return (known at the previous close) is negative, else put."""
    try:
        import pandas as pd
        f = pd.read_parquet(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data/sim/features.parquet"))
    except Exception as e:  # pyarrow or the file may be missing in this environment
        print(f"drift rule skipped: {str(e).splitlines()[0]}")
        return {}
    f = f.sort_values("date")
    ret60 = (1 + f["prev_ret_pct"] / 100).rolling(60).apply(lambda x: x.prod() - 1, raw=True)
    down = dict(zip(f["date"].astype(int), ret60 < 0))
    out = {}
    for i in series:
        p = parse(i)
        if p["side"] == "call" and key(dict(p, side="put")) in series:
            q = series[key(dict(p, side="put"))]
            out[key(dict(p, side="drift"))] = sorted([r for r in series[i] if down.get(r[0])] + [r for r in q if down.get(r[0]) is False])
    return out


def report(name, series, split_wf=20250101):
    print(f"\n=== {name}: {len(series)} cells ===")
    res = {"cells": len(series)}
    for sub, pred in (("all", lambda p: True), ("call", lambda p: p["side"] == "call")):
        s = {i: r for i, r in series.items() if pred(parse(i))}
        if not s:
            continue
        st, picks = walk_forward(s)
        sc, bp = score(st), bootstrap(st)
        stab = stability(s, 20240701)
        nb = [stab.get(p["pick"], 0) for p in picks]
        res[f"wf_{sub}"] = dict(score=sc, boot_p=bp, yearly=yearly(st) if st else {}, picks=picks,
                                pick_nb_share=round(sum(nb) / len(nb), 2) if nb else None)
        if sc:
            ok = sc["per_month_pct"] >= PASS["wf_pct"] and bp <= PASS["boot_p"] and sc["fits"] and res[f"wf_{sub}"]["pick_nb_share"] >= PASS["nb_share"]
            res[f"wf_{sub}"]["pass"] = ok
            print(f"walk-forward [{sub}] {sc['per_month_pct']}%/mo, day {sc['worst_day_pct']}, week {sc['worst_week_pct']}, "
                  f"margin {sc['peak_margin']}, P(mean<=0) {bp}, picks' neighbour share {res[f'wf_{sub}']['pick_nb_share']} -> "
                  f"{'PASS' if ok else 'fail'}")
            print("  yearly %/mo:", res[f"wf_{sub}"]["yearly"])
    for split in (20240701, 20250101):
        stab = stability(series, split)
        good = [i for i, v in stab.items() if v >= PASS["nb_share"]]
        res[f"stable_{split}"] = {"cells_with_60pct_neighbours_positive": len(good), "of": len(stab), "ref": stab.get(REF)}
        print(f"split {split}: {len(good)}/{len(stab)} cells have >=60% neighbours positive in both halves; ref cell {stab.get(REF)}")
    if REF in series:
        res["ref_yearly"] = yearly(series[REF])
        print("ref cell yearly %/mo:", res["ref_yearly"])
    for rule, s in [(f"switch{k}", side_switch(series, k)) for k in (6, 12)] + [("drift", drift_switch(series))]:
        if s:
            sc = {i: (score(window(r, 0, split_wf)), score(window(r, split_wf, 99999999))) for i, r in s.items()}
            both = [i for i, (a, b) in sc.items() if a and b and a["per_month_pct"] > 0 and b["per_month_pct"] > 0]
            fitb = [i for i in both if fits(sc[i][1], 20)]
            med = sorted(b["per_month_pct"] for a, b in sc.values() if b)[len(sc) // 2]
            res[rule] = {"cells": len(s), "positive_both_halves": len(both), "fit_oos": len(fitb), "median_oos_pct": med}
            print(f"side rule {rule}: {len(both)}/{len(s)} positive in both halves, {len(fitb)} also fit OOS, median OOS {med}%/mo")
    return res


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    if out in args:
        args.remove(out)
    allr = load(args)
    groups = collections.defaultdict(dict)
    for i, r in allr.items():
        p = parse(i)
        groups[f"{p['ix']} short={p['short']} gate={p['gate']} tgt={p['tgt']} dte={p['dte']} slip={p['slip']}"][i] = r
    res = {g: report(g, s) for g, s in sorted(groups.items())}
    # Sensex is the held-out instrument: score the Sensex twin of every Nifty walk-forward pick (same parameters)
    twins = {}
    for g, r in res.items():
        for p in r.get("wf_call", {}).get("picks", []) + r.get("wf_all", {}).get("picks", []):
            t = key(dict(parse(p["pick"]), ix="sensex"))
            if t in allr and t not in twins:
                twins[t] = score(allr[t])
    if twins:
        pos = sum(s["per_month_pct"] > 0 for s in twins.values())
        print(f"\nSensex twins of Nifty picks: {pos}/{len(twins)} positive; mean {sum(s['per_month_pct'] for s in twins.values()) / len(twins):.2f}%/mo")
        res["sensex_twins"] = twins
    if out:
        json.dump(res, open(out, "w"), indent=1, default=str)
        print(f"\nwrote {out}")
