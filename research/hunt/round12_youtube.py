#!/usr/bin/env python3
"""Round 12: improved versions of the round 11 YouTube setups (specs research/hunt/specs/round12_youtube_*.md). Gross mid prices.

  python3 research/hunt/round12_youtube.py orb|levels|hero      -> results/hunt/round12_youtube_<name>.json
Same gates and IS/OOS split as round 11 (IS 2021-11..2024-12, OOS 2025-01 on). 12 cells in the round, so a "clean" pass needs IS t >= 2.64.
Helpers come from round11_youtube.py; the base cases are re-run here and must equal the round 11 numbers.
"""
import json, math, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from round11_youtube import ROOT, IS_LO, SPLIT, opt, friction, split, tstat, zprop, summ  # noqa: E402

T_CLEAN = 2.64


def welch(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    a, b = a[~np.isnan(a)], b[~np.isnan(b)]
    if len(a) < 5 or len(b) < 5:
        return None
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return round(float((a.mean() - b.mean()) / se), 2) if se else None


def dump(name, out):
    json.dump(out, open(os.path.join(ROOT, f"results/hunt/round12_youtube_{name}.json"), "w"), indent=1)


# ------------------------------------------------------------------ ORB
def cmd_orb():
    import store
    days = store.load()
    ks_all = sorted(days)
    first_rng, prev_close, rows = {}, None, []
    for d in ks_all:
        day = days[d]
        sp = day["spot"]
        if np.isnan(sp[0, 0]) or np.all(np.isnan(sp[0:5, 1])):
            continue
        rng_hi, rng_lo = float(np.nanmax(sp[0:5, 1])), float(np.nanmin(sp[0:5, 2]))
        rng_bps = (rng_hi - rng_lo) / float(sp[4, 3]) * 1e4
        hist = [first_rng[x] for x in sorted(first_rng)[-20:]]
        med20 = float(np.median(hist)) if len(hist) == 20 else None
        gap = None if prev_close is None else float(sp[0, 0]) - prev_close
        first_rng[d] = rng_bps
        valid = sp[~np.isnan(sp[:, 3]), 3]
        prev_close = float(valid[-1]) if len(valid) else prev_close
        if d < IS_LO:
            continue
        cl = {j: float(sp[5 * j + 4, 3]) for j in range(1, 55)}
        brk = next(((j, 1 if cl[j] > rng_hi else -1) for j in range(1, 55) if cl[j] > rng_hi or cl[j] < rng_lo), None)
        if brk is None or brk[0] > 50:
            continue
        j0, dr = brk
        mc = 5 * j0 + 4
        entry = float(sp[mc + 1, 0])
        move = lambda m_end: dr * (float(sp[m_end, 3]) / entry - 1) * 1e4  # noqa: E731
        row = dict(date=d, plain=move(359), plain1230=move(194), narrow=bool(med20 is not None and rng_bps < med20),
                   gap_aligned=bool(gap is not None and gap != 0 and (gap > 0) == (dr > 0)), inst={})
        es = sorted(e for e in day["chains"] if e >= d)
        if es:
            ch = day["chains"][es[0]]
            kc = int(round(float(sp[4, 3]) / 50) * 50)
            kcall, kput = kc - 150, kc + 150
            call, put = opt(ch, kcall, "CE", "c"), opt(ch, kput, "PE", "c")
            callh, calll = opt(ch, kcall, "CE", "h"), opt(ch, kcall, "CE", "l")
            puth, putl = opt(ch, kput, "PE", "h"), opt(ch, kput, "PE", "l")
            if call is not None and put is not None:
                watch, wh, wl = (put, puth, putl) if dr > 0 else (call, callh, calll)
                for ref in ("r1", "r2"):
                    line = (float(np.min(wl[0:5])) if dr > 0 else float(np.max(wh[0:5]))) if ref == "r1" else float(watch[4])
                    row["inst"][ref] = bool(float(watch[mc]) < 0.95 * line)
        rows.append(row)

    def stat(sel, key):
        return {h: tstat([r[key] for r in split(sel)[h]]) for h in ("is", "oos")}

    base = {"15:15": stat(rows, "plain"), "12:30": stat(rows, "plain1230")}
    cells = {
        "o1a instant confirm r1": ([r for r in rows if r["inst"].get("r1")], "plain", "15:15"),
        "o1b instant confirm r2": ([r for r in rows if r["inst"].get("r2")], "plain", "15:15"),
        "o2 gap aligned": ([r for r in rows if r["gap_aligned"]], "plain", "15:15"),
        "o3 narrow range": ([r for r in rows if r["narrow"]], "plain", "15:15"),
        "o4 exit 12:30": (rows, "plain1230", "12:30"),
    }
    res = {}
    for nm, (sel, key, hz) in cells.items():
        cell = stat(sel, key)
        is_sel = split(sel)["is"]
        is_all = split(rows)["is"]
        w = welch([r[key] for r in is_sel], [r[key] for r in is_all])
        diff = (cell["is"]["mean"] - base[hz]["is"]["mean"]) if cell["is"]["mean"] is not None else None
        g1 = bool(cell["is"]["mean"] is not None and cell["is"]["mean"] >= 15 and (cell["is"]["t"] or 0) >= 2)
        g2 = bool(diff is not None and diff >= 5 and (w or 0) >= 1.5)
        g3 = bool((cell["oos"]["mean"] or -1) > 0)
        res[nm] = dict(cell=cell, plain_all_days_same_horizon=base[hz], diff_vs_all_days_bps=None if diff is None else round(diff, 2),
                       welch_t=w, gate1=g1, gate2=g2, gate3=g3, passed=g1 and g2 and g3,
                       clean=bool(g1 and g2 and g3 and (cell["is"]["t"] or 0) >= T_CLEAN))
    out = {"break_days": len(rows), "plain_all_days": base, "cells": res, "any_pass": any(c["passed"] for c in res.values())}
    dump("orb", out)
    print(json.dumps(out, indent=1))


# ------------------------------------------------------------------ levels
def levels_variant(days, side_mode, exit_mode, last_entry, shift):
    """Round 11 premium-level trade loop with three switches. side_mode premium|spot, exit_mode level|close, last_entry minute."""
    out = []
    for d in sorted(days):
        day = days[d]
        es = sorted(e for e in day["chains"] if e >= d)
        if not es or d < IS_LO or np.isnan(day["spot"][0, 0]):
            continue
        ch = day["chains"][es[0]]
        sp = day["spot"]
        k = int(round(sp[0, 0] / 50) * 50)
        ce, pe, ceo, peo = opt(ch, k, "CE", "c"), opt(ch, k, "PE", "c"), opt(ch, k, "CE", "o"), opt(ch, k, "PE", "o")
        if ce is None or pe is None or np.isnan(ce[14]) or np.isnan(pe[14]):
            continue
        K = (ce[4] + pe[4]) / 2
        if side_mode == "premium":
            above = [o for o, v in (("CE", ce[14]), ("PE", pe[14])) if v / K > 1]
            if not above:
                continue
            o = above[0] if len(above) == 1 else max(above, key=lambda x: (ce if x == "CE" else pe)[14])
        else:
            if sp[14, 3] == sp[0, 0] or np.isnan(sp[14, 3]):
                continue
            o = "CE" if sp[14, 3] > sp[0, 0] else "PE"
        c, op = (ce, ceo) if o == "CE" else (pe, peo)
        hi, lo = opt(ch, k, o, "h"), opt(ch, k, o, "l")
        s = 0.45 * K
        half = s / 2
        off = s / 4 if shift else 0.0
        buf, n_tr, m = 4.0, 0, 20
        while m < min(345, last_entry) and n_tr < 3:
            if (m - 4) % 5 == 0:
                x, xp = c[m], c[m - 5]
                g = K + off + (math.floor((xp - K - off) / half) + 1) * half
                if x > g + buf:
                    me = m + 1
                    entry = float(op[me])
                    if np.isnan(entry) or entry <= 0:
                        m += 1
                        continue
                    stop = entry - max(entry - float(np.min(lo[m - 4:m + 1])), 22.0)
                    tgt = K + off + (math.floor((entry - K - off) / half) + 1) * half
                    if tgt - entry < 10:
                        tgt += half
                    ex, why, mx = float(c[359]), "time", 359
                    for t in range(me + 1, 360):
                        if lo[t] <= stop:
                            ex, why, mx = min(stop, float(op[t])), "stop", t
                            break
                        if exit_mode == "level" and hi[t] >= tgt:
                            ex, why, mx = tgt, "target", t
                            break
                    pts = ex - entry
                    if exit_mode == "close" and why == "time" and pts > 0:
                        why = "target"  # hit = a winning trade when there is no level target
                    out.append(dict(date=d, side=o, entry=entry, pts=pts, why=why, fr=friction(entry)))
                    n_tr += 1
                    m = mx
            m += 1
    return out


def index_levels(days, shift):
    """l2: spot grid K = 09:15 open, s = 0.25 x the 09:20 ATM straddle; 5-minute close through the next level, target +s, stop -s; points of index."""
    out = []
    for d in sorted(days):
        day = days[d]
        es = sorted(e for e in day["chains"] if e >= d)
        if not es or d < IS_LO or np.isnan(day["spot"][0, 0]):
            continue
        ch = day["chains"][es[0]]
        sp = day["spot"]
        k = int(round(sp[0, 0] / 50) * 50)
        ce, pe = opt(ch, k, "CE", "c"), opt(ch, k, "PE", "c")
        if ce is None or pe is None or np.isnan(ce[4]) or np.isnan(pe[4]):
            continue
        K = float(sp[0, 0])
        s = 0.25 * float(ce[4] + pe[4])
        off = s / 2 if shift else 0.0
        n_tr, m = 0, 20
        while m < 345 and n_tr < 3:
            if (m - 4) % 5 == 0:
                x, xp = float(sp[m, 3]), float(sp[m - 5, 3])
                if math.isnan(x) or math.isnan(xp):
                    m += 1
                    continue
                up = math.floor((xp - K - off) / s) + 1
                g_up = K + off + up * s
                g_dn = K + off + (math.ceil((xp - K - off) / s) - 1) * s
                dr = 1 if x > g_up else -1 if x < g_dn else 0
                if dr:
                    lvl = g_up if dr > 0 else g_dn
                    me = m + 1
                    entry = float(sp[me, 0])
                    tgt, stp = (lvl + s, lvl - s) if dr > 0 else (lvl - s, lvl + s)
                    ex, why, mx = float(sp[359, 3]), "time", 359
                    for t in range(me + 1, 360):
                        hi_, lo_ = float(sp[t, 1]), float(sp[t, 2])
                        if (dr > 0 and lo_ <= stp) or (dr < 0 and hi_ >= stp):
                            ex, why, mx = stp, "stop", t
                            break
                        if (dr > 0 and hi_ >= tgt) or (dr < 0 and lo_ <= tgt):
                            ex, why, mx = tgt, "target", t
                            break
                    ok = opt(ch, int(round(entry / 50) * 50), "CE" if dr > 0 else "PE", "o")
                    p = float(ok[me]) if ok is not None else float("nan")
                    if not np.isnan(p) and p > 0:
                        out.append(dict(date=d, entry=entry, pts=dr * (ex - entry), why=why, fr=friction(p) / 0.5))
                        n_tr += 1
                    m = mx
            m += 1
    return out


def levels_gates(real, plc):
    r_is, p_is = [r["why"] == "target" for r in split(real)["is"]], [r["why"] == "target" for r in split(plc)["is"]]
    r_oos, p_oos = [r["why"] == "target" for r in split(real)["oos"]], [r["why"] == "target" for r in split(plc)["oos"]]
    sr = summ(real)
    g1 = dict(is_real=round(float(np.mean(r_is)), 3), is_placebo=round(float(np.mean(p_is)), 3), diff_points=round(100 * float(np.mean(r_is) - np.mean(p_is)), 1),
              z=zprop(r_is, p_is), oos_real=round(float(np.mean(r_oos)), 3), oos_placebo=round(float(np.mean(p_oos)), 3))
    g1["pass"] = bool(g1["diff_points"] >= 5 and (g1["z"] or 0) >= 2 and g1["oos_real"] > g1["oos_placebo"])
    gi, go = sr["is"]["gross"], sr["oos"]["gross"]
    g2 = dict(is_=gi, oos_=go, friction=sr["is"]["friction_mean"])
    g2["pass"] = bool(gi["mean"] is not None and gi["mean"] >= sr["is"]["friction_mean"] and (gi["t"] or 0) >= 2 and (go["mean"] or -1) > 0)
    return dict(summary=sr, gate1_hit_vs_placebo=g1, gate2_expectancy=g2, passed=bool(g1["pass"] and g2["pass"]),
                clean=bool(g1["pass"] and g2["pass"] and (gi["t"] or 0) >= T_CLEAN))


def cmd_levels():
    import store
    days = store.load()
    base = levels_variant(days, "premium", "level", 345, False)
    bs = summ(base)
    print("base check (round 11: IS 1367 trades, gross -0.65, OOS 915, -0.43):", bs["is"]["trades"], bs["is"]["gross"], bs["oos"]["trades"], bs["oos"]["gross"])
    cells = {
        "l1 side by spot direction": (levels_variant(days, "spot", "level", 345, False), levels_variant(days, "spot", "level", 345, True)),
        "l2 index grid, 0.25 x straddle": (index_levels(days, False), index_levels(days, True)),
        "l3 l1 held to 15:15": (levels_variant(days, "spot", "close", 345, False), levels_variant(days, "spot", "close", 345, True)),
        "l4 l1 morning entries only": (levels_variant(days, "spot", "level", 135, False), levels_variant(days, "spot", "level", 135, True)),
    }
    out = {"base_check": bs, "cells": {nm: levels_gates(r, p) for nm, (r, p) in cells.items()}}
    out["any_pass"] = any(c["passed"] for c in out["cells"].values())
    dump("levels", out)
    print(json.dumps(out, indent=1))


# ------------------------------------------------------------------ hero
def cmd_hero():
    import store
    days = store.load()
    trades = {"base e1 stop50": [], "h1 realised vs implied": [], "h2 start 14:30": [], "h3 trail 50%": []}
    ratios = []
    for d in sorted(days):
        day = days[d]
        if min(day["chains"]) != d:
            continue
        ch, sp = day["chains"][d], day["spot"]

        def prep(m0):
            k = int(round(sp[m0, 0] / 50) * 50)
            a = {o: {key: opt(ch, k, o, key) for key in ("o", "h", "l", "c")} for o in ("CE", "PE")}
            if any(v is None for o in a.values() for v in o.values()) or np.isnan(a["CE"]["o"][m0]) or np.isnan(a["PE"]["o"][m0]):
                return None
            return a, {o: float(a[o]["o"][m0]) for o in a}

        pr = prep(285)
        if pr is None:
            continue
        a, p0 = pr
        strad = p0["CE"] + p0["PE"]
        R = float(np.nanmax(sp[0:285, 1]) - np.nanmin(sp[0:285, 2])) / strad
        enough = len(ratios) >= 20
        take_h1 = bool(enough and R >= float(np.median(ratios)))
        ratios.append(R)
        if d < IS_LO:
            continue

        def fire(a, p0, m_start, m_end, E_mult=1.25):
            E = {o: E_mult * p0[o] for o in a}
            for m in range(m_start, m_end):
                for o in ("CE", "PE"):
                    if a[o]["c"][m] > E[o] + 4.0:
                        return o, m, E
            return None

        f = fire(a, p0, 285, 331)
        if f and f[1] + 1 <= 340:
            o, m0, E = f
            ep = float(a[o]["o"][m0 + 1])
            if not np.isnan(ep) and ep > 0:
                T = 2 * E[o]
                ex, why = float(a[o]["c"][354]), "time"
                for t in range(m0 + 2, 355):
                    if a[o]["l"][t] <= 0.5 * E[o]:
                        ex, why = min(0.5 * E[o], float(a[o]["o"][t])), "stop"
                        break
                    if a[o]["h"][t] >= T - 4.0:
                        ex, why = T - 4.0, "target"
                        break
                tr = dict(date=d, entry=ep, pts=ex - ep, why=why, fr=friction(ep), loss_pct=65 * (ex - ep) / 1000)
                trades["base e1 stop50"].append(tr)
                if take_h1:
                    trades["h1 realised vs implied"].append(tr)
                # h3: same entry, 50 % trail from the peak premium (floor 0.5 E), no target
                peak, ex3, why3 = ep, float(a[o]["c"][354]), "time"
                for t in range(m0 + 2, 355):
                    stp = max(0.5 * E[o], 0.5 * peak)
                    if a[o]["l"][t] <= stp:
                        ex3, why3 = min(stp, float(a[o]["o"][t])), "stop"
                        break
                    peak = max(peak, float(a[o]["h"][t]))
                if why3 == "time" and ex3 > ep:
                    why3 = "target"  # label only: a winner held to the close
                trades["h3 trail 50%"].append(dict(date=d, entry=ep, pts=ex3 - ep, why=why3, fr=friction(ep), loss_pct=65 * (ex3 - ep) / 1000))
        pr2 = prep(315)
        if pr2 is not None:
            a2, p2 = pr2
            f2 = fire(a2, p2, 315, 336)
            if f2 and f2[1] + 1 <= 340:
                o, m0, E = f2
                ep = float(a2[o]["o"][m0 + 1])
                if not np.isnan(ep) and ep > 0:
                    T = 2 * E[o]
                    ex, why = float(a2[o]["c"][354]), "time"
                    for t in range(m0 + 2, 355):
                        if a2[o]["l"][t] <= 0.5 * E[o]:
                            ex, why = min(0.5 * E[o], float(a2[o]["o"][t])), "stop"
                            break
                        if a2[o]["h"][t] >= T - 4.0:
                            ex, why = T - 4.0, "target"
                            break
                    trades["h2 start 14:30"].append(dict(date=d, entry=ep, pts=ex - ep, why=why, fr=friction(ep), loss_pct=65 * (ex - ep) / 1000))
    out = {"cells": {}}
    for nm, tr in trades.items():
        sm = summ(tr)
        for h in ("is", "oos"):
            rows = split(tr)[h]
            if rows and sm[h]:
                sm[h]["worst_trade_pct_of_1L"] = round(float(min(r["loss_pct"] for r in rows)), 2)
        g = sm["is"]
        passed = bool(g and g["gross"]["mean"] is not None and g["gross"]["mean"] >= g["friction_mean"] and (g["gross"]["t"] or 0) >= 2
                      and sm["oos"] and (sm["oos"]["gross"]["mean"] or -1) > 0)
        sm["passed"] = passed
        sm["clean"] = bool(passed and (g["gross"]["t"] or 0) >= T_CLEAN)
        out["cells"][nm] = sm
    out["any_pass_variant"] = any(out["cells"][k]["passed"] for k in out["cells"] if not k.startswith("base"))
    dump("hero", out)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    fn = {"orb": cmd_orb, "levels": cmd_levels, "hero": cmd_hero}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if fn is None:
        sys.exit(__doc__)
    fn()
