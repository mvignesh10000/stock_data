#!/usr/bin/env python3
"""Round 5 specs round5_time_of_day.md and round5_straddle_momentum.md: when in the day do NIFTY / SENSEX option buyers or
sellers get paid, and does a window's straddle return carry over to the same window the next day?

grid  : writes configs/hunt/round5_tod_{nifty,sensex}.jsonl. One cell = (dte bucket, window, instrument, side):
        dte buckets d0, d1, d2, d34 and all; windows W1 09:20-10:00, W2 10:00-11:30, W3 11:30-13:00, W4 13:00-14:30,
        W5 14:30-15:15; instruments CE, PE, straddle (SD); side buy (1 ATM lot each leg) or sell (ATM short with a hedge:
        CE/PE as a 2-strike-wide credit spread, SD as an iron fly with 3-strike wings; no SD sell on expiry day, where two
        shorts need ~Rs 1.3 L). MTM stop Rs 2,000 a day on every cell. 145 cells per index.
score : reads results/hunt/raw/round5_tod_{ix}.json (batch-sweep --with-daily) and writes results/hunt/round5_tod.json:
        Part A  every cell IS / OOS (split 2025-01-01) with the r15 account score; SPA_c over the IS days of all cells;
                the best IS cell per index and its OOS line.
        Part B  momentum gate on the "all" bucket: trade today only if the same cell (buy side) made money on the previous
                trading day; also the long-short version (buy after a winning day, sell-side cell after a losing day), the
                reversed gate and the ungated cell, plus the IS lag-1 regression t of the buy-side daily P&L.
Usage: python3 research/hunt/round5_tod.py grid
       python3 research/hunt/round5_tod.py score
"""
import json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r15"))
sys.path.insert(0, HERE)
from score import load, score  # noqa: E402
from round3_snoop import stationary_idx  # noqa: E402

ROOT = os.path.join(HERE, "..", "..")
IX = {"nifty": 65, "sensex": 20}
DTE = {"d0": [0], "d1": [1], "d2": [2], "d34": [3, 4], "all": []}
WIN = {"W1": ("09:20", "10:00"), "W2": ("10:00", "11:30"), "W3": ("11:30", "13:00"), "W4": ("13:00", "14:30"), "W5": ("14:30", "15:15")}
SPLIT = 20250101


def legs(inst, side):
    opts = ["CE", "PE"] if inst == "SD" else [inst]
    out = [{"side": side, "opt": o, "strike": {"mode": "atm"}} for o in opts]
    if side == "sell":
        out += [{"side": "buy", "opt": o, "strike": {"mode": "otm", "n": 3 if inst == "SD" else 2}} for o in opts]
    return out


def cells():
    for b, dl in DTE.items():
        for w, (t0, t1) in WIN.items():
            for inst in ("CE", "PE", "SD"):
                for side in ("buy", "sell"):
                    if inst == "SD" and side == "sell" and (b == "d0"):
                        continue
                    yield b, (dl if not (inst == "SD" and side == "sell" and b == "all") else [1, 2, 3, 4]), w, t0, t1, inst, side


def grid():
    for ix, lot in IX.items():
        rows = []
        for b, dl, w, t0, t1, inst, side in cells():
            name = f"R5T {ix} {b} {w} {inst} {side}"
            s = {"kind": "algotest", "name": name, "entry_time": t0, "exit_time": t1, "no_reentry_after": t0, "dte": dl,
                 "underlying": "cash", "square_off": "partial", "trail_to_breakeven": "none",
                 "sizing": {"mode": "fixed", "multiplier": 1}, "legs": legs(inst, side), "overall": {"sl_mtm": 2000}}
            rows.append({"id": name, "config": {"strategy": s, "exec": {"lot_size": lot}}})
        p = os.path.join(ROOT, "configs/hunt", f"round5_tod_{ix}.jsonl")
        with open(p, "w") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        print(p, len(rows))


def tstat(rows):
    x = np.array([r[1] for r in rows if r[1] != 0])
    return round(float(x.mean() / (x.std(ddof=1) + 1e-9) * math.sqrt(len(x))), 2) if len(x) > 2 else 0.0


def half(rows, lo, hi):
    sel = [r for r in rows if lo <= int(r[0]) < hi]
    s = score(sel) if sel else {}
    return {k: s.get(k) for k in ("trades", "per_month_pct", "worst_day_pct", "worst_week_pct", "max_dd_pct", "peak_margin")} | {"t": tstat(sel)}


def line(rows):
    return {"is": half(rows, 0, SPLIT), "oos": half(rows, SPLIT, 99999999)}


def spa_is(series, nboot=3000, block=4.0):
    names = sorted(series)
    dates = sorted({int(r[0]) for v in series.values() for r in v if int(r[0]) < SPLIT})
    di = {d: i for i, d in enumerate(dates)}
    X = np.zeros((len(dates), len(names)))
    for j, nm in enumerate(names):
        for r in series[nm]:
            if int(r[0]) < SPLIT:
                X[di[int(r[0])], j] += r[1]
    n = len(dates)
    if n < 30:
        return {"cells": len(names), "is_days": n, "best": None, "note": "no in-sample days (SENSEX cache starts 2025-09)"}
    mu, sd = X.mean(0), X.std(0, ddof=1) + 1e-9
    T = max((math.sqrt(n) * mu / sd).max(), 0.0)
    keep = math.sqrt(n) * mu / sd > -math.sqrt(2 * math.log(math.log(n)))
    rng, hit = np.random.default_rng(7), 0
    for _ in range(nboot):
        m = X[stationary_idx(n, block, rng)].mean(0)
        hit += max((math.sqrt(n) * (m - mu * keep) / sd).max(), 0.0) >= T
    b = int((mu / sd).argmax())
    return {"cells": len(names), "is_days": n, "best": names[b], "best_is_t": round(float(math.sqrt(n) * mu[b] / sd[b]), 2), "spa_c_p": hit / nboot}


def gated(buy, sell, mode):
    """buy/sell: daily rows of the all-bucket cells. Gate on the previous trading day's buy-side P&L."""
    bd = {int(r[0]): r for r in buy}
    sd = {int(r[0]): r for r in sell}
    out, prev = [], None
    for d in sorted(bd):
        if prev is not None and prev != 0:
            up = prev > 0
            if mode == "mom" and up:
                out.append(bd[d])
            elif mode == "rev" and not up:
                out.append(bd[d])
            elif mode == "ls":
                r = bd[d] if up else sd.get(d)
                if r is not None:
                    out.append(r)
        prev = bd[d][1]
    return out


def lag1_t(rows):
    x = np.array([r[1] for r in sorted(rows) if int(r[0]) < SPLIT and r[1] != 0])
    if len(x) < 10:
        return None
    a, b = x[:-1] - x[:-1].mean(), x[1:] - x[1:].mean()
    beta = (a * b).sum() / (a * a).sum()
    res = b - beta * a
    se = math.sqrt((res * res).sum() / (len(a) - 2) / (a * a).sum())
    return round(float(beta / se), 2)


def score_all():
    out = {"part_a": {}, "part_b": {}}
    for ix in IX:
        p = os.path.join(ROOT, "results/hunt/raw", f"round5_tod_{ix}.json")
        if not os.path.exists(p):
            print("missing", p)
            continue
        ser = load(p)
        cellsd = {k: line(v) for k, v in ser.items()}
        spa = spa_is(ser)
        best = spa["best"]
        top = sorted(cellsd, key=lambda k: -cellsd[k]["is"]["t"])[:15]
        out["part_a"][ix] = {"spa_is": spa, "all_cells": cellsd}
        if best:
            out["part_a"][ix].update(best_cell={best: cellsd[best]}, top15_by_is_t={k: cellsd[k] for k in top})
        pb = {}
        for w in WIN:
            for inst in ("CE", "PE", "SD"):
                buy = ser.get(f"R5T {ix} all {w} {inst} buy")
                sell = ser.get(f"R5T {ix} all {w} {inst} sell")
                if not buy or not sell:
                    continue
                pb[f"{w} {inst}"] = {"lag1_t_is": lag1_t(buy), "ungated": line(buy), "mom": line(gated(buy, sell, "mom")),
                                     "rev": line(gated(buy, sell, "rev")), "long_short": line(gated(buy, sell, "ls"))}
        out["part_b"][ix] = pb
        print(ix, json.dumps(spa), json.dumps(cellsd[best]) if best else "")
        for k in ("W1 SD", "W5 SD"):
            if k in pb:
                print(ix, k, "lag1 t", pb[k]["lag1_t_is"], "mom oos", pb[k]["mom"]["oos"], "ls oos", pb[k]["long_short"]["oos"])
    q = os.path.join(ROOT, "results/hunt/round5_tod.json")
    json.dump(out, open(q, "w"), indent=1)
    print(q)


if __name__ == "__main__":
    {"grid": grid, "score": score_all}[sys.argv[1] if len(sys.argv) > 1 else "grid"]()
