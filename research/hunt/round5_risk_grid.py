#!/usr/bin/env python3
"""Round 5 risk grids for opt_engine (run only for the specs whose pre-check gate passed, see round5_risk_precheck.py).

drift   (specs/round5_intraday_drift.md):    buy 1 lot of a put (or the call control) on a non-expiry day, hold to the exit.
longvol (specs/round5_intraday_long_vol.md): buy 1 lot of an ATM straddle or a 1-strike strangle on a non-expiry day.
Writes configs/hunt/round5_risk_{drift,longvol}_{nifty,sensex}.jsonl.
"""
import json, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
LOT = {"nifty": 65, "sensex": 20}
DTE = {"d14": [1, 2, 3, 4], "d24": [2, 3, 4]}
STRIKE = {"atm": {"mode": "atm"}, "otm1": {"mode": "otm", "n": 1}, "itm1": {"mode": "itm", "n": 1}}


def cfg(ix, name, legs, e, x, dte, sl):
    s = {"kind": "algotest", "name": name, "entry_time": e, "exit_time": x, "no_reentry_after": "14:30", "dte": DTE[dte],
         "underlying": "cash", "legs": legs, "square_off": "partial", "trail_to_breakeven": "none",
         "overall": {"sl_mtm": sl}, "sizing": {"mode": "fixed", "multiplier": 1}}
    return {"id": name, "config": {"strategy": s, "exec": {"lot_size": LOT[ix]}}}


def drift(ix):
    out = []
    for opt in ("PE", "CE"):  # CE is the control: if the session drift is what pays, the call must lose
        for k in STRIKE:
            for dte in DTE:
                for e in ("09:20", "09:30", "10:00"):
                    for x in ("14:30", "15:15"):
                        for sl in (1000, 1500):
                            nm = f"R5D|ix={ix}|opt={opt}|k={k}|dte={dte}|e={e.replace(':', '')}|x={x.replace(':', '')}|sl={sl}"
                            out.append(cfg(ix, nm, [{"side": "buy", "opt": opt, "strike": STRIKE[k]}], e, x, dte, sl))
    return out


def longvol(ix):
    out = []
    for struct in ("straddle", "strangle1"):
        k = STRIKE["atm"] if struct == "straddle" else STRIKE["otm1"]
        for dte in DTE:
            for e in ("09:20", "09:30", "10:00"):
                for x in ("14:30", "15:15"):
                    for sl in (1000, 1500):
                        nm = f"R5V|ix={ix}|s={struct}|dte={dte}|e={e.replace(':', '')}|x={x.replace(':', '')}|sl={sl}"
                        legs = [{"side": "buy", "opt": "CE", "strike": k}, {"side": "buy", "opt": "PE", "strike": k}]
                        out.append(cfg(ix, nm, legs, e, x, dte, sl))
    return out


def main():
    for fam, fn in (("drift", drift), ("longvol", longvol)):
        for ix in LOT:
            rows = fn(ix)
            p = os.path.join(ROOT, f"configs/hunt/round5_risk_{fam}_{ix}.jsonl")
            with open(p, "w") as f:
                f.writelines(json.dumps(r) + "\n" for r in rows)
            print(p, len(rows))


if __name__ == "__main__":
    main()
