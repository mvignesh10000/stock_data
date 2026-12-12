#!/usr/bin/env python3
"""Round 2 spec research/hunt/specs/round2_walk_forward.md: honest out-of-sample selection.

Each calendar month, for each slot (a regex over config names; slots must trade on different days, e.g. expiry day vs the
day before), pick the config whose previous W months (strictly before the month) score best, and trade only that config in
the month. The rule, not a person, picks; the joined picks form one daily series that was never fitted on its own months.
Score over the trailing window = t-stat of P&L per traded day (mean / sd * sqrt n), eligible only with >= 15 traded days,
worst day >= -3 % and peak margin <= Rs 1 lakh in the window. No eligible config -> no trade that month.
Inputs: opt_engine batch-sweep JSONs (--with-daily) or {name: rows} JSONs. Output results/hunt/round2_wf.json with the monthly
picks and the Rs 1 lakh score (research/r15/score.py) of the joined series from the first month with a full window.
Usage: python3 research/hunt/round2_wf.py FILE.json [...] --slot NAME=REGEX [--slot ...] [--window 18] [--out path]
"""
import collections, json, math, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r15"))
from score import load, score  # noqa: E402

CAP = 100_000


def tstat(rows):
    p = [r[1] for r in rows if r[1] != 0]
    if len(p) < 15:
        return None
    mu = sum(p) / len(p)
    sd = math.sqrt(sum((x - mu) ** 2 for x in p) / (len(p) - 1)) or 1e-9
    return mu / sd * math.sqrt(len(p))


def months_back(ym, w):
    y, m = divmod(ym, 100)
    k = y * 12 + m - 1 - w
    return (k // 12) * 100 + k % 12 + 1


def main():
    a = sys.argv[1:]
    opt = lambda k, v: a[a.index(k) + 1] if k in a else v
    w, out = int(opt("--window", 18)), opt("--out", os.path.join(HERE, "..", "..", "results/hunt/round2_wf.json"))
    slots = [s.split("=", 1) for i, s in enumerate(a) if i > 0 and a[i - 1] == "--slot"]
    files = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or not a[i - 1].startswith("--"))]
    series = {}
    for f in files:
        series.update(load(f))
    by_month = {n: collections.defaultdict(list) for n in series}
    for n, rows in series.items():
        for r in rows:
            by_month[n][int(r[0]) // 100].append(r)
    all_m = sorted({m for d in by_month.values() for m in d})
    joined, picks = [], []
    for ym in all_m:
        lo = months_back(ym, w)
        if lo < all_m[0]:
            continue
        for slot, rx in slots:
            best = None
            for n in series:
                if not re.search(rx, n):
                    continue
                win = [r for m, rs in by_month[n].items() if lo <= m < ym for r in rs]
                if not win or min(r[1] for r in win) < -0.03 * CAP or max(r[2] for r in win) > CAP:
                    continue
                t = tstat(win)
                if t is not None and (best is None or t > best[0]):
                    best = (t, n)
            picks.append([ym, slot, best[1] if best else None, round(best[0], 2) if best else None])
            if best:
                joined += by_month[best[1]].get(ym, [])
    agg = collections.defaultdict(lambda: [0.0, 0.0])
    for d, p, mg, *_ in joined:
        agg[d][0] += p
        agg[d][1] = max(agg[d][1], mg)
    rows = sorted([d, v[0], v[1]] for d, v in agg.items())
    res = {"window_months": w, "slots": dict(slots), "picks": picks, "score": score(rows, CAP),
           "score_from_2025": score([r for r in rows if r[0] >= 20250101], CAP), "daily": rows}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(res, open(out, "w"), indent=1)
    print(json.dumps({k: res[k] for k in ("window_months", "score", "score_from_2025")}, indent=1))


if __name__ == "__main__":
    main()
