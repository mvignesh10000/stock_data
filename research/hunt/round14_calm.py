#!/usr/bin/env python3
"""Round 14: sell defined-risk premium only on days the three vol signals (US VIX spill u, heavyweight gap, Wikipedia attention) call calm.
Spec: research/hunt/specs/round14_calm_sell.md.

  python3 research/hunt/round14_calm.py signals --stocks data/stocks --deb data/idxsrc     # per-day signal table + calm sets
  opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round14_calm_sell.jsonl --out results/hunt/raw/round14_calm.json --with-daily
  python3 research/hunt/round14_calm.py opt                                                  # options stage -> results/hunt/round14_calm_sell.json
Needs results/hunt/raw/round8_spill_u.json (round8_quant.py spill), data/hunt/wiki_*.json (fetched by round13_ideas.py wiki).
"""
import json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from round12_quant import q_rows, stock_gaps, SPLIT, M0920  # noqa: E402
from round8_quant import P, at, diff, raw_daily  # noqa: E402
from round13_ideas import wiki_views  # noqa: E402


def signals(stocks, deb):
    from round10_quant import sessions
    u = {int(k): v for k, v in json.load(open(P("results/hunt/raw/round8_spill_u.json"))).items()}
    gaps = stock_gaps(stocks)
    idx9 = {r["date"]: r["r_gap"] + math.log(at(r["bars"], M0920) / r["o"]) for r in sessions()}
    pages = [wiki_views("NIFTY_50"), wiki_views("BSE_SENSEX")]
    import datetime as dt
    rows = []
    for r in q_rows(deb):
        d = r["date"]
        day = dt.date(d // 10000, d // 100 % 100, d % 100)
        prev = day - dt.timedelta(days=1)
        ab = []
        for pv in pages:
            v = pv.get(prev.strftime("%Y%m%d"))
            base = [b for b in (pv.get((prev - dt.timedelta(weeks=k)).strftime("%Y%m%d")) for k in range(1, 9)) if b]
            if v and len(base) >= 6:
                ab.append(math.log(v) - float(np.mean(np.log(base))))
        hw = None
        if d in gaps and len(gaps[d]) >= 8 and d in idx9:
            hw = max(abs(g - idx9[d]) for g in gaps[d].values())
        rows.append({"date": d, "q": r["q"], "u": u.get(d), "hw": hw, "wiki": float(np.mean(ab)) if len(ab) == 2 else None})
    return rows


def cmd_signals(stocks, deb):
    rows = [r for r in signals(stocks, deb) if r["u"] is not None and r["hw"] is not None and r["wiki"] is not None]
    is_ = [r for r in rows if r["date"] < SPLIT]
    cut = lambda k, p: float(np.quantile([r[k] for r in is_], p))  # noqa: E731
    c = {"u_q40": cut("u", .4), "u_q80": cut("u", .8), "hw_med": cut("hw", .5), "wiki_q33": cut("wiki", 1 / 3), "wiki_q67": cut("wiki", 2 / 3)}
    sets = {"strict": [], "loose": [], "flagged": []}
    for r in rows:
        flag = r["u"] >= c["u_q80"] or r["hw"] >= 0.025 or r["wiki"] >= c["wiki_q67"]
        calm = r["u"] <= c["u_q40"] and r["hw"] <= c["hw_med"] and r["wiki"] <= c["wiki_q33"]
        (sets["flagged"] if flag else sets["loose"]).append(r["date"])
        if calm:
            sets["strict"].append(r["date"])
    q = {r["date"]: r["q"] for r in rows}
    out = {"days": len(rows), "first": rows[0]["date"], "last": rows[-1]["date"], "cuts": c}
    for k, ds in sets.items():
        oth = [d for d in q if d not in set(ds)]
        out[k] = {"n_is": sum(d < SPLIT for d in ds), "n_oos": sum(d >= SPLIT for d in ds),
                  "q_is": diff([q[d] for d in ds if d < SPLIT], [q[d] for d in oth if d < SPLIT]),
                  "q_oos": diff([q[d] for d in ds if d >= SPLIT], [q[d] for d in oth if d >= SPLIT])}
    json.dump(out, open(P("results/hunt/round14_calm_signals.json"), "w"), indent=1)
    json.dump(sets, open(P("results/hunt/raw/round14_calm_sets.json"), "w"))
    print(json.dumps(out, indent=1))


def cmd_opt():
    from round7_quant import halves, spa_is
    sets = {k: set(v) for k, v in json.load(open(P("results/hunt/raw/round14_calm_sets.json"))).items()}
    universe = sets["strict"] | sets["loose"] | sets["flagged"]
    series, base_all = {}, raw_daily(P("results/hunt/raw/round14_calm.json"))
    for nm, base in base_all.items():
        short = nm.replace("R14C ", "")
        for sk in ("strict", "loose", "flagged"):
            for td, g in (("all", lambda t: True), ("tdte0", lambda t: t == 0), ("tdte1-4", lambda t: t != 0)):
                series[f"{short} {sk} {td}"] = [r[:3] if r[0] in sets[sk] and g(r[3]) else [r[0], 0.0, 0] for r in base]
        series[f"{short} unconditional"] = [r[:3] for r in base]
        series[f"{short} same-window unconditional"] = [r[:3] if r[0] in universe else [r[0], 0.0, 0] for r in base]
    tested = {k: v for k, v in series.items() if "flagged" not in k and "unconditional" not in k}
    out = {"spa_is": spa_is(tested), "tested_series": len(tested), "cells": {k: halves(v) for k, v in series.items()}}
    json.dump(out, open(P("results/hunt/round14_calm_sell.json"), "w"), indent=1)
    print(json.dumps(out["spa_is"]))
    for k in sorted(out["cells"]):
        if k.endswith(" all"):
            c = out["cells"][k]
            print(f'{k:36s} IS {c["is"]["per_month_pct"]} %/mo t {c["is"]["t"]} n {c["is"]["trades"]} | OOS {c["oos"]["per_month_pct"]} t {c["oos"]["t"]} n {c["oos"]["trades"]} '
                  f'day {c["oos"]["worst_day_pct"]} wk {c["oos"]["worst_week_pct"]} mg {c["is"]["peak_margin"]}')


if __name__ == "__main__":
    a = sys.argv
    arg = lambda k: a[a.index(k) + 1] if k in a else None  # noqa: E731
    if len(a) > 1 and a[1] == "signals":
        cmd_signals(arg("--stocks"), arg("--deb"))
    elif len(a) > 1 and a[1] == "opt":
        cmd_opt()
    else:
        sys.exit(__doc__)
