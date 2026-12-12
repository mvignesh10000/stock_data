#!/usr/bin/env python3
"""Round 2 spec research/hunt/specs/round2_priced_vs_realised.md: decide on each NIFTY expiry day, from past expiry days
only, whether option sellers or buyers have been paid, then sell the trend-protected spread or buy the trend option.

Measure (theory-fixed, nothing fitted): on an expiry day d, ratio(d) = |spot 15:15 - spot 09:20| / ATM straddle at 09:20.
For a fairly priced 0DTE straddle the expected ratio is 1 (straddle ~ E|S_T - K| at the money), so
RI(d) = mean ratio over the previous N expiry days (d excluded) < thr  -> moves have been smaller than priced: "rich" -> sell;
RI(d) >= thr -> moves have matched or beaten the price: "cheap" -> buy. thr 1.0 is the theory value; 0.9 / 1.1 are
robustness checks only. N in {4, 8, 13} expiry days (about 1, 2, 3 months).
Writes configs/hunt/round2_regime.jsonl (engine configs with allowed_dates) and results/hunt/round2_regime_days.json
(the per-day ratio and RI, for the report). Needs data/sim (research/sim/store.py, features.py).
Usage: python3 research/hunt/round2_regime.py
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
import lib

ROOT = os.path.join(HERE, "..", "..")
M920, M1515 = 4, 359  # close of the bar ending at 09:20 / 15:15, as opt_engine and features.py (M = 4)
SELL = [{"side": "sell", "opt": "T", "strike": {"mode": "atm"}}, {"side": "buy", "opt": "T", "strike": {"mode": "otm", "n": 2}}]
BUY = [{"side": "buy", "opt": "TC", "strike": {"mode": "atm"}, "sl": {"kind": "pct", "value": 50}}]


def expiry_ratios(days, f):
    out = []
    for d in sorted(days):
        r = f.get(d, {})
        if r.get("tdte") != 0 or not r.get("straddle"):
            continue
        sp = days[d]["spot"][:, 3]
        s0, s1 = float(sp[M920]), float(sp[M1515])
        if s0 == s0 and s1 == s1:  # not NaN
            out.append((d, abs(s1 - s0) / r["straddle"]))
    return out


def strat(name, legs, dates, overall_sl):
    s = {"kind": "algotest", "name": name, "entry_time": "12:30", "exit_time": "15:15", "no_reentry_after": "14:30", "dte": [0],
         "underlying": "cash", "square_off": "partial", "trail_to_breakeven": "none",
         "sizing": {"mode": "margin", "multiplier": 1, "capital": 100000, "util": 0.95, "max_multiplier": 1},
         "trend": {"from": "09:20", "min_pct": 0.3, "only": "both", "unit": "straddle"}, "legs": legs,
         "overall": {"sl_mtm": overall_sl}}
    if dates is not None:
        s["allowed_dates"] = sorted(dates)
    return {"id": name, "config": {"strategy": s, "exec": {"lot_size": 65}}}


def main():
    days, f = lib.load()
    xs = expiry_ratios(days, f)
    rows, cfgs = [], [strat("RG sell all", SELL, None, 2000), strat("RG buy all", BUY, None, 0)]
    for n in (4, 8, 13):
        for thr in (0.9, 1.0, 1.1):
            rich, cheap = [], []
            for i in range(n, len(xs)):
                ri = sum(v for _, v in xs[i - n:i]) / n
                (rich if ri < thr else cheap).append(xs[i][0])
                if thr == 1.0:
                    rows.append([xs[i][0], n, round(xs[i][1], 3), round(ri, 3)])
            cfgs += [strat(f"RG sell rich n{n} thr{thr}", SELL, rich, 2000), strat(f"RG buy cheap n{n} thr{thr}", BUY, cheap, 0),
                     strat(f"RG sell cheap n{n} thr{thr}", SELL, cheap, 2000), strat(f"RG buy rich n{n} thr{thr}", BUY, rich, 0)]
    p = os.path.join(ROOT, "configs/hunt/round2_regime.jsonl")
    with open(p, "w") as fo:
        fo.writelines(json.dumps(c) + "\n" for c in cfgs)
    os.makedirs(os.path.join(ROOT, "results/hunt"), exist_ok=True)
    json.dump({"cols": ["date", "n", "ratio", "RI_before"], "rows": rows,
               "mean_ratio": sum(v for _, v in xs) / max(len(xs), 1), "expiry_days": len(xs)},
              open(os.path.join(ROOT, "results/hunt/round2_regime_days.json"), "w"))
    print(p, len(cfgs), "configs;", len(xs), "expiry days; mean ratio", round(sum(v for _, v in xs) / max(len(xs), 1), 3))


if __name__ == "__main__":
    main()
