#!/usr/bin/env python3
"""Round 20 part A (spec: specs/round20_unhedged.md): R5 range-compression overnight seller, unhedged and with far wings, in % of the real margin.
Usage: python3 research/hunt/r20_overnight.py  -> results/hunt/round20_overnight.json and the printed table.
Needs data/hunt/r18/panel.parquet (r18_panel.py build) and results/hunt/round20_margins.json (r20_margins.py)."""
import datetime as dt, json, math, os, sys
import numpy as np, polars as pl
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r19_models as m19
from r18_panel import load_quotes

ROOT = m19.ROOT
LOT, IS_END, LAKE_END, WARM = 65, 20241231, 20261109, 250
MJ = json.load(open(f"{ROOT}/results/hunt/round20_margins.json"))
SPOT_NOW = MJ["spot"]; MG = MJ["margins"][[k for k in MJ["margins"] if k.startswith("dte>=1")][0]]
# structure: (name, margin key, legs as (offset from K0, cp 1 = call, side -1 sell / +1 buy))
def straddle(): return [(0, 1, -1), (0, 0, -1)]
STRUCT = {"A1 naked straddle": ("naked straddle", straddle())}
for dd in (100, 200, 300):
    STRUCT[f"A strangle +-{dd}"] = (f"naked strangle +-{dd}", [(dd, 1, -1), (-dd, 0, -1)])
for ww in (500, 800, 1200):
    STRUCT[f"A straddle + wings +-{ww}"] = (f"straddle + wings +-{ww}", straddle() + [(ww, 1, 1), (-ww, 0, 1)])
VARIANTS = {"spec": (0.005, True), "half_slip": (0.0025, True), "statutory": (0.0, True), "frictionless": (0.0, False)}


def leg_pnl(pe, px, side, sp, stat):
    s = (lambda p: max(sp * p, 0.10)) if sp > 0 else (lambda p: 0.0)
    if side == -1:
        pts = (pe - s(pe)) - (px + s(px)); sold, bought = pe, px
    else:
        pts = (px - s(px)) - (pe + s(pe)); sold, bought = px, pe
    return pts, sold, bought


def net_cost(sold, bought, nlegs):
    """Rs 20 an order (entry + exit per leg), exchange 0.0353 % of premium turnover, STT 0.15 % of sold premium, GST 18 % of brokerage + exchange, stamp 0.003 % of bought premium."""
    brok = 20.0 * 2 * nlegs; exch = 0.000353 * (sold + bought) * LOT
    return brok + exch + 0.0015 * sold * LOT + 0.18 * (brok + exch) + 0.00003 * bought * LOT


def trade_pnl(quo, d, dn, exp, K0, legs, sp, stat):
    pts = sold = bought = 0.0
    for off, cp, side in legs:
        pe = quo.get((d, 365, exp, K0 + off, cp)); px = quo.get((dn, 5, exp, K0 + off, cp))
        if pe is None or px is None or pe <= 0 or px <= 0:
            return None
        a, b, c = leg_pnl(pe, px, side, sp, stat); pts += a; sold += b; bought += c
    return pts * LOT - (net_cost(sold, bought, len(legs)) if stat else 0.0)


def months_between(a, b):
    return max(1.0, (dt.datetime.strptime(str(b), "%Y%m%d") - dt.datetime.strptime(str(a), "%Y%m%d")).days / 30.4375)


def stats(rows, lo, hi, all_days):
    """rows: list of (d, rs, margin) in [lo, hi]; per-trade return r = rs / margin; capital = margin."""
    sel = [(d, rs, mg) for d, rs, mg in rows if lo <= d <= hi]
    per = [d for d in all_days if lo <= d <= hi]
    if not sel or not per:
        return dict(n=0)
    r = np.array([x[1] / x[2] * 100 for x in sel]); rs = np.array([x[1] for x in sel])
    mo = months_between(min(per), max(per))
    wk, mn = {}, {}
    for (d, v, mg), ri in zip(sel, r):
        a = dt.datetime.strptime(str(d), "%Y%m%d"); wk[a.isocalendar()[:2]] = wk.get(a.isocalendar()[:2], 0) + ri; mn[(a.year, a.month)] = mn.get((a.year, a.month), 0) + ri
    t = r.mean() / (r.std(ddof=1) / math.sqrt(len(r))) if len(r) > 2 and r.std() > 0 else float("nan")
    return dict(n=int(len(r)), mean_rs=float(rs.mean()), win=float((rs > 0).mean()), net_pct_mo=float(r.sum() / mo), t=float(t), worst_night_pct=float(r.min()), worst_week_pct=float(min(wk.values())),
                worst_night_rs=float(rs.min()), months_with_trade=len(mn), months_profitable=float(np.mean([v > 0 for v in mn.values()])), months=float(mo),
                mean_margin=float(np.mean([x[2] for x in sel])))


def main():
    q_ = load_quotes(mins=(5, 365))
    quo = {(d, m, e, k, c): px for d, m, e, k, c, px in zip(q_["d"].to_list(), q_["m"].to_list(), q_["exp"].to_list(), q_["strike"].to_list(), q_["cp"].to_list(), q_["px"].to_list())}
    full = pl.read_parquet(f"{ROOT}/data/hunt/r18/panel.parquet")
    sess = sorted(set(full["d"].to_list()))
    nxt = dict(zip(sess[:-1], sess[1:]))
    p = m19.feature_frame(1)                      # tt = 1 rows, dte >= 1, Y2 target present
    last_day = max(sess)
    p = p.filter(pl.col("d") < last_day)
    dl = p["d"].to_list(); first_pred = dl[WARM]
    sig = {kd: (np.ones(p.height, bool) if kd == "M0" else m19.sell_signals(p, kd)) for kd in ("M0", "M1")}
    S = dict(zip(dl, p["S"].to_list())); EX = dict(zip(dl, p["exp"].to_list()))
    per = {"wf_is": (first_pred, IS_END), "oos": (IS_END + 1, LAKE_END), "fresh": (LAKE_END + 1, 99999999)}
    all_days = [d for d in dl if d >= first_pred]
    res, series = {}, {}
    for sn, (mk, legs) in STRUCT.items():
        mg0 = MG[mk]
        for kd in ("M0", "M1"):
            days = [d for d, s in zip(dl, sig[kd]) if s and d >= first_pred]
            out = {v: [] for v in VARIANTS}; dropped = 0
            for d in days:
                K0 = int(round(S[d] / 50) * 50); mg = mg0 * S[d] / SPOT_NOW
                vals = {v: trade_pnl(quo, d, nxt[d], EX[d], K0, legs, sp, st) for v, (sp, st) in VARIANTS.items()}
                if any(x is None for x in vals.values()):
                    dropped += 1; continue
                for v in VARIANTS:
                    out[v].append((d, vals[v], mg))
            key = f"{sn}|{kd}"
            series[key] = out
            r = dict(structure=sn, model=kd, margin_today=mg0, dropped=dropped, signals=len(days))
            for pn, (lo, hi) in per.items():
                r[pn] = {v: stats(out[v], lo, hi, all_days if pn != "fresh" else [d for d in dl if d >= lo]) for v in VARIANTS}
            res[f"{sn}|{kd}"] = r
    # SPA_c over the 7 M1 series (OOS axis), placebo vs M0 nights, edge kept
    keys = [k for k in res if k.endswith("|M1")]
    axis = sorted(d for d in sess if IS_END < d <= LAKE_END); pos = {d: i for i, d in enumerate(axis)}
    M = np.zeros((len(axis), len(keys)))
    for j, k in enumerate(keys):
        for d, v, mg in series[k]["spec"]:
            if d in pos:
                M[pos[d], j] += v / mg * 100
    pv, T = m19.spa_c(M)
    rng = np.random.default_rng(200)
    for k in keys:
        res[k]["spa_p"] = pv
        pool = np.array([v / mg * 100 for d, v, mg in series[k.replace("|M1", "|M0")]["spec"] if IS_END < d <= LAKE_END])
        ov = [v / mg * 100 for d, v, mg in series[k]["spec"] if IS_END < d <= LAKE_END]
        if len(ov) >= 5 and len(pool) > len(ov):
            obs = float(np.mean(ov)); res[k]["placebo_p"] = float(sum(rng.choice(pool, len(ov), replace=False).mean() >= obs for _ in range(1000)) / 1000)
    base = {d: v for d, v, mg in series["A1 naked straddle|M1"]["frictionless"]}
    for k in keys:
        com = [(d, v) for d, v, mg in series[k]["frictionless"] if d in base]
        for pn, (lo, hi) in per.items():
            xs = [v for d, v in com if lo <= d <= hi]; ys = [base[d] for d, v in com if lo <= d <= hi]
            res[k][f"edge_kept_{pn}"] = float(np.mean(xs) / np.mean(ys)) if ys and np.mean(ys) != 0 else None
    # ten worst nights of the naked straddle (descriptive)
    w = sorted(series["A1 naked straddle|M1"]["spec"], key=lambda x: x[1])[:10]
    res["_worst_nights_A1_M1"] = [dict(d=d, rs=float(v), pct=float(v / mg * 100)) for d, v, mg in w]
    # tail frequency and monthly / quarterly profile (descriptive): selected nights (M1) against the other nights, WF-IS + OOS together
    tails, monthly = {}, {}
    for sn in ("A1 naked straddle", "A strangle +-200"):
        m1 = {d: v / mg * 100 for d, v, mg in series[f"{sn}|M1"]["spec"]}; m0 = {d: v / mg * 100 for d, v, mg in series[f"{sn}|M0"]["spec"] if d not in m1}
        fr = lambda a: {f"n": len(a), "p_below_-3": float(np.mean(np.array(a) < -3)), "p_below_-5": float(np.mean(np.array(a) < -5)), "p_below_-10": float(np.mean(np.array(a) < -10)), "p_below_-20": float(np.mean(np.array(a) < -20)), "min": float(min(a))}
        tails[sn] = dict(selected=fr(list(m1.values())), other=fr(list(m0.values())))
        mm = {}
        for d, r in m1.items():
            if d > IS_END:
                mm[d // 100] = mm.get(d // 100, 0) + r
        qq = {}
        for k, v in mm.items():
            qk = (k // 100, (k % 100 - 1) // 3); qq[qk] = qq.get(qk, 0) + v
        monthly[sn] = dict(months={str(k): float(v) for k, v in sorted(mm.items())}, quarters={f"{k[0]}Q{k[1] + 1}": float(v) for k, v in sorted(qq.items())})
    tiers = {}
    for k in keys:
        a, o = res[k]["wf_is"]["spec"], res[k]["oos"]["spec"]
        if not a.get("n") or not o.get("n"):
            continue
        edge = a["net_pct_mo"] > 0 and o["net_pct_mo"] >= 1.0 and o["t"] >= 2.0 and res[k]["spa_p"] <= 0.10 and res[k].get("placebo_p", 1) <= 0.10 and o["months_profitable"] >= 0.60
        lim = o["worst_night_pct"] >= -3 and o["worst_week_pct"] >= -5
        t1 = edge and lim and o["net_pct_mo"] >= 3.0
        tiers[k] = dict(edge=edge, limits_ok=lim, tier=1 if t1 else (2 if edge else 3), limit_adjusted_pct_mo=float(o["net_pct_mo"] / max(1.0, -o["worst_night_pct"] / 3, -o["worst_week_pct"] / 5)))
    res["_tiers"] = tiers
    for k, v in tiers.items():
        print("tier", k, v)
    res["_tails"] = tails; res["_monthly_oos_M1"] = monthly
    yr = {}
    for k in keys:
        a = {}
        for d, v, mg in series[k]["spec"]:
            a.setdefault(d // 10000, []).append(v / mg * 100)
        yr[k] = {str(y): dict(n=len(x), sum_pct=float(sum(x))) for y, x in sorted(a.items())}
    res["_by_year_pct_of_margin"] = yr
    for k, v in yr.items():
        print("by year", k, " ".join(f"{y}:{x['sum_pct']:+.1f}%({x['n']})" for y, x in v.items()))
    json.dump(res, open(f"{ROOT}/results/hunt/round20_overnight.json", "w"), indent=1)
    for sn, t_ in tails.items():
        print("tail", sn, "selected", {k: round(v, 4) for k, v in t_["selected"].items()}, "| other", {k: round(v, 4) for k, v in t_["other"].items()})
    for sn, m_ in monthly.items():
        print("OOS months", sn, " ".join(f"{k}:{v:+.1f}" for k, v in m_["months"].items())); print("OOS quarters", sn, " ".join(f"{k}:{v:+.1f}" for k, v in m_["quarters"].items()))
    print(f"SPA_c over {len(keys)} structures (OOS): p {pv:.3f}")
    hdr = f'{"series":28s} {"drop":>4s} | {"n":>4s} {"meanRs":>7s} {"%/mo":>6s} {"t":>5s} {"worstN%":>7s} {"worstW%":>7s} {"mProf":>5s}'
    for pn in ("wf_is", "oos", "fresh"):
        print(f"--- {pn} (spec costs)"); print(hdr)
        for k, r in res.items():
            if k.startswith("_") or not k.endswith("|M1"):
                continue
            s = r[pn]["spec"]
            if s.get("n", 0) == 0:
                continue
            print(f'{k:28s} {r["dropped"]:4d} | {s["n"]:4d} {s["mean_rs"]:+7.0f} {s["net_pct_mo"]:+6.2f} {s["t"]:+5.2f} {s["worst_night_pct"]:+7.2f} {s["worst_week_pct"]:+7.2f} {s["months_profitable"]:5.2f}')
    print("--- OOS cost variants, mean Rs per night (M1) | placebo p | edge kept vs naked straddle (IS / OOS)")
    for k in keys:
        r = res[k]; o = r["oos"]
        print(f'{k:28s}', *[f'{v}:{o[v]["mean_rs"]:+.0f}' for v in VARIANTS if o[v].get("n")], f'| plc {r.get("placebo_p", float("nan")):.2f} | kept {r.get("edge_kept_wf_is")} / {r.get("edge_kept_oos")}')
    print("--- M0 (every night) OOS net %/mo, spec")
    for k, r in res.items():
        if not k.startswith("_") and k.endswith("|M0") and r["oos"]["spec"].get("n"):
            s = r["oos"]["spec"]; print(f'{k:28s} n {s["n"]:4d} mean {s["mean_rs"]:+6.0f} {s["net_pct_mo"]:+6.2f} %/mo  worst night {s["worst_night_pct"]:+.2f} %')


if __name__ == "__main__":
    main()
