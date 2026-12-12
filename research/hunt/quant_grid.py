#!/usr/bin/env python3
"""Quant specs (research/hunt/specs/quant_*.md): opt_engine grids for expiry-day NIFTY and SENSEX trades sized for Rs 1 lakh.

Writes, with no data needed:
  configs/hunt/quant_trend_spread_{nifty,sensex}.jsonl   (quant_expiry_trend_spread.md, uses the engine's `trend` entry)
  configs/hunt/quant_put_skew_{nifty,sensex}.jsonl       (quant_expiry_put_skew.md)
Every config sizes on margin with capital Rs 1,00,000 (util 0.95, max 1 lot), so a day whose margin would exceed Rs 95k is skipped.
Usage: python3 research/hunt/quant_grid.py
"""
import json, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
IDX = {"nifty": {"lot": 65, "prem": 1.0}, "sensex": {"lot": 20, "prem": 3.3}}  # SENSEX premiums ~3.3x NIFTY points
SIZING = {"mode": "margin", "multiplier": 1, "capital": 100000, "util": 0.95, "max_multiplier": 1}


def wrap(name, ix, strat):
    base = {"kind": "algotest", "name": name, "exit_time": "15:15", "no_reentry_after": "14:30", "dte": [0],
            "underlying": "cash", "square_off": "partial", "trail_to_breakeven": "none", "sizing": SIZING}
    return {"id": name, "config": {"strategy": {**base, **strat}, "exec": {"lot_size": IDX[ix]["lot"]}}}


def trend_spread(ix):
    out = []
    structs = {
        "cs1": [{"side": "sell", "opt": "T", "strike": {"mode": "atm"}}, {"side": "buy", "opt": "T", "strike": {"mode": "otm", "n": 1}}],
        "cs2": [{"side": "sell", "opt": "T", "strike": {"mode": "atm"}}, {"side": "buy", "opt": "T", "strike": {"mode": "otm", "n": 2}}],
        "csitm": [{"side": "sell", "opt": "T", "strike": {"mode": "itm", "n": 1}}, {"side": "buy", "opt": "T", "strike": {"mode": "atm"}}],
        "long": [{"side": "buy", "opt": "TC", "strike": {"mode": "atm"}, "sl": {"kind": "pct", "value": 40}}],
    }
    for t in ("10:30", "11:30", "12:30", "13:30"):
        for thr in (0.2, 0.3, 0.5):
            for st, legs in structs.items():
                name = f"QT {ix} {st} t{t.replace(':', '')} r{thr}"
                strat = {"entry_time": t, "trend": {"from": "09:20", "min_pct": thr, "only": "both"}, "legs": legs,
                         "overall": {"sl_mtm": 0 if st == "long" else 2000}}
                out.append(wrap(name, ix, strat))
    return out


def put_skew(ix):
    k = IDX[ix]["prem"]
    out = []
    for opt in ("PE", "CE"):  # CE = control: same rule on the call wing measures the skew
        for t in ("09:20", "10:30"):
            for sp in (6, 10, 15):
                for wp in (2, 4):
                    for sl in (1500, 2500):
                        name = f"QS {ix} {opt} t{t.replace(':', '')} s{sp} w{wp} sl{sl}"
                        legs = [{"side": "sell", "opt": opt, "strike": {"mode": "closest_premium", "value": round(sp * k, 1)}},
                                {"side": "buy", "opt": opt, "strike": {"mode": "closest_premium", "value": round(wp * k, 1)}}]
                        out.append(wrap(name, ix, {"entry_time": t, "legs": legs, "overall": {"sl_mtm": sl}}))
    return out


def main():
    d = os.path.join(ROOT, "configs/hunt")
    os.makedirs(d, exist_ok=True)
    for fam, fn in (("trend_spread", trend_spread), ("put_skew", put_skew)):
        for ix in IDX:
            rows = fn(ix)
            p = os.path.join(d, f"quant_{fam}_{ix}.jsonl")
            with open(p, "w") as f:
                f.writelines(json.dumps(r) + "\n" for r in rows)
            print(p, len(rows))


if __name__ == "__main__":
    main()
