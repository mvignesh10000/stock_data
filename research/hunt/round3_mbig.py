#!/usr/bin/env python3
"""Round 3 (spec research/hunt/specs/round3_mbig.md): Strategy M's overnight signal on big-move days only.

Part A, index check (no options): for each night, r = spot(15:19) / spot(09:20) - 1 and the overnight move to next
day's 09:20 spot, in the signal's direction. Bucketed by |r| and by the 5-day trend filter. Tells whether the edge per
night grows with |r| enough to clear about 4 Nifty points of option friction per round trip.
Part B, options: research/r13/mom.py MOM (the class behind round 15's narrow spreads), thresholds 0.6-1.2 %, put/call
credit spreads of 50/100/150 points and the 3 % wing version (M-safe), no expiry-day evenings, 1 lot.
Output: results/hunt/round3_mbig_index.json (part A) and results/hunt/round3_mbig.json ({name: [[yyyymmdd, net, margin]]},
score with risk_overlay.py). Usage: python3 research/hunt/round3_mbig.py [A] [B]   (default both; B resumes)
"""
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
from lib import line, load, run, yearly  # noqa: E402
from mom import MOM  # noqa: E402
from engine import IDX  # noqa: E402

OUT_A = os.path.join(ROOT, "results/hunt/round3_mbig_index.json")
OUT_B = os.path.join(ROOT, "results/hunt/round3_mbig.json")
BUCKETS = ((0.3, 0.6), (0.6, 0.8), (0.8, 1.0), (1.0, 1.5), (1.5, 99))


def part_a(days):
    ds = sorted(days)
    rows = []  # (date, r %, aligned_d5, overnight points in signal direction)
    closes = []
    for a, b in zip(ds, ds[1:]):
        sp, nx = days[a]["spot"], days[b]["spot"]
        s0, s1, s2 = sp[4, 3], sp[IDX("15:20") - 1, 3], nx[4, 3]
        if any(math.isnan(x) for x in (s0, s1, s2)):
            closes.append(s1)
            continue
        r = (s1 / s0 - 1) * 100
        sg = 1 if r > 0 else -1
        al = len(closes) >= 5 and not math.isnan(closes[-5]) and (s1 > closes[-5]) == (sg > 0)
        exp_eve = a in days[a]["chains"]
        rows.append((a, r, al, float(sg * (s2 - s1)), exp_eve))
        closes.append(s1)
    out = {}
    for d5 in (False, True):
        for lo, hi in BUCKETS:
            x = [p for _, r, al, p, ee in rows if lo <= abs(r) < hi and (al or not d5) and not ee]
            if len(x) < 3:
                continue
            mu = sum(x) / len(x)
            sd = math.sqrt(sum((v - mu) ** 2 for v in x) / (len(x) - 1))
            halves = {h: [p for d, r, al, p, ee in rows if lo <= abs(r) < hi and (al or not d5) and not ee
                          and ((d < 20240101) == (h == "2021-23"))] for h in ("2021-23", "2024-26")}
            out[f"{'d5' if d5 else 'all'} {lo}-{hi}"] = {
                "n": len(x), "mean_pts": round(mu, 1), "t": round(mu / sd * math.sqrt(len(x)), 2) if sd else None,
                "win_pct": round(100 * sum(v > 0 for v in x) / len(x)),
                "worst_pts": round(min(x), 1),
                "halves_mean_pts": {h: round(sum(v) / len(v), 1) if v else None for h, v in halves.items()}}
            print(f"{'d5' if d5 else 'all'} {lo}-{hi}", out[f"{'d5' if d5 else 'all'} {lo}-{hi}"], flush=True)
    json.dump(out, open(OUT_A, "w"), indent=1)


def grid():
    g = []
    for t in (0.6, 0.8, 1.0, 1.2):
        for w in (50, 100, 150):
            g.append((f"MB t{t} ps w{w}", dict(thr=t, struct="ps", width=w, align="d5", expiry_day=False)))
        g.append((f"MB t{t} wing3", dict(thr=t, struct="ps", wing=3.0, align="d5", expiry_day=False)))
    g.append(("MB t0.3 ps w100 (round-15 reference)", dict(thr=0.3, struct="ps", width=100, align="d5", expiry_day=False)))
    return g


def part_b(days, f):
    out = json.load(open(OUT_B)) if os.path.exists(OUT_B) else {}
    for nm, kw in grid():
        if nm in out:
            continue
        r = run(MOM(**kw), days, f)
        print(line(nm, r), "|", yearly(r), flush=True)
        out[nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
        json.dump(out, open(OUT_B, "w"))


if __name__ == "__main__":
    parts = sys.argv[1:] or ["A", "B"]
    days, f = load()
    if "A" in parts:
        part_a(days)
    if "B" in parts:
        part_b(days, f)
