#!/usr/bin/env python3
"""Round 3 spec research/hunt/specs/round3_trend_delta.md: engine grid, no data needed.

The round-2 NIFTY expiry-day trend signal is kept fixed (09:20 -> 12:30 move of >= 0.5 or 0.7 ATM straddles); only the
instrument (strike depth) and the exit change. Writes configs/hunt/round3_trend_delta_{nifty,sensex}.jsonl (64 configs each).
Usage: python3 research/hunt/round3_grid.py
"""
import json, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
IX = {"nifty": (65, 1.0), "sensex": (20, 3.3)}  # lot, point scale (SENSEX moves ~3.3x NIFTY points)


def configs(ix):
    lot, k = IX[ix]
    out = []
    for z in (0.5, 0.7):
        for depth in (0, 1, 2, 4):
            stops = [("pct", 35)] + [("pts", round(p * k)) for p in (20, 30, 40)]
            for kind, v in stops:
                for x in ("15:15", "15:25"):
                    name = f"R3D {ix} z{z} itm{depth} sl{kind}{v} x{x.replace(':', '')}"
                    strike = {"mode": "atm"} if depth == 0 else {"mode": "itm", "n": depth}
                    strat = {"kind": "algotest", "name": name, "entry_time": "12:30", "exit_time": x, "no_reentry_after": "14:30",
                             "dte": [0], "underlying": "cash", "square_off": "partial", "trail_to_breakeven": "none",
                             "sizing": {"mode": "fixed", "multiplier": 1},
                             "trend": {"from": "09:20", "min_pct": z, "only": "both", "unit": "straddle"},
                             "legs": [{"side": "buy", "opt": "TC", "strike": strike, "sl": {"kind": kind, "value": v}}]}
                    out.append({"id": name, "config": {"strategy": strat, "exec": {"lot_size": lot}}})
    return out


def main():
    for ix in IX:
        p = os.path.join(ROOT, "configs/hunt", f"round3_trend_delta_{ix}.jsonl")
        rows = configs(ix)
        with open(p, "w") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        print(p, len(rows))


if __name__ == "__main__":
    main()
