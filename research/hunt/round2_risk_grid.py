#!/usr/bin/env python3
"""Round 2 risk specs (research/hunt/specs/round2_*.md): opt_engine grids for the one-sided expiry-day credit spread.

Ids are "R2|key=value|..." so research/hunt/round2_risk_robust.py can find each cell's neighbours.
Writes configs/hunt/round2_risk_{robust_nifty,robust_sensex,slip2x,lift,nonexpiry}.jsonl.
Usage: python3 research/hunt/round2_risk_grid.py
"""
import json, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
# wing name -> strike rule per index (SENSEX strikes are 100 apart and the index is ~3.3x NIFTY, so widths are scaled by %)
WING = {
    "nifty": {"w100": ("otm", 2), "w150": ("otm", 3), "w200": ("otm", 4), "w250": ("otm", 5), "prem3": ("prem", 3), "prem6": ("prem", 6)},
    "sensex": {"w100": ("otm", 4), "w150": ("otm", 5), "w200": ("otm", 6), "w250": ("otm", 8), "prem3": ("prem", 10), "prem6": ("prem", 20)},
}
LOT = {"nifty": 65, "sensex": 20}
OPT = {"call": "CE", "put": "PE"}


def wing_strike(ix, side, wing):
    if wing.startswith("k"):  # k<n>: wing n strikes beyond ATM (Nifty 50 points, Sensex 100 points per strike)
        return {"mode": "otm", "n": int(wing[1:])}
    if wing.startswith("sw"):  # straddle_width: wing at ATM +/- k x the 09:xx ATM straddle
        k = float(wing[2:])
        return {"mode": "straddle_width", "value": k if side == "call" else -k}
    kind, v = WING[ix][wing]
    return {"mode": "otm", "n": v} if kind == "otm" else {"mode": "closest_premium", "value": v}


def cell(ix="nifty", side="call", wing="w150", lsl=30, sl=1500, x="15:15", e="09:20", short="atm", gate="none", tgt=0,
         dte=(0,), slip=1, name=None):
    p = dict(ix=ix, side=side, wing=wing, lsl=lsl, sl=sl, x=x.replace(":", ""), e=e.replace(":", ""), short=short, gate=gate,
             tgt=tgt, dte="".join(map(str, dte)), slip=slip)
    name = name or "R2|" + "|".join(f"{k}={v}" for k, v in p.items())
    opt = OPT[side]
    if gate == "down":  # call side only after a falling morning: engine trend `only down`, opt T = CE after a down move
        opt = "T"
    short_k = {"mode": "atm"} if short == "atm" else {"mode": "otm", "n": 1}
    sell = {"side": "sell", "opt": opt, "strike": short_k}
    if lsl:
        sell["sl"] = {"kind": "pct", "value": lsl}
    w = wing_strike(ix, side, wing)
    if short == "otm1" and w["mode"] == "otm":
        w = dict(w, n=w["n"] + 1)  # keep the same width when the short moves one strike out
    settle = x == "settle"  # hold to the 15:00-15:30 settlement proxy (engine hold_to_settlement)
    s = {"kind": "algotest", "name": name, "entry_time": e, "exit_time": "15:15" if settle else x, "no_reentry_after": "14:30", "dte": list(dte),
         "underlying": "cash", "legs": [sell, {"side": "buy", "opt": opt, "strike": w}], "square_off": "partial",
         "trail_to_breakeven": "sl_legs", "overall": {"sl_mtm": sl}, "sizing": {"mode": "fixed", "multiplier": 1}}
    if tgt:
        s["overall"]["tgt_prem_pct"] = tgt
    if gate == "down":
        s["trend"] = {"from": "09:20", "min_pct": 0.0, "only": "down"}
    elif gate == "flat":
        s["trend"] = {"from": "09:20", "min_pct": 0.0, "max_pct": 0.2, "only": "both"}
    if settle:
        s["hold_to_settlement"] = True
    ex = {"lot_size": LOT[ix], **({"eod_minute": 375} if settle else {})}
    if slip == 2:
        ex.update(entry_slippage_pct=1.0, sl_slippage_pct=2.0, min_slippage_pts=0.2)
    return {"id": name, "config": {"strategy": s, "exec": ex}}


def robust(ix):
    return [cell(ix, side, w, l, s, x, e)
            for side in ("call", "put") for w in WING[ix] for l in (20, 30, 40, 50, 0) for s in (1000, 1500, 2000, 2500)
            for x in ("14:30", "14:45", "15:00", "15:15") for e in ("09:20", "09:30", "09:45")]


def slip2x():
    core = [("call", "w150", 30, 1500, "15:15"), ("call", "w150", 30, 1500, "14:45"), ("call", "w150", 30, 2500, "15:15"),
            ("call", "w150", 50, 2500, "14:45"), ("put", "w100", 30, 1500, "15:15")]
    return [cell("nifty", sd, w, l, s, x, slip=2) for sd, w, l, s, x in core]


def lift():
    out = []
    for side in ("call", "put"):
        for e in ("09:20", "10:00", "11:00", "12:00", "13:00"):
            for gate in (("none",) if e == "09:20" or side == "put" else ("none", "flat", "down")):
                for short in ("atm", "otm1"):
                    for wing in ("w150", "sw0.75", "sw1.0", "sw1.5"):
                        for tgt in (0, 60):
                            out.append(cell("nifty", side, wing, 30, 1500, "15:15", e, short, gate, tgt))
    return out


def nonexpiry():
    return [cell("nifty", side, wing, 30, 1500, "15:15", dte=(d,))
            for side in ("call", "put") for d in (1, 2, 3, 4) for wing in ("w150", "sw1.0")]


def write(name, rows):
    path = os.path.join(ROOT, "configs/hunt", name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)
    print(f"configs/hunt/{name}: {len(rows)} configs")


if __name__ == "__main__":
    write("round2_risk_robust_nifty.jsonl", robust("nifty"))
    write("round2_risk_robust_sensex.jsonl", robust("sensex"))
    write("round2_risk_slip2x.jsonl", slip2x())
    write("round2_risk_lift.jsonl", lift())
    write("round2_risk_nonexpiry.jsonl", nonexpiry())
