#!/usr/bin/env python3
"""Round 15 index-level gates and option stage (specs/round15_ideas.md). q = ln(realised / VIX-implied) over a window.

  python3 research/hunt/round15_ideas.py nikkei|macro|holiday|season --deb data/idxsrc
  python3 research/hunt/round15_ideas.py morning --deb data/idxsrc            # writes day sets for the calm-morning option cells
  opt_engine batch-sweep ... configs/hunt/round15_morning.jsonl --out results/hunt/raw/round15_morning.json --with-daily
  python3 research/hunt/round15_ideas.py morning-opt
FRED daily CSVs in data/hunt/fred_<ID>.csv (fredgraph.csv?id=NIKKEI225, SP500, DCOILWTICO, DGS10, DEXINUS). Output results/hunt/round15_<name>.json.
"""
import bisect, datetime as dt, json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import round13_ideas as r13  # noqa: E402
from round12_quant import q_rows, q_block, periods, vix_days, SPLIT, HALF  # noqa: E402
from round8_quant import P, at, rv, diff, nw_ols  # noqa: E402

M0920, M1030, M1115, M1130, M1515 = 4, 74, 119, 134, 359


def save(name, out):
    json.dump(out, open(P(f"results/hunt/round15_{name}.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k in ("gate", "days", "n_tests", "note")}, indent=1))


r13.save = lambda name, out: save(name, out)


def fred(series):
    out = {}
    for ln in open(P(f"data/hunt/fred_{series}.csv")).read().splitlines()[1:]:
        d, v = ln.split(",")
        if v not in (".", ""):
            out[int(d.replace("-", ""))] = float(v)
    return out


def prev_obs(series_dates, d, k=1):
    """k-th latest observation date strictly before session date d."""
    i = bisect.bisect_left(series_dates, d)
    return series_dates[i - k] if i - k >= 0 else None


def window(bars, vix, m0, m1):
    """(realised, implied) for the window; None if missing."""
    v = at(vix, m0)
    r = rv(bars, m0, m1)
    if not v or not r:
        return None
    return r, v / 100 * math.sqrt((m1 - m0) / (375 * 252))


# ------------------------------------------------------------------ A. Nikkei
def cmd_nikkei(deb):
    from round10_quant import sessions
    nk, sp = fred("NIKKEI225"), fred("SP500")
    nkd, spd = sorted(nk), sorted(sp)
    vix = vix_days(deb)
    rows, x_s, x_n = [], [], []
    for s in sessions():
        d = s["date"]
        if d not in nk or d not in vix or d < 20161213:
            continue
        pn = prev_obs(nkd, d)
        a, b = prev_obs(spd, d), prev_obs(spd, d, 2)
        w = window(s["bars"], vix[d], M1130, M1515)
        w9 = at(s["bars"], M1130) and at(s["bars"], M1515)
        if not (pn and a and b and w and w9):
            continue
        rows.append({"date": d, "rn": math.log(nk[d] / nk[pn]), "rs": math.log(sp[a] / sp[b]), "q": math.log(w[0] / w[1]),
                     "r_pm": math.log(at(s["bars"], M1515) / at(s["bars"], M1130))})
    is_rows = [r for r in rows if r["date"] < SPLIT]
    beta = float(np.polyfit([r["rs"] for r in is_rows], [r["rn"] for r in is_rows], 1)[0])
    # controls for q: ln VIX at 11:30, ln yesterday's realised (09:20-15:15), |gap|
    qd = {r["date"]: r for r in q_rows(deb)}
    out_rows = []
    for r in rows:
        c = qd.get(r["date"])
        if not c or c["lrv_prev"] is None:
            continue
        out_rows.append(r | {"resid": r["rn"] - beta * r["rs"], "absn": abs(r["rn"]), "lv": c["lv"], "lrv_prev": c["lrv_prev"], "agap": c["agap"], "r_day": r["r_pm"], "r_cc": r["r_pm"]})
    res = {}
    for nm, key in (("resid_direction", "resid"), ("raw_direction", "rn")):
        res[nm] = tercile(out_rows, key, "r_pm", scale=1e4, bar=15)
    res["abs_nikkei_vol"] = tercile(out_rows, "absn", "q", bar=0.06, nw=True)
    res["abs_resid_vol"] = tercile([r | {"absr": abs(r["resid"])} for r in out_rows], "absr", "q", bar=0.06, nw=True)
    gate = {k: v["pass"] for k, v in res.items()}
    save("nikkei_lead", {"days": len(out_rows), "beta_nikkei_on_spx": round(beta, 3), "n_tests": 4, "tests": res, "gate": gate | {"pass": any(gate.values())}})


def tercile(rows, key, target, scale=1.0, bar=0.06, nw=False):
    cut = sorted(r[key] for r in rows if r["date"] < SPLIT)
    c1, c2 = cut[len(cut) // 3], cut[2 * len(cut) // 3]

    def blk(rs):
        top = [r[target] * scale for r in rs if r[key] >= c2]
        bot = [r[target] * scale for r in rs if r[key] <= c1]
        o = {"n": len(rs), "diff": diff(top, bot)}
        if nw and len(rs) > 100:
            b, t = nw_ols([r[target] for r in rs], [[r[key], r["lv"], r["lrv_prev"], r["agap"]] for r in rs])
            o["nw"] = {"beta": round(float(b[1]), 4), "t_nw": round(float(t[1]), 2)}
        return o
    res = r13.periods(rows, blk, lo_is=rows[0]["date"])
    d = lambda p: res[p]["diff"]  # noqa: E731
    s = 1 if (d("is").get("diff") or 0) > 0 else -1
    ok = s * (d("is").get("diff") or 0) >= bar and s * (d("is").get("t") or 0) >= 2.5 and all(s * (d(p).get("diff") or 0) > 0 for p in ("is_first_half", "is_second_half", "oos"))
    if nw:
        ok = ok and s * (res["is"].get("nw", {}).get("t_nw") or 0) >= 2.5
    return {"periods": res, "bar": bar, "pass": bool(ok)}


# ------------------------------------------------------------------ B. macro shock
def cmd_macro(deb):
    series = {k: fred(k) for k in ("DCOILWTICO", "DGS10", "DEXINUS")}
    absch = {}
    for k, s in series.items():
        ds = sorted(s)
        ch = {}
        for i in range(1, len(ds)):
            ch[ds[i]] = abs(s[ds[i]] - s[ds[i - 1]]) if k == "DGS10" else abs(math.log(s[ds[i]] / s[ds[i - 1]])) if s[ds[i - 1]] > 0 and s[ds[i]] > 0 else None
        absch[k] = (ds, ch)
    zs = {}
    for k, (ds, ch) in absch.items():
        z = {}
        for i in range(260, len(ds)):
            base = [ch[d] for d in ds[i - 250:i] if ch.get(d) is not None]
            if len(base) > 200 and ch.get(ds[i]) is not None:
                z[ds[i]] = ch[ds[i]] / (np.mean(base) + 1e-12)
        zs[k] = (ds, z)
    rows = q_rows(deb)
    sig = {}
    for r in rows:
        vals = []
        for k, (ds, z) in zs.items():
            p = prev_obs(ds, r["date"])
            if p in z:
                vals.append(z[p])
        if len(vals) == 3:
            sig[r["date"]] = float(np.mean(vals))
    r13.signal_gate("macro_shock", r13.attach(rows, sig), {"n_tests": 3, "note": "mean of |chg| / trailing-250-obs mean |chg| for WTI, US 10y yield and USD/INR, last observation before the session"})


# ------------------------------------------------------------------ C. holidays and E. results season
def cmd_holiday(deb):
    rows = q_rows(deb)
    ds = [r["date"] for r in rows]
    day = lambda d: dt.date(d // 10000, d // 100 % 100, d % 100)  # noqa: E731

    def weekday_gap(a, b):
        x, n = day(a) + dt.timedelta(days=1), 0
        while x < day(b):
            n += x.weekday() < 5
            x += dt.timedelta(days=1)
        return n
    for i, r in enumerate(rows):
        r["pre_hol"] = i + 1 < len(rows) and weekday_gap(ds[i], ds[i + 1]) >= 1
        r["post_hol"] = i > 0 and weekday_gap(ds[i - 1], ds[i]) >= 1
    out = {"days": len(rows), "n_tests": 3, "pre_holiday_sessions": sum(r["pre_hol"] for r in rows), "post_holiday_sessions": sum(r["post_hol"] for r in rows)}
    gate = {}
    for flag in ("pre_hol", "post_hol"):
        out[flag] = periods(rows, lambda rs, f=flag: q_block(rs, f), lo_is=rows[0]["date"])
        g = lambda p: out[flag][p].get("q", {})  # noqa: E731
        s = 1 if (g("is").get("diff") or 0) > 0 else -1
        gate[flag + " q"] = bool(s * (g("is").get("diff") or 0) >= 0.06 and s * (g("is").get("t") or 0) >= 2.5 and s * (out[flag]["is"].get("q_nw", {}).get("t_nw") or 0) >= 2.5
                                 and all(s * (g(p).get("diff") or 0) > 0 for p in ("is_first_half", "is_second_half", "oos")))
        if flag == "pre_hol":
            gr = lambda p: out[flag][p].get("r_cc_bps", {})  # noqa: E731
            sr = 1 if (gr("is").get("diff") or 0) > 0 else -1
            gate["pre_hol r_cc"] = bool(sr * (gr("is").get("diff") or 0) >= 15 and sr * (gr("is").get("t") or 0) >= 2.5 and all(sr * (gr(p).get("diff") or 0) > 0 for p in ("is_first_half", "is_second_half", "oos")))
    save("holiday_calm", out | {"gate": gate | {"pass": any(gate.values())}})


def cmd_season(deb):
    rows = q_rows(deb)
    for r in rows:
        m, d = r["date"] // 100 % 100, r["date"] % 100
        r["season"] = m in (1, 4, 7, 10) and d >= 15
    out = {"days": len(rows), "n_tests": 2, "flagged": sum(r["season"] for r in rows)}
    out["season"] = periods(rows, lambda rs: q_block(rs, "season"), lo_is=rows[0]["date"])
    g = lambda t, p: out["season"][p].get(t, {})  # noqa: E731
    gate = {}
    for t, bar in (("q", 0.06), ("r_cc_bps", 15)):
        s = 1 if (g(t, "is").get("diff") or 0) > 0 else -1
        gate[t] = bool(s * (g(t, "is").get("diff") or 0) >= bar and s * (g(t, "is").get("t") or 0) >= 2.5 and all(s * (g(t, p).get("diff") or 0) > 0 for p in ("is_first_half", "is_second_half", "oos"))
                       and (t != "q" or s * (out["season"]["is"].get("q_nw", {}).get("t_nw") or 0) >= 2.5))
    save("results_season", out | {"gate": gate | {"pass": any(gate.values())}})


# ------------------------------------------------------------------ D. calm morning
def cmd_morning(deb):
    from round10_quant import sessions
    vix = vix_days(deb)
    qd = {r["date"]: r for r in q_rows(deb)}
    res, sets = {}, {}
    for E, nm in ((M1030, "1030"), (M1115, "1115"), (194, "1230")):
        rows = []
        for s in sessions():
            d = s["date"]
            if d not in vix or d not in qd or qd[d]["lrv_prev"] is None:
                continue
            am, pm = window(s["bars"], vix[d], M0920, E), window(s["bars"], vix[d], E, M1515)
            cE, c15 = at(s["bars"], E), at(s["bars"], M1515)
            if not (am and pm and cE and c15):
                continue
            c = qd[d]
            rows.append({"date": d, "sig": math.log(am[0] / am[1]), "q": math.log(pm[0] / pm[1]), "r_day": math.log(c15 / cE), "r_cc": c["r_cc"],
                         "lv": c["lv"], "lrv_prev": c["lrv_prev"], "agap": c["agap"]})
        is_sig = sorted(r["sig"] for r in rows if r["date"] < SPLIT)
        c1, c2 = is_sig[len(is_sig) // 3], is_sig[2 * len(is_sig) // 3]
        for r in rows:
            r["top"], r["bot"] = r["sig"] >= c2, r["sig"] <= c1
        res[nm] = r13.periods(rows, r13.tercile_block, lo_is=rows[0]["date"])
        sets[nm] = {"calm": [r["date"] for r in rows if r["bot"]], "busy": [r["date"] for r in rows if r["top"]], "cuts": [c1, c2]}
        q = res[nm]
        print(nm, "q top-bottom IS", q["is"]["q"], "OOS", q["oos"]["q"], "NW", q["is"].get("q_nw"), "r_pm bps IS", q["is"]["r_day_bps"], flush=True)
    gate = {}
    for nm, q in res.items():
        d = lambda p: q[p]["q"]  # noqa: E731
        s = 1 if (d("is").get("diff") or 0) > 0 else -1
        gate[nm + " q"] = bool(s * (d("is").get("diff") or 0) >= 0.10 and s * (d("is").get("t") or 0) >= 2.5 and s * (q["is"].get("q_nw", {}).get("t_nw") or 0) >= 2.5
                               and all(s * (d(p).get("diff") or 0) > 0 for p in ("is_first_half", "is_second_half", "oos")))
        dr = lambda p: q[p]["r_day_bps"]  # noqa: E731
        sr = 1 if (dr("is").get("diff") or 0) > 0 else -1
        gate[nm + " r_pm"] = bool(sr * (dr("is").get("diff") or 0) >= 15 and sr * (dr("is").get("t") or 0) >= 2.5 and all(sr * (dr(p).get("diff") or 0) > 0 for p in ("is_first_half", "is_second_half", "oos")))
    save("calm_morning", {"n_tests": 6, "periods": res, "gate": gate | {"pass": any(gate.values())}})
    json.dump(sets, open(P("results/hunt/raw/round15_morning_sets.json"), "w"))


def cmd_morning_opt():
    from round7_quant import halves, spa_is
    from round8_quant import raw_daily
    sets = json.load(open(P("results/hunt/raw/round15_morning_sets.json")))
    series, base_all = {}, raw_daily(P("results/hunt/raw/round15_morning.json"))
    for nm, base in base_all.items():
        e = nm.split()[1]                                           # "R15M 1030 fly n4"
        calm, busy = set(sets[e]["calm"]), set(sets[e]["busy"])
        for lab, ds in (("calm", calm), ("busy", busy)):
            for td, g in (("all", lambda t: True), ("tdte0", lambda t: t == 0), ("tdte1-4", lambda t: t != 0)):
                series[f"{nm[5:]} {lab} {td}"] = [r[:3] if r[0] in ds and g(r[3]) else [r[0], 0.0, 0] for r in base]
        series[f"{nm[5:]} unconditional"] = [r[:3] for r in base]
    tested = {k: v for k, v in series.items() if " calm " in k}
    out = {"spa_is": spa_is(tested), "tested_series": len(tested), "cells": {k: halves(v) for k, v in series.items()}}
    json.dump(out, open(P("results/hunt/round15_calm_morning_options.json"), "w"), indent=1)
    print(json.dumps(out["spa_is"]))
    for k in sorted(out["cells"]):
        if k.endswith(" all") or k.endswith("unconditional"):
            c = out["cells"][k]
            print(f'{k:34s} IS {c["is"]["per_month_pct"]} %/mo t {c["is"]["t"]} n {c["is"]["trades"]} | OOS {c["oos"]["per_month_pct"]} t {c["oos"]["t"]} n {c["oos"]["trades"]} day {c["oos"]["worst_day_pct"]} wk {c["oos"]["worst_week_pct"]} mg {c["is"]["peak_margin"]}')


if __name__ == "__main__":
    a = sys.argv
    arg = lambda k: a[a.index(k) + 1] if k in a else None  # noqa: E731
    cmd = a[1] if len(a) > 1 else ""
    fns = {"nikkei": cmd_nikkei, "macro": cmd_macro, "holiday": cmd_holiday, "season": cmd_season, "morning": cmd_morning}
    if cmd in fns:
        fns[cmd](arg("--deb"))
    elif cmd == "morning-opt":
        cmd_morning_opt()
    else:
        sys.exit(__doc__)
