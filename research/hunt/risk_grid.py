#!/usr/bin/env python3
"""Risk specs (research/hunt/specs/risk_*.md): opt_engine grids for one-sided expiry-day credit spreads ("half flies").

Writes configs/hunt/risk_halffly.jsonl (no data needed) and, when data/sim/features.parquet exists,
configs/hunt/risk_halffly_pick.jsonl (side chosen per day from 09:20 information, via allowed_dates).
Usage: python3 research/hunt/risk_grid.py
"""
import json, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
WINGS = {"prem3": {"mode": "closest_premium", "value": 3}, "w100": {"mode": "otm", "n": 2},
         "w150": {"mode": "otm", "n": 3}, "w200": {"mode": "otm", "n": 4}}


def legs(side, wing, leg_sl):
    out = []
    for opt in {"put": ["PE"], "call": ["CE"], "both": ["CE", "PE"]}[side]:
        out.append({"side": "sell", "opt": opt, "strike": {"mode": "atm"}, "sl": {"kind": "pct", "value": leg_sl}})
        out.append({"side": "buy", "opt": opt, "strike": WINGS[wing]})
    return out


def cfg(name, side, wing, leg_sl, sl_mtm, exit_, dates=None):
    s = {"kind": "algotest", "name": name, "entry_time": "09:20", "exit_time": exit_, "no_reentry_after": "14:30",
         "dte": [0], "underlying": "cash", "legs": legs(side, wing, leg_sl), "square_off": "partial",
         "trail_to_breakeven": "sl_legs", "overall": {"sl_mtm": sl_mtm}, "sizing": {"mode": "fixed", "multiplier": 1}}
    if dates is not None:
        s["allowed_dates"] = sorted(dates)
    return {"id": name, "config": {"strategy": s}}


def halffly():
    return [cfg(f"HF {side} {w} lsl{l} sl{s} x{x.replace(':', '')}", side, w, l, s, x)
            for side in ("put", "call", "both") for w in WINGS for l in (50, 30) for s in (1500, 2500)
            for x in ("15:15", "14:45")]


def pick():
    import polars as pl
    f = pl.read_parquet(os.path.join(ROOT, "data/sim/features.parquet")).filter(pl.col("tdte") == 0)
    rows = list(f.iter_rows(named=True))

    def sgn(x, band):
        return 0 if x is None or abs(x) < band else (1 if x > 0 else -1)

    # +1 = market moved up -> "trend" sells the put spread, "fade" sells the call spread
    rules = {"gaptrend": lambda r: sgn(r["gap_pct"], 0.10), "gapfade": lambda r: -sgn(r["gap_pct"], 0.10),
             "prevtrend": lambda r: sgn(r["prev_ret_pct"], 0.10), "prevfade": lambda r: -sgn(r["prev_ret_pct"], 0.10)}
    out = []
    for rn, fn in rules.items():
        for vix in (0, 12):
            ok = [r for r in rows if not vix or (r["vix"] is not None and r["vix"] >= vix)]
            up = [int(r["date"]) for r in ok if fn(r) > 0]
            dn = [int(r["date"]) for r in ok if fn(r) < 0]
            for w in ("prem3", "w100", "w200"):
                tag = f"PK {rn} v{vix} {w}"
                out.append(cfg(f"{tag} put", "put", w, 50, 2500, "15:15", up))
                out.append(cfg(f"{tag} call", "call", w, 50, 2500, "15:15", dn))
    return out


def write(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    print(f"{path}: {len(rows)} configs")


if __name__ == "__main__":
    write(os.path.join(ROOT, "configs/hunt/risk_halffly.jsonl"), halffly())
    if os.path.exists(os.path.join(ROOT, "data/sim/features.parquet")):
        write(os.path.join(ROOT, "configs/hunt/risk_halffly_pick.jsonl"), pick())
    else:
        print("data/sim/features.parquet missing: build it with research/sim/features.py, then rerun for the pick grid")
