"""Write configs/hunt/round6_cross_expiry_nifty.jsonl from `opt_engine cross-study --dates-out DATES.json`.
Usage: python3 research/hunt/round6_cross_configs.py DATES.json configs/hunt/round6_cross_expiry_nifty.jsonl
Pin arm: on SENSEX-expiry days (NIFTY not expiring), buy a NIFTY CE at 14:01 when the 14:00 SENSEX max-OI strike sits
above the SENSEX ("up" dates), a PE when below ("down" dates); exit 15:15. Calm arm: NIFTY iron fly 13:00 -> 15:15 on all
SENSEX-expiry days. 1 lot (65)."""
import json
import sys

dates = json.load(open(sys.argv[1]))


def leg(side, opt, mode, n=0, sl=None):
    l = {"side": side, "opt": opt, "strike": {"mode": mode, "n": n}}
    if sl:
        l["sl"] = {"kind": "pct", "value": sl}
    return l


def strat(name, entry, legs, allowed):
    return {"strategy": {"kind": "algotest", "name": name, "entry_time": entry, "exit_time": "15:15",
                         "no_reentry_after": entry, "underlying": "cash", "square_off": "partial",
                         "sizing": {"mode": "fixed", "multiplier": 1}, "allowed_dates": sorted(allowed), "legs": legs},
            "exec": {"lot_size": 65}}


rows = []
for strike, n in (("atm", 0), ("itm", 1)):
    for sl in (30, 40):
        name = f"R6X nifty pin {strike}{n} sl{sl}"
        rows.append({"id": name, "config": {"portfolio": [
            strat(name + " up", "14:01", [leg("buy", "CE", strike, n, sl)], dates["up"]),
            strat(name + " down", "14:01", [leg("buy", "PE", strike, n, sl)], dates["down"])], "exec": {"lot_size": 65}}})
for w in (2, 4):
    name = f"R6X nifty calmfly w{w}"
    rows.append({"id": name, "config": strat(name, "13:00", [leg("sell", "CE", "atm"), leg("sell", "PE", "atm"),
                                                             leg("buy", "CE", "otm", w), leg("buy", "PE", "otm", w)],
                                             dates["all"])})
with open(sys.argv[2], "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
print(len(rows), "configs;", {k: len(v) for k, v in dates.items()}, "dates")
