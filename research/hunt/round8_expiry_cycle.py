#!/usr/bin/env python3
"""Round 8 spec research/hunt/specs/round8_expiry_cycle.md: does the NIFTY dip the day before a monthly F&O expiry and
rebound the day after (Vipul 2005, Journal of Futures Markets 25(11))? Also the same around weekly expiries.

precheck: from data/r13/idx_daily.parquet (2015 on; d, o, c, p0920, p1520). Monthly expiry = last Thursday of the
  month to 2025-08, last Tuesday from 2025-09; weekly = every Thursday from 2019-02-11 (NIFTY weekly options start) to 2025-08,
  Tuesday from 2025-09; a holiday moves it to the previous trading day (up to 3 days back). Cells: {monthly, weekly-only} x {T-1, T, T+1} x {intraday 09:20->15:20, close-to-close},
  excess over all other days (Welch t), in 2015-2020 and 2021 on. Writes results/hunt/round8_expiry_cycle.json and
  results/hunt/round8_expiry_dates.json ({cell: [dates]}).
configs: python3 research/hunt/round8_expiry_cycle.py configs CELL [CELL ...] writes configs/hunt/round8_expiry_cycle_nifty.jsonl
  for the cells that passed: buy a CE (T+1 cells) or PE (T-1 cells) at 09:20, exit 15:15, ATM or ITM1, stop 30 or 40 %.
"""
import datetime as dt
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
SWITCH = 20250901  # NIFTY expiries move from Thursday to Tuesday
WEEKLY_FROM = 20190211  # NIFTY weekly options start


def expiries(days):
    """(monthly, weekly) expiry trading dates from the list of trading dates."""
    have = set(days)
    first = dt.date(days[0] // 10000, days[0] // 100 % 100, 1)
    last = dt.date(days[-1] // 10000, days[-1] // 100 % 100, days[-1] % 100)
    monthly, weekly = set(), set()
    d = first
    by_month = {}
    while d <= last:
        n = d.year * 10000 + d.month * 100 + d.day
        wd = 1 if n >= SWITCH else 3  # Tuesday / Thursday
        if d.weekday() == wd:
            t = d
            while int(t.strftime("%Y%m%d")) not in have and t > d - dt.timedelta(days=3):
                t -= dt.timedelta(days=1)
            tn = int(t.strftime("%Y%m%d"))
            if tn in have:
                if tn >= WEEKLY_FROM:
                    weekly.add(tn)
                by_month[(d.year, d.month)] = tn  # the last one in the month wins
        d += dt.timedelta(days=1)
    monthly = set(by_month.values())
    return monthly, weekly - monthly


def stats(x):
    n = len(x)
    if n < 2:
        return n, float("nan"), float("nan"), float("nan")
    mu = sum(x) / n
    var = sum((v - mu) ** 2 for v in x) / (n - 1)
    return n, mu, var, mu / math.sqrt(var / n) if var > 0 else 0.0


def precheck():
    import polars as pl
    x = pl.read_parquet(os.path.join(ROOT, "data/r13/idx_daily.parquet")).select("d", "c", "p0920", "p1520").drop_nulls().sort("d")
    rows = [(int(d), float(c), float(a), float(b)) for d, c, a, b in x.iter_rows()]
    days = [r[0] for r in rows]
    monthly, weekly = expiries(days)
    ret = {}
    for i, (d, c, a, b) in enumerate(rows):
        ret[d] = {"intraday": (b / a - 1) * 1e4, "c2c": (c / rows[i - 1][1] - 1) * 1e4 if i else None}
    idx = {d: i for i, d in enumerate(days)}
    cells = {}
    for kind, exp in (("monthly", monthly), ("weekly", weekly)):
        for off, name in ((-1, "T-1"), (0, "T"), (1, "T+1")):
            sel = sorted(days[idx[e] + off] for e in exp if 0 <= idx[e] + off < len(days))
            cells[f"{kind}/{name}"] = sel
    tagged = set().union(*cells.values())
    out = {"monthly_expiries": len(monthly), "weekly_expiries": len(weekly), "cells": {}}
    for name, sel in cells.items():
        s = set(sel)
        res = {}
        for half, lo, hi in (("2015_2020", 0, 20210101), ("2021_on", 20210101, 99999999)):
            for k in ("intraday", "c2c"):
                a = [ret[d][k] for d in sel if lo <= d < hi and ret[d][k] is not None]
                b = [ret[d][k] for d in days if lo <= d < hi and d not in tagged and ret[d][k] is not None]
                na, ma, va, _ = stats(a)
                nb, mb, vb, _ = stats(b)
                se = math.sqrt(va / na + vb / nb) if na > 1 and nb > 1 else float("nan")
                res[f"{half}/{k}"] = {"n": na, "mean_bps": round(ma, 2), "other_bps": round(mb, 2),
                                      "excess_bps": round(ma - mb, 2), "t": round((ma - mb) / se, 2) if se == se and se > 0 else None}
        out["cells"][name] = res
    os.makedirs(os.path.join(ROOT, "results/hunt"), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, "results/hunt/round8_expiry_cycle.json"), "w"), indent=1)
    json.dump(cells, open(os.path.join(ROOT, "results/hunt/round8_expiry_dates.json"), "w"))
    print(json.dumps(out, indent=1))


def configs(names):
    dates = json.load(open(os.path.join(ROOT, "results/hunt/round8_expiry_dates.json")))
    rows = []
    for cell in names:
        opt = "CE" if cell.endswith("T+1") else "PE"
        allowed = [d for d in dates[cell] if d >= 20211101]
        for mode, n in (("atm", 0), ("itm", 1)):
            for sl in (30, 40):
                name = f"R8C {cell} {opt} {mode}{n} sl{sl}"
                rows.append({"id": name, "config": {"strategy": {
                    "kind": "algotest", "name": name, "entry_time": "09:20", "exit_time": "15:15", "no_reentry_after": "09:20",
                    "underlying": "cash", "square_off": "partial", "sizing": {"mode": "fixed", "multiplier": 1},
                    "allowed_dates": allowed,
                    "legs": [{"side": "buy", "opt": opt, "strike": {"mode": mode, "n": n}, "sl": {"kind": "pct", "value": sl}}]},
                    "exec": {"lot_size": 65}}})
    p = os.path.join(ROOT, "configs/hunt/round8_expiry_cycle_nifty.jsonl")
    with open(p, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(len(rows), "configs ->", p)


if __name__ == "__main__":
    if sys.argv[1:2] == ["precheck"]:
        precheck()
    elif sys.argv[1:2] == ["configs"]:
        configs(sys.argv[2:])
    else:
        sys.exit(__doc__)
