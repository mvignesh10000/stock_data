#!/usr/bin/env python3
"""Round 3 risk specs (research/hunt/specs/round3_capped_spread.md, round3_hedged_book.md): opt_engine grids.

Writes configs/hunt/round3_risk_capped_{nifty,sensex}.jsonl (576 each, "R2|..." ids so round2_risk_robust.py scores them)
and configs/hunt/round3_risk_book_{nifty,sensex}.jsonl ("JN <book> @spread" + "JN <book> @buy" parts that
research/hunt/risk_overlay.py sums into one account per day). The trend-buy part is copied from the quant specialist's
configs/hunt/round2_trend_buy_*.jsonl, so run research/hunt/round2_grid.py first.
Usage: python3 research/hunt/round3_risk_grid.py
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from round2_risk_grid import cell, write  # noqa: E402

BUY = {"nifty": "R2B nifty d0 t1230 z0.7 itm1 sl35", "sensex": "R2B sensex d0 t1230 z0.7 itm1 sl35"}


def capped(ix):
    return [cell(ix, side, w, l, s, x, e)
            for side in ("call", "put") for w in ("k1", "k2", "k3") for l in (20, 30, 40, 0) for s in (1000, 1500)
            for x in ("14:30", "14:45", "15:15", "settle") for e in ("09:20", "09:30", "09:45")]


def book(ix):
    src = os.path.join(HERE, "..", "..", f"configs/hunt/round2_trend_buy_{ix}.jsonl")
    buy = next(json.loads(l) for l in open(src) if json.loads(l)["id"] == BUY[ix])
    out = []
    for side in ("call", "put"):
        for w in ("k1", "k2"):
            for s in (1000, 1500):
                for x in ("15:15", "settle"):
                    b = f"JN B3 {ix} {side} {w} l30 s{s} x{x.replace(':', '')}"
                    out.append(cell(ix, side, w, 30, s, x, name=f"{b} @spread"))
                    part = json.loads(json.dumps(buy))
                    part["id"] = part["config"]["strategy"]["name"] = f"{b} @buy"
                    out.append(part)
    return out


if __name__ == "__main__":
    for ix in ("nifty", "sensex"):
        write(f"round3_risk_capped_{ix}.jsonl", capped(ix))
        write(f"round3_risk_book_{ix}.jsonl", book(ix))
