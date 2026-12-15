#!/usr/bin/env python3
"""Round 16 (specs/round16_refine.md): two-leg structures, cheaper execution, expiry day only, on the round-15 calm-morning day sets.

  python3 research/hunt/round16_refine.py configs                      # -> configs/hunt/round16_refine.jsonl
  python3 research/hunt/round16_refine.py sets --deb data/idxsrc       # calm / busy day sets (same IS cuts as round 15, data extended)
  opt_engine batch-sweep --cache data/cache/nifty_5y.bin --batch-file configs/hunt/round16_refine.jsonl --out results/hunt/raw/round16_refine.json --with-daily
  python3 research/hunt/round16_refine.py report                       # -> results/hunt/round16_refine.json
"""
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from round8_quant import P, raw_daily  # noqa: E402

ENTRY = {"1030": "10:30", "1115": "11:15", "1230": "12:30"}
LEGS = {  # (side, option, mode, n)
    "fly_n4": [("sell", "CE", "atm", 0), ("buy", "CE", "otm", 4), ("sell", "PE", "atm", 0), ("buy", "PE", "otm", 4)],
    "fly_n6": [("sell", "CE", "atm", 0), ("buy", "CE", "otm", 6), ("sell", "PE", "atm", 0), ("buy", "PE", "otm", 6)],
    "condor_o3w4": [("sell", "CE", "otm", 3), ("buy", "CE", "otm", 7), ("sell", "PE", "otm", 3), ("buy", "PE", "otm", 7)],
    "PS_atm_w4": [("sell", "PE", "atm", 0), ("buy", "PE", "otm", 4)],
    "CS_atm_w4": [("sell", "CE", "atm", 0), ("buy", "CE", "otm", 4)],
    "PS_o2_w4": [("sell", "PE", "otm", 2), ("buy", "PE", "otm", 6)],
    "CS_o2_w4": [("sell", "CE", "otm", 2), ("buy", "CE", "otm", 6)],
    "strangle_o6": [("sell", "CE", "otm", 6), ("sell", "PE", "otm", 6)],
    "strangle_o10": [("sell", "CE", "otm", 10), ("sell", "PE", "otm", 10)],
}
BASE3 = ["fly_n4", "fly_n6", "condor_o3w4"]
A_STRUCT = ["PS_atm_w4", "CS_atm_w4", "PS_o2_w4", "CS_o2_w4", "strangle_o6", "strangle_o10"]
ZERO_COSTS = {"brokerage_per_order": 0, "stt_sell_pct": 0, "exchange_txn_pct": 0, "sebi_pct": 0, "stamp_buy_pct": 0, "gst_pct": 0, "stt_exercise_pct": 0}
EXEC = {  # id suffix -> engine exec overrides
    "base": {},
    "S1": {"entry_slippage_pct": 0.25, "min_slippage_pts": 0.05},
    "S2": {"entry_slippage_pct": 0.10, "min_slippage_pts": 0.05},
    "D0": {"entry_slippage_pct": 0.0, "min_slippage_pts": 0.0, "costs": ZERO_COSTS},
    "D1": {"entry_slippage_pct": 0.0, "min_slippage_pts": 0.0},
}
# (group, structures, execution levels)
PLAN = [("A", A_STRUCT, ["base"]), ("R", BASE3, ["base"]), ("B", ["fly_n4", "fly_n6"], ["S1", "S2"]), ("D", BASE3, ["D0", "D1"])]


def cid(group, name, e, ex):
    return f"R16|{group}|{name}|{e}|{ex}"


def cmd_configs():
    out = []
    for group, names, exs in PLAN:
        for name in names:
            for e, hhmm in ENTRY.items():
                for ex in exs:
                    legs = [{"side": s, "opt": o, "strike": {"mode": m} if m == "atm" else {"mode": m, "n": n}} for s, o, m, n in LEGS[name]]
                    cfg = {"strategy": {"kind": "algotest", "name": cid(group, name, e, ex), "entry_time": hhmm, "exit_time": "15:15", "no_reentry_after": "15:15",
                                        "dte": [0, 1, 2, 3, 4], "underlying": "cash", "legs": legs, "square_off": "partial", "trail_to_breakeven": "none",
                                        "overall": {"sl_mtm": 1500}, "sizing": {"mode": "fixed", "multiplier": 1}},
                           "exec": {"lot_size": 65, **EXEC[ex]}}
                    out.append({"id": cid(group, name, e, ex), "config": cfg})
    with open(P("configs/hunt/round16_refine.jsonl"), "w") as f:
        for r in out:
            f.write(json.dumps(r) + "\n")
    print(len(out), "configs")


def cmd_sets(deb):
    import round15_ideas as r15
    r15.save = lambda name, out: None            # keep the committed round-15 JSON as it was; only the day sets are wanted
    r15.cmd_morning(deb)
    s = json.load(open(P("results/hunt/raw/round15_morning_sets.json")))
    print({k: (len(v["calm"]), len(v["busy"]), [round(c, 3) for c in v["cuts"]]) for k, v in s.items()})


def mask(base, days, tdte0=False):
    return [r[:3] if r[0] in days and (not tdte0 or r[3] == 0) else [r[0], 0.0, 0] for r in base]


def p1(h):
    """Risk gate on one period summary (IS or OOS)."""
    return (h["peak_margin"] or 1e9) <= 100000 and (h["worst_day_pct"] or -99) >= -3 and (h["worst_week_pct"] or -99) >= -5


def cmd_report():
    from round7_quant import halves, spa_is
    sets = json.load(open(P("results/hunt/raw/round15_morning_sets.json")))
    raw = raw_daily(P("results/hunt/raw/round16_refine.json"))
    tested, diag, ref = {}, {}, {}
    for key, base in raw.items():
        _, group, name, e, ex = key.split("|")
        calm, busy = set(sets[e]["calm"]), set(sets[e]["busy"])
        if group == "A":
            tested[f"A {name} {e}"] = mask(base, calm)
        elif group == "B":
            tested[f"B {name} {e} {ex}"] = mask(base, calm)
        elif group == "R":
            tested[f"C {name} {e}"] = mask(base, calm, tdte0=True)
            ref[f"R {name} {e} calm"] = mask(base, calm)
            ref[f"R {name} {e} busy"] = mask(base, busy)
            ref[f"R {name} {e} all"] = [r[:3] for r in base]
        elif group == "D":
            for lab, ds, t0 in (("calm", calm, False), ("calm tdte0", calm, True), ("busy", busy, False)):
                diag[f"{ex} {name} {e} {lab}"] = mask(base, ds, t0)
    summ = {k: halves(v) for k, v in tested.items()}
    spa = spa_is(tested)
    rows = []
    for k, h in sorted(summ.items()):
        i, o = h["is"], h["oos"]
        ok = p1(i) and p1(o) and (i["trades"] or 0) >= 30 and (o["trades"] or 0) >= 20
        rows.append((k, i, o, ok))
    picks = {}
    for g in "ABC":
        cand = [r for r in rows if r[0][0] == g and r[3]]
        if not cand:
            picks[g] = {"pick": None, "note": "no series passes the risk gate and trade counts"}
            continue
        k, i, o, _ = max(cand, key=lambda r: r[1]["per_month_pct"] or -99)
        tier2 = (i["per_month_pct"] or 0) > 0 and (o["per_month_pct"] or -99) >= 1.0 and (o["t"] or -9) >= 2.0
        nb = [r for r in rows if r[0] != k and r[0][0] == g and r[0].split()[1] == k.split()[1]]
        picks[g] = {"pick": k, "is": i, "oos": o, "tier2": bool(tier2), "neighbours_oos_positive": f"{sum((r[2]['per_month_pct'] or 0) > 0 for r in nb)}/{len(nb)}"}
    f = lambda h: f'{h["per_month_pct"]:+.2f} t{h["t"]} n{h["trades"]} mg{h["peak_margin"]:.0f} d{h["worst_day_pct"]} w{h["worst_week_pct"]}'  # noqa: E731
    print(json.dumps(spa))
    for k, i, o, ok in rows:
        print(f"{k:34s} IS {f(i)} | OOS {f(o)} | P1 {'ok' if ok else '--'}")
    print("picks", json.dumps(picks, indent=1))
    # friction decomposition on IS rupees: calm days, all tdte (D0 frictionless, D1 statutory costs only, base, S1 half slippage)
    tot = lambda s: round(sum(r[1] for r in s if r[0] < 20250101))  # noqa: E731
    dec = {}
    for name in BASE3:
        for e in ENTRY:
            calm = set(sets[e]["calm"])
            cells = {"D0": tot(diag[f"D0 {name} {e} calm"]), "D1": tot(diag[f"D1 {name} {e} calm"]), "base": tot(ref[f"R {name} {e} calm"])}
            if name != "condor_o3w4":
                cells["S1"] = tot(mask(raw[cid("B", name, e, "S1")], calm))
                cells["S2"] = tot(mask(raw[cid("B", name, e, "S2")], calm))
            dec[f"{name} {e}"] = cells | {"calm_days_is": sum(1 for d in calm if d < 20250101)}
            print(f"IS rupees {name} {e}: {cells}")
    out = {"spa_is": spa, "series": {k: halves(v) for k, v in tested.items()}, "picks": picks, "reference_r15": {k: halves(v) for k, v in ref.items()},
           "diagnostics": {k: halves(v) for k, v in diag.items()}, "is_rupees_decomposition": dec}
    json.dump(out, open(P("results/hunt/round16_refine.json"), "w"), indent=1)


if __name__ == "__main__":
    a = sys.argv
    if len(a) > 1 and a[1] == "configs":
        cmd_configs()
    elif len(a) > 1 and a[1] == "sets":
        cmd_sets(a[a.index("--deb") + 1])
    elif len(a) > 1 and a[1] == "report":
        cmd_report()
    else:
        sys.exit(__doc__)
