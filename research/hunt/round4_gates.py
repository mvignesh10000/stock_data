#!/usr/bin/env python3
"""Round 4 specs round4_dealer_gamma.md and round4_term_slope.md: two NEW day gates (option-market positioning and the
implied-vol term structure) for one fixed trade, a non-expiry intraday NIFTY iron fly.

Per NIFTY day with tdte >= 1, using only data up to 09:20 (minute index 4, as features.py):
  gex  = sum_k G_k (OI_CE,k - OI_PE,k) / sum_k G_k (OI_CE,k + OI_PE,k), strikes within +/-5 % of spot, current expiry,
         G_k = Black-Scholes gamma at the strike's own implied vol (from the 09:20 close, r = 0). In [-1, 1]; sign convention of
         Baltussen et al. (dealers long calls / short puts sold to them) is an assumption, so the protocol fixes the side from IS.
  slope = iv_next / iv - 1 (features.py; next weekly vs current weekly ATM IV).
Outcome measures (index only, no costs, used only for the pre-check):
  ratio = |S 15:15 - S 09:20| / (straddle 09:20 x sqrt(355 / (371 + 375 tdte)))   realised vs implied intraday move
  cont  = sign(S12:30 - S09:20) x (S15:15 - S12:30) / S09:20 in bp                  intraday continuation
Tercile cut points from IS days only (date < 2025-01-01), frozen for OOS.
Writes results/hunt/round4_gates_precheck.json and configs/hunt/round4_gates.jsonl (fly on gated dates + controls).
Usage: python3 research/hunt/round4_gates.py    (needs data/sim)
"""
import json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
import lib

ROOT = os.path.join(HERE, "..", "..")
M920, M1230, M1515, SPLIT = 4, 194, 359, 20250101


def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, v, call):
    if v <= 0 or T <= 0:
        return max(S - K, 0) if call else max(K - S, 0)
    d1 = (math.log(S / K) + 0.5 * v * v * T) / (v * math.sqrt(T))
    d2 = d1 - v * math.sqrt(T)
    return S * ncdf(d1) - K * ncdf(d2) if call else K * ncdf(-d2) - S * ncdf(-d1)


def ivol(p, S, K, T, call):
    lo, hi = 1e-3, 5.0
    if not (bs(S, K, T, lo, call) < p < bs(S, K, T, hi, call)):
        return None
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if bs(S, K, T, mid, call) < p else (lo, mid)
    return 0.5 * (lo + hi)


def gamma(S, K, T, v):
    d1 = (math.log(S / K) + 0.5 * v * v * T) / (v * math.sqrt(T))
    return math.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi) / (S * v * math.sqrt(T))


def gex_of(day, e, tdte, S):
    ch = day["chains"].get(e)
    if ch is None:
        return None
    T = ((375 - M920 - 1) + tdte * 375) / (252 * 375)
    num = den = 0.0
    for i, K in enumerate(ch["strikes"]):
        K = float(K)
        if abs(K / S - 1) > 0.05:
            continue
        otm_call = K >= S  # IV from the OTM side (more liquid), applied to both OIs at the strike
        p = float(ch["c"][0 if otm_call else 1, i, M920])
        oc, op = float(ch["oi"][0, i, M920]), float(ch["oi"][1, i, M920])
        if not (p == p) or not (oc == oc) or not (op == op):
            continue
        v = ivol(p, S, K, T, otm_call)
        if v is None:
            continue
        g = gamma(S, K, T, v)
        num += g * (oc - op)
        den += g * (oc + op)
    return num / den if den > 0 else None


def fly(name, dates):
    s = {"kind": "algotest", "name": name, "entry_time": "09:30", "exit_time": "15:15", "no_reentry_after": "14:30", "dte": [1, 2, 3],
         "underlying": "cash", "square_off": "partial", "trail_to_breakeven": "none",
         "sizing": {"mode": "margin", "multiplier": 1, "capital": 100000, "util": 0.95, "max_multiplier": 1},
         "legs": [{"side": "sell", "opt": "CE", "strike": {"mode": "atm"}}, {"side": "sell", "opt": "PE", "strike": {"mode": "atm"}},
                  {"side": "buy", "opt": "CE", "strike": {"mode": "otm", "n": 3}}, {"side": "buy", "opt": "PE", "strike": {"mode": "otm", "n": 3}}],
         "overall": {"sl_mtm": 2000}}
    if dates is not None:
        s["allowed_dates"] = sorted(dates)
    return {"id": name, "config": {"strategy": s, "exec": {"lot_size": 65}}}


def terciles(rows, key):
    v = sorted(r[key] for r in rows if r["date"] < SPLIT and r.get(key) is not None)
    return v[len(v) // 3], v[2 * len(v) // 3]


def summary(rows, key, cuts):
    out = {}
    for half, lo, hi in (("is", 0, SPLIT), ("oos", SPLIT, 99999999)):
        for name, f in (("low", lambda x: x < cuts[0]), ("mid", lambda x: cuts[0] <= x < cuts[1]), ("high", lambda x: x >= cuts[1])):
            sel = [r for r in rows if lo <= r["date"] < hi and r.get(key) is not None and f(r[key])]
            c = np.array([r["cont"] for r in sel]) if sel else np.array([0.0])
            out[f"{half}_{name}"] = {"days": len(sel), "mean_ratio": round(float(np.mean([r["ratio"] for r in sel])), 3) if sel else None,
                                     "mean_cont_bp": round(float(c.mean()), 2), "t_cont": round(float(c.mean() / (c.std(ddof=1) + 1e-9) * math.sqrt(len(c))), 2)}
    return out


def main():
    days, f = lib.load()
    rows = []
    for d in sorted(days):
        r = f.get(d, {})
        if not r.get("tdte") or not r.get("straddle"):
            continue
        sp = days[d]["spot"][:, 3]
        s0, s1, s2 = (float(sp[i]) for i in (M920, M1230, M1515))
        if not (s0 == s0 and s1 == s1 and s2 == s2):
            continue
        imp = r["straddle"] * math.sqrt(355 / (371 + 375 * r["tdte"]))
        row = {"date": d, "tdte": r["tdte"], "ratio": abs(s2 - s0) / imp, "cont": math.copysign(1, s1 - s0) * (s2 - s1) / s0 * 1e4,
               "gex": gex_of(days[d], r["expiry"], r["tdte"], s0)}
        if r.get("iv") and r.get("iv_next"):
            row["slope"] = r["iv_next"] / r["iv"] - 1
        rows.append(row)
    pre, cfgs = {"days": len(rows)}, [fly("RX fly all", None)]
    for key in ("gex", "slope"):
        cuts = terciles(rows, key)
        pre[key] = {"is_cuts": [round(c, 4) for c in cuts], "terciles": summary(rows, key, cuts)}
        for name, fn in (("low", lambda x: x < cuts[0]), ("mid", lambda x: cuts[0] <= x < cuts[1]), ("high", lambda x: x >= cuts[1])):
            cfgs.append(fly(f"RX fly {key} {name}", [r["date"] for r in rows if r.get(key) is not None and fn(r[key])]))
    os.makedirs(os.path.join(ROOT, "results/hunt"), exist_ok=True)
    json.dump({"precheck": pre, "days": rows}, open(os.path.join(ROOT, "results/hunt/round4_gates_precheck.json"), "w"), indent=1)
    p = os.path.join(ROOT, "configs/hunt/round4_gates.jsonl")
    with open(p, "w") as fo:
        fo.writelines(json.dumps(c) + "\n" for c in cfgs)
    print(json.dumps(pre, indent=1))
    print(p, len(cfgs))


if __name__ == "__main__":
    main()
