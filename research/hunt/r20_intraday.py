#!/usr/bin/env python3
"""Round 20 part B (spec: specs/round20_unhedged.md): intraday sellers, unhedged, in % of the real margin; frictionless Gate F first.
Usage: python3 research/hunt/r20_intraday.py -> results/hunt/round20_intraday.json. Needs r20_store.py build, r20_margins.py."""
import datetime as dt, json, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r20_store, r19_models as m19
import r20_overnight as ov
from scipy.stats import t as tdist

ROOT, LOT, IS_END, LAKE_END, EXIT = ov.ROOT, 65, 20241231, 20261109, 360     # exit at the 15:15 bar open
MJ = ov.MJ; SPOT = MJ["spot"]
MG1 = MJ["margins"][[k for k in MJ["margins"] if k.startswith("dte>=1")][0]]; MG0 = MJ["margins"][[k for k in MJ["margins"] if k.startswith("expiry")][0]]
STR = {"straddle": ([(0, 1, -1), (0, 0, -1)], "naked straddle"), "strangle100": ([(100, 1, -1), (-100, 0, -1)], "naked strangle +-100"),
       "strangle200": ([(200, 1, -1), (-200, 0, -1)], "naked strangle +-200"),
       "fly200": ([(0, 1, -1), (0, 0, -1), (200, 1, 1), (-200, 0, 1)], "straddle + wings +-200"), "fly300": ([(0, 1, -1), (0, 0, -1), (300, 1, 1), (-300, 0, 1)], "straddle + wings +-300")}
VAR = {"spec": (0.005, True), "statutory": (0.0, True), "frictionless": (0.0, False)}
STOP_PCT = 0.02   # overall MTM stop = 2 % of the structure's margin, on 1-minute bar closes, exit at the next bar open


def ffill(a):
    idx = np.where(~np.isnan(a), np.arange(a.shape[0]).reshape(-1, *([1] * (a.ndim - 1))), 0)
    np.maximum.accumulate(idx, axis=0, out=idx)
    return np.take_along_axis(a, idx, 0)


def sim(day, E, legs, margin, stop):
    """returns {variant: net Rs} or None. Entry = open of minute E, exit = open of minute EXIT or the bar after the stop trigger."""
    K0 = int(round(day.so[E] / 50) * 50)
    ix = []
    for off, cp, side in legs:
        si = (K0 + off - day.base) // 50
        if si < 0 or si >= day.O.shape[1]:
            return None
        ix.append((si, cp, side))
    pe = [day.O[E, si, cp] for si, cp, side in ix]
    if any(np.isnan(x) or x <= 0 for x in pe) or any(np.isnan(day.O[EXIT, si, cp]) for si, cp, side in ix):
        return None
    pnl = np.zeros(EXIT - E - 1)
    for (si, cp, side), p0 in zip(ix, pe):
        pnl += side * (day.Cf[E + 1:EXIT, si, cp] - p0) * LOT
    xm = EXIT
    if stop:
        hit = np.where(pnl <= -stop)[0]
        if len(hit):
            xm = E + 1 + int(hit[0]) + 1
    out = {}
    px = [day.Of[xm, si, cp] for si, cp, side in ix]
    if any(np.isnan(x) or x <= 0 for x in px):
        return None
    for v, (sp, st) in VAR.items():
        pts = sold = bought = 0.0
        for (si, cp, side), a, b in zip(ix, pe, px):
            r = ov.leg_pnl(float(a), float(b), side, sp, st); pts += r[0]; sold += r[1]; bought += r[2]
        out[v] = pts * LOT - (ov.net_cost(sold, bought, len(legs)) if st else 0.0)
    out["stopped"] = xm < EXIT
    return out


def welch(a, b):
    a, b = np.asarray(a), np.asarray(b)
    if len(a) < 5 or len(b) < 5:
        return float("nan")
    return float((a.mean() - b.mean()) / math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))


def stats(rows, lo, hi, per_days):
    sel = [(d, v, mg) for d, v, mg in rows if lo <= d <= hi]; pd_ = [d for d in per_days if lo <= d <= hi]
    if not sel or not pd_:
        return dict(n=0)
    r = np.array([v / mg * 100 for d, v, mg in sel]); rs = np.array([v for d, v, mg in sel])
    mo = ov.months_between(min(pd_), max(pd_)); wk = {}
    for (d, v, mg), ri in zip(sel, r):
        k = dt.datetime.strptime(str(d), "%Y%m%d").isocalendar()[:2]; wk[k] = wk.get(k, 0) + ri
    t = r.mean() / (r.std(ddof=1) / math.sqrt(len(r))) if len(r) > 2 and r.std() > 0 else float("nan")
    return dict(n=int(len(r)), mean_rs=float(rs.mean()), sum_rs=float(rs.sum()), win=float((rs > 0).mean()), net_pct_mo=float(r.sum() / mo), t=float(t), worst_day_pct=float(r.min()), worst_week_pct=float(min(wk.values())), mean_margin=float(np.mean([x[2] for x in sel])))


def main():
    days = r20_store.load()
    for d, x in days.items():
        x.Of = ffill(x.O); x.Cf = ffill(x.C)
    ds = sorted(days)
    print(len(ds), "sessions", ds[0], ds[-1])
    # calm / busy sets from the same-day morning m = ln(realised / VIX-implied) over 09:20..E (entry bar excluded)
    def msig(x, E):
        c = x.sc[4:E]
        if np.isnan(c).any() or np.isnan(x.vc[4]):
            return None
        r = np.diff(np.log(c)); rv = math.sqrt(float((r * r).sum())); iv = x.vc[4] / 100 * math.sqrt((E - 5) / (375 * 252))
        return math.log(rv / iv) if rv > 0 else None
    sets = {}
    for E in (75, 120, 195):
        m = {d: msig(days[d], E) for d in ds}; m = {d: v for d, v in m.items() if v is not None}
        is_m = sorted(v for d, v in m.items() if d <= IS_END)
        c1, c2 = is_m[len(is_m) // 3], is_m[2 * len(is_m) // 3]
        sets[E] = dict(calm=[d for d, v in m.items() if v <= c1], busy=[d for d, v in m.items() if v >= c2], all=list(m), cuts=[c1, c2])
        print(f"E {E}: calm {len(sets[E]['calm'])} (IS {sum(d <= IS_END for d in sets[E]['calm'])}, OOS {sum(IS_END < d <= LAKE_END for d in sets[E]['calm'])}), busy {len(sets[E]['busy'])}")
    exp_days = [d for d in ds if days[d].dte == 0]
    per_all = [d for d in ds]
    cells = {}

    def run(name, dset, E, sn, stopped):
        legs, mk = STR[sn]; rows = {v: [] for v in VAR}; nst = 0
        for d in dset:
            x = days[d]; mg = (MG0 if x.dte == 0 else MG1)[mk] * x.so[E] / SPOT
            r = sim(x, E, legs, mg, STOP_PCT * mg if stopped else None)
            if r is None:
                continue
            for v in VAR:
                rows[v].append((d, r[v], mg))
            nst += r["stopped"]
        cells[name] = dict(E=E, structure=sn, stop=stopped, rows=rows, n_stopped=nst)
    for E in (5, 195):
        for sn in ("straddle", "strangle100", "strangle200"):
            for stp in (False, True):
                run(f"EXP|E{E}|{sn}|stop{int(stp)}", exp_days, E, sn, stp)
    for E in (75, 120, 195):
        for sn in STR:
            for stp in (False, True):
                run(f"CALM|E{E}|{sn}|stop{int(stp)}", sets[E]["calm"], E, sn, stp)
            run(f"BUSY|E{E}|{sn}|stop0", sets[E]["busy"], E, sn, False)   # diagnostics
            run(f"ALL|E{E}|{sn}|stop0", sets[E]["all"], E, sn, False)
    P = dict(is_=(0, IS_END), oos=(IS_END + 1, LAKE_END), fresh=(LAKE_END + 1, 99999999))
    res = {}
    for nm, c in cells.items():
        r = dict(E=c["E"], structure=c["structure"], stop=c["stop"], n_stopped=c["n_stopped"])
        for pn, (lo, hi) in P.items():
            r[pn] = {v: stats(c["rows"][v], lo, hi, [d for d in per_all if lo <= d <= hi]) for v in VAR}
        res[nm] = r
    # Gate F on (E, structure) with stop0: calm frictionless vs busy, IS and OOS; cost = frictionless - spec mean
    gate = {}
    for E in (75, 120, 195):
        for sn in STR:
            a, b = cells[f"CALM|E{E}|{sn}|stop0"], cells[f"BUSY|E{E}|{sn}|stop0"]
            g = {}
            for pn, (lo, hi) in P.items():
                fa = np.array([v for d, v, mg in a["rows"]["frictionless"] if lo <= d <= hi]); fb = np.array([v for d, v, mg in b["rows"]["frictionless"] if lo <= d <= hi])
                sa = np.array([v for d, v, mg in a["rows"]["spec"] if lo <= d <= hi])
                g[pn] = dict(calm=float(fa.mean()) if len(fa) else None, busy=float(fb.mean()) if len(fb) else None, cost=float(fa.mean() - sa.mean()) if len(fa) else None, welch=welch(fa, fb), n=int(len(fa)))
            g["pass"] = bool(g["is_"]["calm"] is not None and g["is_"]["calm"] >= g["is_"]["cost"] and g["is_"]["welch"] >= 3.2 and (g["oos"]["calm"] or -1e9) > (g["oos"]["busy"] or 1e9))
            gate[f"E{E}|{sn}"] = g
    # SPA_c over the 42 family cells (OOS axis)
    fam = [k for k in cells if k.startswith(("EXP", "CALM"))]
    axis = [d for d in ds if IS_END < d <= LAKE_END]; pos = {d: i for i, d in enumerate(axis)}
    M = np.zeros((len(axis), len(fam)))
    for j, k in enumerate(fam):
        for d, v, mg in cells[k]["rows"]["spec"]:
            if d in pos:
                M[pos[d], j] += v / mg * 100
    pv, T = m19.spa_c(M)
    for k in fam:
        res[k]["spa_p"] = pv
    yr = {}
    for k in fam:
        a = {}
        for d, v, mg in cells[k]["rows"]["spec"]:
            a.setdefault(d // 10000, []).append(v / mg * 100)
        yr[k] = {str(y): dict(n=len(x), sum_pct=float(sum(x))) for y, x in sorted(a.items())}
    for k in fam:
        if k.startswith("EXP"):
            print("by year", k, " ".join(f"{y}:{x['sum_pct']:+.1f}%({x['n']})" for y, x in yr[k].items()))
    tiers = {}
    for k in fam:
        a, o = res[k]["is_"]["spec"], res[k]["oos"]["spec"]
        if not a.get("n") or not o.get("n"):
            continue
        gf = True if k.startswith("EXP") else gate[f'E{res[k]["E"]}|{res[k]["structure"]}']["pass"]
        p1 = o["worst_day_pct"] >= -3 and o["worst_week_pct"] >= -5
        t2 = gf and a["net_pct_mo"] > 0 and o["net_pct_mo"] >= 1.0 and o["t"] >= 2.0 and p1
        t1 = t2 and o["net_pct_mo"] >= 3.0 and a["t"] >= 3.24 and pv <= 0.10
        tiers[k] = dict(gateF=gf, P1=p1, tier=1 if t1 else (2 if t2 else 3))
    res_t2 = [k for k, v in tiers.items() if v["tier"] <= 2]
    print("Tier 2 or better:", res_t2)
    json.dump(dict(tiers=tiers, by_year_pct_of_margin=yr, cells=res, gate_F=gate, sets={str(E): dict(n_calm=len(s["calm"]), n_busy=len(s["busy"]), cuts=s["cuts"]) for E, s in sets.items()}, spa_p=pv, n_family=len(fam)), open(f"{ROOT}/results/hunt/round20_intraday.json", "w"), indent=1)
    print(f"SPA_c over {len(fam)} family cells (OOS): p {pv:.3f}")
    print("\nGate F (frictionless Rs per trade; calm | busy | cost | Welch t(calm-busy)) IS ; OOS")
    for k, g in gate.items():
        print(f'{k:20s} IS {g["is_"]["calm"]:+7.0f} {g["is_"]["busy"]:+7.0f} {g["is_"]["cost"]:6.0f} t {g["is_"]["welch"]:+5.2f} n {g["is_"]["n"]:4d} | OOS {g["oos"]["calm"]:+7.0f} {g["oos"]["busy"]:+7.0f} t {g["oos"]["welch"]:+5.2f} n {g["oos"]["n"]:3d} | pass {g["pass"]}')
    print("\nfamily cells: IS net %/mo (t, n) | OOS net %/mo (t, n) worst day/week % | frictionless mean Rs IS / OOS")
    for k in fam:
        r = res[k]; a, o = r["is_"]["spec"], r["oos"]["spec"]
        if not a.get("n") or not o.get("n"):
            continue
        print(f'{k:34s} {a["net_pct_mo"]:+6.2f} ({a["t"]:+5.2f}, {a["n"]:4d}) | {o["net_pct_mo"]:+6.2f} ({o["t"]:+5.2f}, {o["n"]:3d}) {o["worst_day_pct"]:+6.2f} {o["worst_week_pct"]:+6.2f} | {r["is_"]["frictionless"]["mean_rs"]:+6.0f} {r["oos"]["frictionless"]["mean_rs"]:+6.0f}')


if __name__ == "__main__":
    main()
