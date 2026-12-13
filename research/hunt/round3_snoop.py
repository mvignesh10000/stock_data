#!/usr/bin/env python3
"""Round 3 spec research/hunt/specs/round3_snooping_test.md: is the best trend-buy cell real or the luck of picking the
best of many? White's Reality Check and Hansen's SPA (consistent version) with the Politis-Romano stationary bootstrap,
over the whole sample, for every config whose name matches --match.

Daily P&L of each config on a common calendar of the days any config could trade (0 where it did not trade).
RC: V = max_k sqrt(n) mean_k; p = share of bootstrap max_k sqrt(n)(mean*_k - mean_k) >= V.
SPA_c: studentised, and configs with sqrt(n) mean_k / sd_k <= -sqrt(2 log log n) are not re-centred (Hansen 2005).
Also prints, for the best config, the per-trade Sharpe and the months of further trading needed for t = 2 at that Sharpe.
Usage: python3 research/hunt/round3_snoop.py FILE.json [...] --match REGEX [--block 4] [--boot 5000] [--out path]
"""
import json, math, os, re, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r15"))
from score import load  # noqa: E402


def stationary_idx(n, block, rng):
    idx = np.empty(n, dtype=np.int64)
    idx[0] = rng.integers(n)
    for t in range(1, n):
        idx[t] = rng.integers(n) if rng.random() < 1.0 / block else (idx[t - 1] + 1) % n
    return idx


def main():
    a = sys.argv[1:]
    opt = lambda k, v: a[a.index(k) + 1] if k in a else v
    rx, block, nboot = opt("--match", "."), float(opt("--block", 4)), int(opt("--boot", 5000))
    out = opt("--out", os.path.join(HERE, "..", "..", "results/hunt/round3_snoop.json"))
    files = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or not a[i - 1].startswith("--"))]
    series = {}
    for f in files:
        series.update({k: v for k, v in load(f).items() if re.search(rx, k)})
    names = sorted(series)
    dates = sorted({int(r[0]) for v in series.values() for r in v})
    di = {d: i for i, d in enumerate(dates)}
    X = np.zeros((len(dates), len(names)))
    for j, nm in enumerate(names):
        for r in series[nm]:
            X[di[int(r[0])], j] += r[1]
    n = len(dates)
    mu, sd = X.mean(0), X.std(0, ddof=1) + 1e-9
    V = math.sqrt(n) * mu.max()
    T = max((math.sqrt(n) * mu / sd).max(), 0.0)
    keep = math.sqrt(n) * mu / sd > -math.sqrt(2 * math.log(math.log(n)))
    rng = np.random.default_rng(7)
    rc = spa = 0
    for _ in range(nboot):
        m = X[stationary_idx(n, block, rng)].mean(0)
        rc += math.sqrt(n) * (m - mu).max() >= V
        spa += max((math.sqrt(n) * (m - mu * keep) / sd).max(), 0.0) >= T
    b = int(mu.argmax())
    tr = X[:, b][X[:, b] != 0]
    months = (dates[-1] // 10000 * 12 + dates[-1] // 100 % 100) - (dates[0] // 10000 * 12 + dates[0] // 100 % 100) + 1
    sr = tr.mean() / tr.std(ddof=1) if len(tr) > 1 else 0.0
    per_month = len(tr) / months
    need = (2 / sr) ** 2 if sr > 0 else float("inf")
    res = {"configs": len(names), "days": n, "best": names[b], "best_mean_per_day": round(float(mu[b]), 1),
           "best_t": round(float(math.sqrt(n) * mu[b] / sd[b]), 2), "reality_check_p": rc / nboot, "spa_c_p": spa / nboot,
           "best_trades": int(len(tr)), "best_sharpe_per_trade": round(float(sr), 3),
           "trades_needed_for_t2": None if math.isinf(need) else int(math.ceil(need)),
           "extra_months_needed": None if math.isinf(need) else round(max(need - len(tr), 0) / max(per_month, 1e-9), 1)}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(res, open(out, "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
