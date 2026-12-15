#!/usr/bin/env python3
"""Round 17 (specs/round17_ideas.md): leverage_state, last_half_hour, geomagnetic; Gate Q on the index, Gate F on frictionless option P&L.

  python3 research/hunt/round17_ideas.py configs                       # -> configs/hunt/round17_fric.jsonl (fly n4, entries 09:20 / 12:30, frictionless and default costs)
  python3 research/hunt/round17_ideas.py index --deb data/idxsrc       # Gate Q for A1, A2, B, C; writes day sets to results/hunt/raw/round17_sets.json
  opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round17_fric.jsonl --out results/hunt/raw/round17_fric.json --with-daily
  python3 research/hunt/round17_ideas.py fric                          # Gate F -> results/hunt/round17_gateF.json
Ap file: curl -L https://kp.gfz.de/app/files/Kp_ap_Ap_SN_F107_since_1932.txt -o data/hunt/kp_ap.txt
"""
import datetime as dt, json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import round13_ideas as r13  # noqa: E402
import round15_ideas as r15  # noqa: E402
from round12_quant import q_rows, SPLIT  # noqa: E402
from round8_quant import P, at, diff, raw_daily  # noqa: E402

M1430, M1500, M1529 = 315, 345, 374


def save(name, out):
    json.dump(out, open(P(f"results/hunt/round17_{name}.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k in ("gate", "days", "note")}, indent=1))


r13.save = save
SETS = {}


def gate_q(name, rows_in, sig):
    """Gate Q via round 13's signal_gate; also keeps the calm / other tercile day sets (calm = lower mean IS q) for Gate F."""
    rows = r13.attach(rows_in, sig)
    r13.signal_gate(name, rows)
    is_top = [r["q"] for r in rows if r["top"] and r["date"] < SPLIT]
    is_bot = [r["q"] for r in rows if r["bot"] and r["date"] < SPLIT]
    calm_is_top = np.mean(is_top) < np.mean(is_bot)
    SETS[name] = {"calm": [r["date"] for r in rows if (r["top"] if calm_is_top else r["bot"])],
                  "other": [r["date"] for r in rows if (r["bot"] if calm_is_top else r["top"])], "calm_side": "top" if calm_is_top else "bottom"}


def cmd_index(deb):
    import polars as pl
    rows = q_rows(deb)
    # A. leverage state, from NIFTY daily closes (data/r13/idx_daily.parquet, 2015 on)
    d = pl.read_parquet(P("data/r13/idx_daily.parquet")).sort("d")
    ds, cs = d["d"].to_list(), d["c"].to_list()
    dd, mom = {}, {}
    for i in range(252, len(ds)):
        dd[ds[i]] = math.log(cs[i - 1] / max(cs[i - 252:i]))        # drawdown of yesterday's close from the previous-252-session high
        mom[ds[i]] = math.log(cs[i - 1] / cs[i - 21])               # 20-session return to yesterday's close
    gate_q("leverage_drawdown", rows, dd)
    gate_q("leverage_momentum", rows, mom)
    # C. geomagnetic Ap of the previous calendar day (GFZ Potsdam daily Ap, column 24)
    ap = {}
    for ln in open(P("data/hunt/kp_ap.txt")):
        if ln.startswith("#") or not ln.strip():
            continue
        t = ln.split()
        ap[dt.date(int(t[0]), int(t[1]), int(t[2]))] = float(t[23])
    sig = {}
    for r in rows:
        day = dt.date(r["date"] // 10000, r["date"] // 100 % 100, r["date"] % 100) - dt.timedelta(days=1)
        if day in ap and ap[day] >= 0:
            sig[r["date"]] = math.log(1 + ap[day])
    gate_q("geomagnetic_ap", rows, sig)
    # B. penultimate half hour -> last half hour and next gap
    from round10_quant import sessions
    ss = sessions()
    by = {s["date"]: s for s in ss}
    nxt = {s["prev"]: s["date"] for s in ss}
    brow = []
    for s in ss:
        b = s["bars"]
        c14, c15, c29 = at(b, M1430), at(b, M1500), at(b, M1529)
        n = by.get(nxt.get(s["date"]))
        if None in (c14, c15, c29) or n is None:
            continue
        brow.append({"date": s["date"], "sig": math.log(c15 / c14), "r_last": math.log(c29 / c15), "r_gap": n["r_gap"]})
    res = {t: r15.tercile(brow, "sig", t, scale=1e4, bar=15) for t in ("r_last", "r_gap")}
    gate = {k: v["pass"] for k, v in res.items()}
    save("last_half_hour", {"days": len(brow), "tests": res, "gate": gate | {"pass": any(gate.values())}})
    json.dump(SETS, open(P("results/hunt/raw/round17_sets.json"), "w"))


def cmd_configs():
    from round16_refine import LEGS, EXEC, ENTRY  # noqa: F401
    out = []
    for e, hhmm in (("0920", "09:20"), ("1230", "12:30")):
        for ex in ("D0", "base"):
            legs = [{"side": s, "opt": o, "strike": {"mode": m} if m == "atm" else {"mode": m, "n": n}} for s, o, m, n in LEGS["fly_n4"]]
            i = f"R17|fly_n4|{e}|{ex}"
            out.append({"id": i, "config": {"strategy": {"kind": "algotest", "name": i, "entry_time": hhmm, "exit_time": "15:15", "no_reentry_after": "15:15",
                                                         "dte": [0, 1, 2, 3, 4], "underlying": "cash", "legs": legs, "square_off": "partial", "trail_to_breakeven": "none",
                                                         "overall": {"sl_mtm": 1500}, "sizing": {"mode": "fixed", "multiplier": 1}},
                                            "exec": {"lot_size": 65, **EXEC[ex]}}})
    with open(P("configs/hunt/round17_fric.jsonl"), "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in out)
    print(len(out), "configs")


def cmd_fric():
    sets = json.load(open(P("results/hunt/raw/round17_sets.json")))
    raw = raw_daily(P("results/hunt/raw/round17_fric.json"))
    out = {}
    for name, s in sets.items():
        calm, other = set(s["calm"]), set(s["other"])
        for e in ("0920", "1230"):
            g, n = raw[f"R17|fly_n4|{e}|D0"], raw[f"R17|fly_n4|{e}|base"]
            cell = {"calm_side": s["calm_side"]}
            for per, lo, hi in (("is", 0, SPLIT), ("oos", SPLIT, 99999999)):
                pick = lambda rows, ds: [r[1] for r in rows if lo <= r[0] < hi and r[0] in ds and r[1] != 0]  # noqa: E731
                gc, go, nc = pick(g, calm), pick(g, other), pick(n, calm)
                cell[per] = {"gross_calm_rs": round(float(np.mean(gc))) if gc else None, "n_calm": len(gc), "gross_other_rs": round(float(np.mean(go))) if go else None,
                             "calm_minus_other": diff(gc, go), "net_calm_rs": round(float(np.mean(nc))) if nc else None}
            ok = (cell["is"]["gross_calm_rs"] or 0) >= 400 and (cell["oos"]["gross_calm_rs"] or 0) >= 400 and (cell["is"]["calm_minus_other"]["t"] or 0) >= 3.2 \
                and (cell["oos"]["calm_minus_other"]["diff"] or 0) > 0
            cell["gate_F_pass"] = bool(ok)
            out[f"{name} {e}"] = cell
            print(f"{name:20s} {e} calm={s['calm_side']:6s} IS gross calm {cell['is']['gross_calm_rs']} (n{cell['is']['n_calm']}) vs other {cell['is']['gross_other_rs']} "
                  f"diff t {cell['is']['calm_minus_other']['t']} | OOS calm {cell['oos']['gross_calm_rs']} (n{cell['oos']['n_calm']}) vs other {cell['oos']['gross_other_rs']} | net calm IS {cell['is']['net_calm_rs']} OOS {cell['oos']['net_calm_rs']} | F {'PASS' if ok else 'fail'}")
    save("gateF", {"tests": out, "gate": {"pass": any(c["gate_F_pass"] for c in out.values())}})


if __name__ == "__main__":
    a = sys.argv
    if len(a) > 1 and a[1] == "configs":
        cmd_configs()
    elif len(a) > 1 and a[1] == "index":
        cmd_index(a[a.index("--deb") + 1])
    elif len(a) > 1 and a[1] == "fric":
        cmd_fric()
    else:
        sys.exit(__doc__)
