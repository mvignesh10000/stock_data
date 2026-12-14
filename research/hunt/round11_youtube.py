#!/usr/bin/env python3
"""Round 11 Part A gates for the math_trade_hub specs (research/hunt/specs/round11_youtube_*.md). Gross mid prices, no costs.

  python3 research/hunt/round11_youtube.py levels|orb|hero      -> results/hunt/round11_youtube_<name>.json
Data: the sim store (data/sim; NIFTY options 1-minute, 2021-11..2026-11). m = minutes since 09:15; a 5-minute bar j closes at
m = 5j + 4. Only Part A is implemented: no spec's gate passed, so Part B (options with costs) was not needed.
"""
import json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "sim"))
ROOT = os.path.join(HERE, "..", "..")
SPLIT = 20250101
LOT = 65
IS_LO = 20211101
SHOW = None


def tstat(x):
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    if len(x) < 5 or x.std(ddof=1) == 0:
        return dict(n=int(len(x)), mean=None, t=None)
    return dict(n=int(len(x)), mean=round(float(x.mean()), 3), t=round(float(x.mean() / x.std(ddof=1) * math.sqrt(len(x))), 2))


def opt(ch, strike, o, key):
    ks = ch["strikes"]
    i = np.searchsorted(ks, strike)
    if i >= len(ks) or ks[i] != strike:
        return None
    a = ch[key][0 if o == "CE" else 1, i].astype(float).copy()
    for j in range(1, 375):
        if np.isnan(a[j]):
            a[j] = a[j - 1]
    return a


def friction(p):
    return 2 * (2 * max(0.005 * p, 0.10)) + 40 / LOT


def split(rows, key="date"):
    return {"is": [r for r in rows if IS_LO <= r[key] < SPLIT], "oos": [r for r in rows if r[key] >= SPLIT]}


def zprop(a, b):
    if len(a) < 5 or len(b) < 5:
        return None
    p1, p2, p = np.mean(a), np.mean(b), np.mean(list(a) + list(b))
    se = math.sqrt(p * (1 - p) * (1 / len(a) + 1 / len(b)))
    return round(float((p1 - p2) / se), 2) if se else None


# ---------------------------------------------------------------- math levels
def levels_trades(days, keymode, cstep, shift, side_rule="above"):
    out = []
    for d in sorted(days):
        day = days[d]
        es = sorted(e for e in day["chains"] if e >= d)
        if not es or d < IS_LO:
            continue
        ch = day["chains"][es[0]]
        if np.isnan(day["spot"][0, 0]):
            continue
        k = int(round(day["spot"][0, 0] / 50) * 50)
        ce, pe = opt(ch, k, "CE", "c"), opt(ch, k, "PE", "c")
        ceo, peo = opt(ch, k, "CE", "o"), opt(ch, k, "PE", "o")
        if ce is None or pe is None or np.isnan(ce[14]) or np.isnan(pe[14]):
            continue
        K = {"CE": (ce[4] + pe[4]) / 2, "PE": (ce[4] + pe[4]) / 2} if keymode == "avg" else {"CE": ceo[0], "PE": peo[0]}
        rel = {"CE": ce[14] / K["CE"], "PE": pe[14] / K["PE"]}
        above = [o for o in ("CE", "PE") if rel[o] > 1]
        if side_rule == "above":
            if not above:
                continue
            o = above[0] if len(above) == 1 else max(above, key=lambda x: rel[x])
        else:  # the side below its key level (control), only when exactly one is above
            if len(above) != 1:
                continue
            o = "PE" if above[0] == "CE" else "CE"
        c, op = (ce, ceo)[0] if o == "CE" else pe, ceo if o == "CE" else peo
        hi, lo = opt(ch, k, o, "h"), opt(ch, k, o, "l")
        Kv, s = K[o], cstep * K[o]
        half = s / 2
        off = s / 4 if shift else 0.0
        buf, n_tr, m = 4.0, 0, 20
        while m < 345 and n_tr < 3:
            if (m - 4) % 5 == 0:  # 5-minute bar close
                x, xp = c[m], c[m - 5]
                g = Kv + off + (math.floor((xp - Kv - off) / half) + 1) * half
                if x > g + buf:
                    me = m + 1
                    entry = float(op[me])
                    if np.isnan(entry) or entry <= 0:
                        m += 1
                        continue
                    low_c = float(np.min(lo[m - 4:m + 1]))
                    stop = entry - max(entry - low_c, 22.0)
                    tgt = Kv + off + (math.floor((entry - Kv - off) / half) + 1) * half
                    if tgt - entry < 10:
                        tgt += half
                    ex, why, mx = float(c[359]), "time", 359
                    for t in range(me + 1, 360):
                        if lo[t] <= stop:
                            ex, why, mx = min(stop, float(op[t])), "stop", t
                            break
                        if hi[t] >= tgt:
                            ex, why, mx = tgt, "target", t
                            break
                    out.append(dict(date=d, side=o, entry=entry, pts=ex - entry, why=why, fr=friction(entry)))
                    n_tr += 1
                    m = mx
            m += 1
    return out


def summ(tr):
    sp = split(tr)
    res = {}
    for h, rows in sp.items():
        if not rows:
            res[h] = None
            continue
        pts = [r["pts"] for r in rows]
        res[h] = dict(trades=len(rows), hit_target=round(float(np.mean([r["why"] == "target" for r in rows])), 3),
                      stop_share=round(float(np.mean([r["why"] == "stop" for r in rows])), 3),
                      decided_hit=round(float(np.mean([r["why"] == "target" for r in rows if r["why"] != "time"] or [0])), 3),
                      gross=tstat(pts), friction_mean=round(float(np.mean([r["fr"] for r in rows])), 2))
    return res


def cmd_levels():
    import store
    days = store.load()
    cells = {}
    allt = {}
    for keymode in ("avg", "own"):
        for c in (0.30, 0.45):
            real = levels_trades(days, keymode, c, False)
            plc = levels_trades(days, keymode, c, True)
            nm = f"K={keymode} step={c}K"
            cells[nm] = {"real": summ(real), "placebo": summ(plc)}
            allt[nm] = (real, plc)
    wrong = levels_trades(days, "avg", 0.45, False, side_rule="below")
    cells["K=avg step=0.45K wrong side"] = {"real": summ(wrong)}
    real, plc = allt["K=avg step=0.45K"]
    r_is = [r["why"] == "target" for r in split(real)["is"]]
    p_is = [r["why"] == "target" for r in split(plc)["is"]]
    r_oos = [r["why"] == "target" for r in split(real)["oos"]]
    p_oos = [r["why"] == "target" for r in split(plc)["oos"]]
    g1 = dict(is_real=round(float(np.mean(r_is)), 3), is_placebo=round(float(np.mean(p_is)), 3),
              diff_points=round(100 * float(np.mean(r_is) - np.mean(p_is)), 1), z=zprop(r_is, p_is),
              oos_real=round(float(np.mean(r_oos)), 3), oos_placebo=round(float(np.mean(p_oos)), 3))
    g1["pass"] = bool(g1["diff_points"] >= 5 and (g1["z"] or 0) >= 2 and g1["oos_real"] > g1["oos_placebo"])
    s = cells["K=avg step=0.45K"]["real"]
    g2 = dict(is_=s["is"]["gross"], friction=s["is"]["friction_mean"], oos_=s["oos"]["gross"])
    g2["pass"] = bool(s["is"]["gross"]["mean"] is not None and s["is"]["gross"]["mean"] >= s["is"]["friction_mean"]
                      and (s["is"]["gross"]["t"] or 0) >= 2 and (s["oos"]["gross"]["mean"] or -1) > 0)
    out = {"cells": cells, "gate1_hit_vs_placebo": g1, "gate2_expectancy": g2, "gate": {"pass": bool(g1["pass"] and g2["pass"])}}
    json.dump(out, open(os.path.join(ROOT, "results/hunt/round11_youtube_levels.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------- 5-minute ORB with opposite-option confirmation
def cmd_orb():
    import store
    days = store.load()
    ks_all = sorted(days)
    rows = []
    for d in ks_all:
        if d < IS_LO:
            continue
        day = days[d]
        es = sorted(e for e in day["chains"] if e >= d)
        if not es:
            continue
        ch = day["chains"][es[0]]
        tdte = sum(1 for x in ks_all if d < x <= es[0])
        sp = day["spot"]
        rng_hi, rng_lo = float(np.nanmax(sp[0:5, 1])), float(np.nanmin(sp[0:5, 2]))
        cl = {j: float(sp[5 * j + 4, 3]) for j in range(1, 55)}
        brk = next(((j, 1 if cl[j] > rng_hi else -1) for j in range(1, 55) if cl[j] > rng_hi or cl[j] < rng_lo), None)
        if brk is None or brk[0] > 50:
            continue
        j0, dr = brk
        mc = 5 * j0 + 4
        s_end = float(sp[359, 3])
        plain = dr * (s_end / float(sp[mc + 1, 0]) - 1) * 1e4
        row = dict(date=d, tdte=tdte, plain=plain, conf={})
        S5 = float(sp[4, 3])
        for tag, off in (("ITM150", 150), ("ATM", 0)):
            kc = int(round(S5 / 50) * 50)
            k_call, k_put = (kc - off, kc + off)
            call, put = opt(ch, k_call, "CE", "c"), opt(ch, k_put, "PE", "c")
            callo, callh, calll = opt(ch, k_call, "CE", "o"), opt(ch, k_call, "CE", "h"), opt(ch, k_call, "CE", "l")
            puto, puth, putl = opt(ch, k_put, "PE", "o"), opt(ch, k_put, "PE", "h"), opt(ch, k_put, "PE", "l")
            if call is None or put is None:
                continue
            # up break: watch the put, buy the call; down break: watch the call, buy the put
            watch, wh, wl, buy, buyo, buyh, buyl = ((put, puth, putl, call, callo, callh, calll) if dr > 0
                                                    else (call, callh, calll, put, puto, puth, putl))
            for ref in ("r1", "r2"):
                line = (float(np.min(wl[0:5])) if dr > 0 else float(np.max(wh[0:5]))) if ref == "r1" else float(watch[4])
                # r1 as the spec words it: the watched option's 09:15-09:20 low for an upside break, its high for a downside break
                state, minc, entry_m = 0, None, None
                for j in range(j0, 52):
                    c5 = float(watch[5 * j + 4])
                    if state == 0 and c5 < 0.95 * line:
                        state, minc = 1, c5
                    elif state == 1:
                        minc = min(minc, c5)
                        if float(np.max(wh[5 * j:5 * j + 5])) >= 0.98 * line and c5 < line:
                            state = 2
                    elif state == 2:
                        if c5 < minc:
                            entry_m = 5 * j + 5
                            break
                        minc = min(minc, c5)
                if entry_m is None or entry_m > 340:
                    continue
                move = dr * (s_end / float(sp[entry_m, 0]) - 1) * 1e4
                ep = float(buyo[entry_m])
                if np.isnan(ep) or ep <= 0:
                    continue
                risk = 0.25 * ep
                stop, tgt, ex, trail = ep - risk, ep + 2 * risk, float(buy[359]), None
                for t in range(entry_m + 1, 360):
                    if buyl[t] <= stop:
                        ex = min(stop, float(buyo[t]))
                        break
                    if buyh[t] >= tgt:
                        ex = tgt
                        break
                row["conf"][f"{tag} {ref}"] = dict(move=move, pts=ex - ep, entry=ep)
        rows.append(row)
    res = {}
    for key in sorted({k for r in rows for k in r["conf"]}):
        for sub, flt in (("all", lambda r: True), ("tdte0-1", lambda r: r["tdte"] <= 1)):
            sel = [r for r in rows if key in r["conf"] and flt(r)]
            cell = {}
            for h in ("is", "oos"):
                x = split(sel)[h]
                cell[h] = dict(signals=len(x), confirmed_move_bps=tstat([r["conf"][key]["move"] for r in x]),
                               plain_same_days_bps=tstat([r["plain"] for r in x]),
                               diff_bps=tstat([r["conf"][key]["move"] - r["plain"] for r in x]),
                               premium_pts_2R=tstat([r["conf"][key]["pts"] for r in x]))
            res[f"{key} {sub}"] = cell
    plain_all = {h: tstat([r["plain"] for r in split(rows)[h]]) for h in ("is", "oos")}
    main = [k for k in res if k.startswith("ITM150 r1")]
    gate = {}
    for k in main:
        i, o = res[k]["is"], res[k]["oos"]
        m, df = i["confirmed_move_bps"], i["diff_bps"]
        gate[k] = bool(m["mean"] is not None and m["mean"] >= 15 and (m["t"] or 0) >= 2 and df["mean"] is not None and df["mean"] >= 5
                       and (df["t"] or 0) >= 1.5 and (o["confirmed_move_bps"]["mean"] or -1) > 0)
    out = {"break_days": len(rows), "plain_orb_all_break_days_bps": plain_all, "cells": res, "gate": gate | {"pass": any(gate.values())}}
    json.dump(out, open(os.path.join(ROOT, "results/hunt/round11_youtube_orb.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "cells"}, indent=1))
    for k in main:
        print(k, json.dumps(res[k]))


# ---------------------------------------------------------------- expiry-day hero zero
def cmd_hero():
    import store
    days = store.load()
    trades = {f"{e}{st}": [] for e in ("e1", "e2", "e3") for st in ("", " stop50")}
    ctx = {}
    for d in sorted(days):
        if d < IS_LO:
            continue
        day = days[d]
        if min(day["chains"]) != d:
            continue
        ch = day["chains"][d]
        sp = day["spot"]
        k = int(round(sp[285, 0] / 50) * 50)
        a = {o: {key: opt(ch, k, o, key) for key in ("o", "h", "l", "c")} for o in ("CE", "PE")}
        if any(v is None for o in a.values() for v in o.values()) or np.isnan(a["CE"]["o"][285]) or np.isnan(a["PE"]["o"][285]):
            continue
        p0 = {o: float(a[o]["o"][285]) for o in a}
        strad = p0["CE"] + p0["PE"]
        ctx[d] = dict(date=d, move=abs(float(sp[354, 3]) / float(sp[285, 0]) - 1) * float(sp[285, 0]), straddle=strad)
        for e in ("e1", "e2", "e3"):
            E = {o: (1.25 * p0[o] if e == "e1" else 1.5 * p0[o] if e == "e2" else p0[o] + 0.5 * strad) for o in a}
            buf = 4.0
            fired = None
            for m in range(285, 331):
                for o in ("CE", "PE"):
                    if a[o]["c"][m] > E[o] + buf:
                        fired = (o, m)
                        break
                if fired:
                    break
            if not fired or fired[1] + 1 > 340:
                continue
            o, m0 = fired
            ep = float(a[o]["o"][m0 + 1])
            if np.isnan(ep) or ep <= 0:
                continue
            T = 2 * E[o]
            for st in ("", " stop50"):
                ex, why = float(a[o]["c"][354]), "time"
                for t in range(m0 + 2, 355):
                    if st and a[o]["l"][t] <= 0.5 * E[o]:
                        ex, why = min(0.5 * E[o], float(a[o]["o"][t])), "stop"
                        break
                    if a[o]["h"][t] >= T - buf:
                        ex, why = T - buf, "target"
                        break
                trades[e + st].append(dict(date=d, entry=ep, pts=ex - ep, why=why, fr=friction(ep), loss_pct=65 * (ex - ep) / 1000))
    out = {"expiry_days": len(ctx), "context_realised_vs_straddle_by_year": {}}
    for y in sorted({str(c["date"])[:4] for c in ctx.values()}):
        x = [c for c in ctx.values() if str(c["date"])[:4] == y]
        out["context_realised_vs_straddle_by_year"][y] = dict(days=len(x), mean_move=round(float(np.mean([c["move"] for c in x])), 1),
                                                              mean_straddle_14=round(float(np.mean([c["straddle"] for c in x])), 1))
    out["cells"] = {}
    for nm, tr in trades.items():
        sm = summ(tr)
        for h in ("is", "oos"):
            rows = split(tr)[h]
            if rows and sm[h]:
                sm[h]["share_stop_or_zero"] = round(float(np.mean([r["entry"] and r["pts"] <= -0.9 * r["entry"] for r in rows])), 3)
                sm[h]["worst_trade_pct_of_1L"] = round(float(min(r["loss_pct"] for r in rows)), 2)
        out["cells"][nm] = sm
    g = out["cells"]["e1"]
    out["gate"] = {"pass": bool(g["is"] and g["is"]["gross"]["mean"] is not None and g["is"]["gross"]["mean"] >= g["is"]["friction_mean"]
                                and (g["is"]["gross"]["t"] or 0) >= 2 and g["oos"] and (g["oos"]["gross"]["mean"] or -1) > 0)}
    json.dump(out, open(os.path.join(ROOT, "results/hunt/round11_youtube_hero.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    fn = {"levels": cmd_levels, "orb": cmd_orb, "hero": cmd_hero}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if fn is None:
        sys.exit(__doc__)
    fn()
