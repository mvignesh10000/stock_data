#!/usr/bin/env python3
"""Round 20: real Upstox margin (POST /v2/charges/margin, a calculation: no order is placed) for the unhedged and wide-wing structures.
Uses the second-nearest weekly expiry (a non-expiry-day margin, as an overnight position on dte >= 1 would have) and the nearest expiry (expiry-day margin).
Output: results/hunt/round20_margins.json"""
import json, os, sys
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, R + "/etl"); sys.path.insert(0, R + "/research")
from upstox_backfill import get, IDX
from upstox_margin import post

key = IDX["NIFTY"]
allc = get("/v2/option/contract", {"instrument_key": key})["data"]
exps = sorted({c["expiry"] for c in allc})
spot = float(list(get("/v2/market-quote/ltp", {"instrument_key": key})["data"].values())[0]["last_price"])
lot = int(allc[0]["lot_size"]); atm = round(spot / 50) * 50
out = {"spot": spot, "lot": lot, "atm": atm, "expiries_used": exps[:2], "margins": {}}
for tag, exp in (("dte>=1 (" + exps[1] + ")", exps[1]), ("expiry day (" + exps[0] + ")", exps[0])):
    cons = [c for c in allc if c["expiry"] == exp]
    k = {(int(c["strike_price"]), c["instrument_type"]): c["instrument_key"] for c in cons}
    L = lambda off, opt, side: {"instrument_key": k[(atm + off, opt)], "quantity": lot, "transaction_type": side, "product": "D"}
    S = {"naked straddle": [L(0, "CE", "SELL"), L(0, "PE", "SELL")]}
    for d in (100, 200, 300, 400, 500):
        S[f"naked strangle +-{d}"] = [L(d, "CE", "SELL"), L(-d, "PE", "SELL")]
    for w in (200, 300, 400, 500, 600, 800, 1000, 1200, 1500, 2000):
        S[f"straddle + wings +-{w}"] = [L(0, "CE", "SELL"), L(0, "PE", "SELL"), L(w, "CE", "BUY"), L(-w, "PE", "BUY")]
    for d, w in ((100, 500), (200, 600), (300, 700), (300, 800)):
        S[f"condor +-{d} wings +-{w}"] = [L(d, "CE", "SELL"), L(-d, "PE", "SELL"), L(w, "CE", "BUY"), L(-w, "PE", "BUY")]
    res = {}
    for nm, legs in S.items():
        try:
            r = post("/v2/charges/margin", {"instruments": legs})["data"]
            res[nm] = r.get("final_margin")
            print(f"{tag:28s} {nm:30s} Rs {r.get('final_margin'):>10,.0f}")
        except Exception as ex:  # a strike missing from the chain or an API error
            res[nm] = None; print(tag, nm, "ERR", str(ex)[:80])
    out["margins"][tag] = res
os.makedirs(R + "/results/hunt", exist_ok=True)
json.dump(out, open(R + "/results/hunt/round20_margins.json", "w"), indent=1)
