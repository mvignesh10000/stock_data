#!/usr/bin/env python3
"""Account overlay for Rs 1 lakh (spec research/hunt/specs/risk_overlay.md): scores opt_engine daily series in sample
(before 2024-07-01) and out of sample (from 2024-07-01), with and without a weekly kill switch, and joins "PK ... put" /
"PK ... call" pairs from risk_halffly_pick into one series; "JN <config> @<index>" parts (round2_two_expiry) are summed into
"JN <config>", one account trading each index on its own expiry day.

Weekly kill switch: once the week's realised P&L is at or below -kill, no new trade until next Monday. It only uses P&L
already booked before the day's 09:20 entry, so applying it to the daily series is exact for one trade a day.
Usage: python3 research/hunt/risk_overlay.py results/hunt/risk_halffly.json [more.json ...] [--kill 4000] [--capital 100000] [--from YYYYMMDD] [--out path]
Writes results/hunt/risk_overlay.json, or --out path.
"""
import collections, datetime as dt, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r15"))
from score import load, score  # noqa: E402

SPLIT = 20240701


def kill_switch(rows, kill):
    out, wk = [], collections.defaultdict(float)
    for d, p, m in sorted(rows):
        w = dt.datetime.strptime(str(int(d)), "%Y%m%d").isocalendar()[:2]
        if wk[w] <= -kill:
            out.append([d, 0.0, 0])
            continue
        wk[w] += p
        out.append([d, p, m])
    return out


def pairs(series):
    out = {}
    joined = collections.defaultdict(dict)
    for name, rows in series.items():
        if name.startswith("JN ") and " @" in name:
            # one account trading several underlyings ("JN <config> @nifty" + "JN <config> @sensex"):
            # P&L and margin add up by date; each part is also kept on its own
            acc = joined[name.split(" @")[0]]
            for d, p, m in rows:
                a = acc.setdefault(d, [d, 0.0, 0])
                a[1] += p
                a[2] += m
            out[name] = rows
            continue
        if name.startswith("PK ") and name.endswith(" put") and name[:-4] + " call" in series:
            acc = {}
            for d, p, m in rows + series[name[:-4] + " call"]:
                a = acc.setdefault(d, [d, 0.0, 0])
                a[1] += p
                a[2] = max(a[2], m)
            out[name[:-4]] = sorted(acc.values())
        elif not name.startswith("PK "):
            out[name] = rows
    out.update({k: sorted(v.values()) for k, v in joined.items()})
    return out


def main():
    a = sys.argv[1:]
    opt = lambda k, v: float(a[a.index(k) + 1]) if k in a else v
    kill, cap, start = opt("--kill", 4000), opt("--capital", 100_000), opt("--from", 0)
    files = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or not a[i - 1].startswith("--"))]
    series = {}
    for f in files:
        series.update(load(f))
    res = {}
    for name, rows in pairs(series).items():
        rows = [x for x in rows if x[0] >= start]
        for tag, r in (("", rows), (f" kill{int(kill)}", kill_switch(rows, kill))):
            res[name + tag] = {blk: score([x for x in r if lo <= x[0] < hi], cap)
                               for blk, lo, hi in (("all", 0, 99999999), ("is", 0, SPLIT), ("oos", SPLIT, 99999999))}
    cols = ("per_month_pct", "worst_day_pct", "worst_week_pct", "max_dd_pct", "profitable_months", "peak_margin", "fits")
    print(f"{'series':40s} {'IS %/mo':>8s} " + " ".join(f"{c[:12]:>12s}" for c in cols) + "  (OOS)")
    for name, b in sorted(res.items(), key=lambda kv: -kv[1]["oos"].get("per_month_pct", -99)):
        if b["oos"]:
            print(f"{name[:40]:40s} {b['is'].get('per_month_pct', 0):8.2f} " + " ".join(f"{str(b['oos'][c]):>12s}" for c in cols))
    out = a[a.index("--out") + 1] if "--out" in a else os.path.join(HERE, "..", "..", "results/hunt/risk_overlay.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main()
