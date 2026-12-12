#!/usr/bin/env python3
"""Round 2 spec research/hunt/specs/round2_trend_buy_norm.md: engine grid, no data needed.

Expiry-day (dte 0) and day-before-expiry (dte 1) trend option BUY on NIFTY and SENSEX, entry threshold in units of the
09:20 ATM straddle (engine trend.unit "straddle"). Premium-only margin, 1 lot, so the Rs 1 lakh margin limit never binds.
Writes configs/hunt/round2_trend_buy_{nifty,sensex}.jsonl (144 configs).
Usage: python3 research/hunt/round2_grid.py
"""
import json, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
LOT = {"nifty": 65, "sensex": 20}


def configs(ix):
    out = []
    for dte in (0, 1):
        for t in ("11:30", "12:30", "13:30"):
            for z in (0.3, 0.5, 0.7):
                for strike in ("atm", "itm1"):
                    for sl in (35, 60):
                        name = f"R2B {ix} d{dte} t{t.replace(':', '')} z{z} {strike} sl{sl}"
                        k = {"mode": "atm"} if strike == "atm" else {"mode": "itm", "n": 1}
                        strat = {"kind": "algotest", "name": name, "entry_time": t, "exit_time": "15:15" if dte == 0 else "15:20",
                                 "no_reentry_after": "14:30", "dte": [dte], "underlying": "cash", "square_off": "partial",
                                 "trail_to_breakeven": "none", "sizing": {"mode": "fixed", "multiplier": 1},
                                 "trend": {"from": "09:20", "min_pct": z, "only": "both", "unit": "straddle"},
                                 "legs": [{"side": "buy", "opt": "TC", "strike": k, "sl": {"kind": "pct", "value": sl}}]}
                        out.append({"id": name, "config": {"strategy": strat, "exec": {"lot_size": LOT[ix]}}})
    return out


def main():
    for ix in LOT:
        p = os.path.join(ROOT, "configs/hunt", f"round2_trend_buy_{ix}.jsonl")
        rows = configs(ix)
        with open(p, "w") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        print(p, len(rows))


if __name__ == "__main__":
    main()
