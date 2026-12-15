#!/usr/bin/env python3
"""Round 20 part C (spec section 3 and Amendment A): expiry-day 15:16 condor and unhedged variants, held to the official close, in % of the real expiry-day margin.
Usage: python3 research/hunt/r20_condor.py -> results/hunt/round20_condor.json. Needs data/official_nifty.csv (curl, Upstox v3 daily candles), r20_store.py build."""
import csv, datetime as dt, json, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r20_store, r20_overnight as ov

ROOT, LOT, E = ov.ROOT, 65, 361
MG0 = {k: v for k, v in ov.MJ["margins"].items() if k.startswith("expiry")}; MG0 = list(MG0.values())[0]
SPOT = ov.MJ["spot"]
CELLS = {"C1 condor1 (+-50 / wings +-150)": ([(50, 1, -1), (-50, 0, -1), (150, 1, 1), (-150, 0, 1)], "straddle + wings +-200"),
         "C2 naked strangle +-50": ([(50, 1, -1), (-50, 0, -1)], "naked strangle +-100"),
         "C3 naked straddle": ([(0, 1, -1), (0, 0, -1)], "naked straddle"),
         "C4 straddle + wings +-150": ([(0, 1, -1), (0, 0, -1), (150, 1, 1), (-150, 0, 1)], "straddle + wings +-200")}


def main():
    off = {}
    for r in csv.reader(open(f"{ROOT}/data/official_nifty.csv")):
        off[int(r[0].replace("-", ""))] = float(r[1])
    days = r20_store.load()
    exp_days = [d for d in sorted(days) if days[d].dte == 0 and d in off]
    out = {}
    for nm, (legs, mk) in CELLS.items():
        rows = []
        for d in exp_days:
            x = days[d]; K0 = int(round(x.so[E] / 50) * 50); ST = off[d]; ix = []; ok = True
            for o, cp, side in legs:
                si = (K0 + o - x.base) // 50
                if si < 0 or si >= x.O.shape[1] or np.isnan(x.O[E, si, cp]) or x.O[E, si, cp] <= 0:
                    ok = False; break
                ix.append((K0 + o, cp, side, float(x.O[E, si, cp])))
            if not ok:
                continue
            res = {}
            for v, sp in (("spec", 0.005), ("frictionless", 0.0)):
                pts = sold = bought = intr_long = 0.0
                for K, cp, side, pe in ix:
                    s_ = max(sp * pe, 0.10) if sp > 0 else 0.0
                    intr = max(ST - K, 0.0) if cp == 1 else max(K - ST, 0.0)
                    if side == -1:
                        pts += pe - s_ - intr; sold += pe
                    else:
                        pts += intr - (pe + s_); bought += pe; intr_long += intr
                brok = 20.0 * len(legs); exch = 0.000353 * (sold + bought) * LOT
                cost = brok + exch + 0.0015 * sold * LOT + 0.0015 * intr_long * LOT + 0.18 * (brok + exch) + 0.00003 * bought * LOT if v == "spec" else 0.0
                res[v] = pts * LOT - cost
            mg = MG0 if False else ov.MJ["margins"][[k for k in ov.MJ["margins"] if k.startswith("expiry")][0]][mk] * x.so[E] / SPOT
            rows.append((d, res["spec"], res["frictionless"], mg))
        per = {}
        for pn, lo in (("all", 0), ("pre_CAS", 0), ("post_CAS", 20260803)):
            hi = 20260802 if pn == "pre_CAS" else 99999999
            sel = [r for r in rows if lo <= r[0] <= hi]
            if not sel:
                continue
            v = np.array([r[1] for r in sel]); fl = np.array([r[2] for r in sel]); pct = np.array([r[1] / r[3] * 100 for r in sel])
            mo = ov.months_between(min(r[0] for r in sel), max(r[0] for r in sel)) if len(sel) > 1 else 1.0
            per[pn] = dict(n=len(sel), mean_rs=float(v.mean()), frictionless_rs=float(fl.mean()), win=float((v > 0).mean()), t=float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v)))) if len(v) > 2 and v.std() > 0 else None,
                           net_pct_mo=float(pct.sum() / mo), worst_rs=float(v.min()), worst_pct=float(pct.min()), mean_margin=float(np.mean([r[3] for r in sel])))
        out[nm] = per
        print(nm)
        for pn, s in per.items():
            print(f'   {pn:9s} n {s["n"]:4d} mean {s["mean_rs"]:+7.0f} (frictionless {s["frictionless_rs"]:+7.0f}) win {s["win"]:.2f} t {s["t"] if s["t"] is None else round(s["t"], 2)} net {s["net_pct_mo"]:+6.2f} %/mo of Rs {s["mean_margin"]:,.0f}  worst {s["worst_rs"]:+.0f} ({s["worst_pct"]:+.1f} %)')
    json.dump(out, open(f"{ROOT}/results/hunt/round20_condor.json", "w"), indent=1)


if __name__ == "__main__":
    main()
