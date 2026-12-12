#!/usr/bin/env python3
"""Round 15: Strategy M's overnight signal as NARROW credit spreads that fit a Rs 1 lakh account (worst case near Rs 2,000).

S1 = up days (r > +0.3 %, 5-day trend up): sell ATM PE, buy PE `width` points lower. S2 = down days, the mirror with calls.
Entry 15:20 (signal 15:19), exit 09:20 next trading day, no trade on expiry-day evenings, skip if the net credit < `min_credit`.
The opt_engine (Rust) runs intraday days only, so the overnight sleeve stays on the Python simulator that produced Strategy M.
Writes results/r15/narrow.json and prints the Rs 1 lakh scorecard (research/r15/score.py).
Usage: python3 research/r15/narrow.py   (needs data/sim from research/sim/store.py, and data/simzen for the 2017-20 rows)
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
import lib, zen
from lib import run, line, yearly
from mom import MOM
from score import table

ROOT = os.path.join(HERE, "..", "..")
OUT = os.path.join(ROOT, "results/r15/narrow.json")

BASE = dict(struct="ps", align="d5", expiry_day=False)
GRID = [(f"S{1 if side == 'up' else 2} w{w} c{c}", dict(BASE, legs=side, width=w, min_credit=c))
        for side in ("up", "dn") for w in (50, 100, 150) for c in (0, 20)]


def main():
    out = {}
    days, f = lib.load()
    for nm, kw in GRID:
        r = run(MOM(**kw), days, f)
        print(line(nm, r)); print("    ", yearly(r), flush=True)
        out[nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
    zdays = zen.load()
    lib.BLOCKS = (("17-18", 20170101, 20181231), ("19", 20190101, 20191231), ("20", 20200101, 20201231))
    for nm, kw in GRID:
        if kw["min_credit"]:
            continue  # 2017-20 monthly options are dearer; the credit floor would mean a different trade set
        r = run(MOM(**kw), zdays, {})
        print(line("ZEN " + nm, r)); print("    ", yearly(r), flush=True)
        out["ZEN " + nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w"))
    print()
    table(out)


if __name__ == "__main__":
    main()
