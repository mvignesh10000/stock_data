#!/usr/bin/env python3
"""Round 7 quant specs (NIFTY):
calendar : round7_calendar.md. Sell the ATM straddle on the nearest weekly, buy the same-strike straddle on the next weekly
           (1:1), Python simulator. Cells = hold x near tdte at entry:
             night   15:15 -> next session 09:20   tdte 2, 3, 4   (primary: night tdte 2)
             day     15:15 -> next session 15:15   tdte 2, 3
             session 09:20 -> 15:15 same day       tdte 1, 2, 3
           The near short is never open on its own expiry day. Stop: open P&L <= -Rs 2,000.
           Writes results/hunt/round7_calendar.json ({name: [[date, pnl, margin], ...]}) and round7_calendar_summary.json
           (per trade IS / OOS, SPA_c over the 8 cells on IS days).
volman   : round7_vol_managed.md. Moreira-Muir volatility timing on the round-3 trend-buy pick (opt_engine daily output
           results/hunt/raw/round7_trend_base.json from configs/hunt/round7_trend_base.jsonl). Trade only when
           rv20 <= sqrt(2) x median IS rv20 (that is c / var >= 0.5 with c = median IS variance, weights capped at 1 lot).
           Writes results/hunt/round7_vol_managed.json (base, managed, inverse control; IS / OOS).
Usage: python3 research/hunt/round7_quant.py calendar | volman      (needs data/sim; volman also the engine run)
"""
import json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
sys.path.insert(0, os.path.join(HERE, "..", "r15"))
sys.path.insert(0, HERE)
ROOT = os.path.join(HERE, "..", "..")
SPLIT = 20250101
CELLS = [("night", 2), ("night", 3), ("night", 4), ("day", 2), ("day", 3), ("session", 1), ("session", 2), ("session", 3)]


def calendar_strategy(hold, tdte):
    from round4_risk_sim import Base

    class Calendar(Base):
        def __init__(self):
            e, x = {"night": ("15:15", "09:20"), "day": ("15:15", "15:15"), "session": ("09:20", "15:15")}[hold]
            super().__init__(e, x, 2000, None)

        def schedule(self, dates):
            d = [int(x) for x in dates]
            if hold == "session":
                return {a: a for a in d}
            return {d[i]: d[i + 1] for i in range(len(d) - 1)}

        def build(self, ctx, m, exit_date):
            if len(ctx.expiries) < 2 or ctx.expiries[0] <= ctx.date or ctx.tdte(ctx.expiries[0]) != tdte:
                return False
            near, far, k = ctx.expiries[0], ctx.expiries[1], ctx.atm(m)
            if k is None or exit_date >= near:
                return False
            legs = [(o, k, "B") for o in ("CE", "PE")]
            for o, kk, sd in legs:
                if ctx.px(far, kk, o, m) is None or ctx.px(near, kk, o, m) is None:
                    return False
            for o in ("CE", "PE"):  # buys first
                if ctx.open(far, k, o, "B", 1, m, "r7") is None:
                    ctx.close_all(m, "unfilled")
                    return False
            for o in ("CE", "PE"):
                if ctx.open(near, k, o, "S", 1, m, "r7") is None:
                    ctx.close_all(m, "unfilled")
                    return False
            return True

    return Calendar()


def spa_is(series, nboot=3000, block=4.0):
    from round3_snoop import stationary_idx
    names = sorted(series)
    dates = sorted({d for v in series.values() for d, *_ in v if d < SPLIT})
    di = {d: i for i, d in enumerate(dates)}
    X = np.zeros((len(dates), len(names)))
    for j, nm in enumerate(names):
        for d, p, *_ in series[nm]:
            if d < SPLIT:
                X[di[d], j] += p
    n = len(dates)
    mu, sd = X.mean(0), X.std(0, ddof=1) + 1e-9
    T = max((math.sqrt(n) * mu / sd).max(), 0.0)
    keep = math.sqrt(n) * mu / sd > -math.sqrt(2 * math.log(math.log(n)))
    rng, hit = np.random.default_rng(7), 0
    for _ in range(nboot):
        m = X[stationary_idx(n, block, rng)].mean(0)
        hit += max((math.sqrt(n) * (m - mu * keep) / sd).max(), 0.0) >= T
    b = int((mu / sd).argmax())
    return {"cells": len(names), "is_days": n, "best": names[b], "best_is_t": round(float(math.sqrt(n) * mu[b] / sd[b]), 2), "spa_c_p": hit / nboot}


def halves(rows):
    from score import score
    out = {}
    for nm, lo, hi in (("is", 0, SPLIT), ("oos", SPLIT, 99999999)):
        sel = [r for r in rows if lo <= r[0] < hi]
        s = score(sel) if sel else {}
        x = np.array([r[1] for r in sel if r[1] != 0])
        t = round(float(x.mean() / (x.std(ddof=1) + 1e-9) * math.sqrt(len(x))), 2) if len(x) > 2 else None
        out[nm] = {k: s.get(k) for k in ("trades", "per_month_pct", "worst_day_pct", "worst_week_pct", "max_dd_pct", "peak_margin")} | {"t": t}
    return out


def calendar():
    import lib
    from round4_risk_sim import per_trade, summary
    days, f = lib.load()
    series, trades = {}, {}
    for hold, td in CELLS:
        nm = f"CAL {hold} tdte{td}"
        s = calendar_strategy(hold, td)
        r = lib.run(s, days, f)
        print(lib.line(nm, r), flush=True)
        series[nm] = [[int(d), round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
        trades[nm] = per_trade(r["daily"], s.entries)
    out = {"spa_is": spa_is(series), "cells": {k: halves(v) for k, v in series.items()}, "per_trade": summary(trades)}
    os.makedirs(os.path.join(ROOT, "results/hunt"), exist_ok=True)
    json.dump(series, open(os.path.join(ROOT, "results/hunt/round7_calendar.json"), "w"))
    json.dump(out, open(os.path.join(ROOT, "results/hunt/round7_calendar_summary.json"), "w"), indent=1)
    print(json.dumps(out["spa_is"]), json.dumps(out["cells"]["CAL night tdte2"]))


def volman():
    import lib
    from score import load
    _, f = lib.load()
    base = sorted([int(r[0]), r[1], r[2]] for r in next(iter(load(os.path.join(ROOT, "results/hunt/raw/round7_trend_base.json")).values())))
    traded = [r for r in base if r[1] != 0]
    rv = {d: (f.get(d) or {}).get("rv20") for d, *_ in base}
    med = float(np.median([rv[d] for d, *_ in traded if d < SPLIT and rv[d]]))
    thr = math.sqrt(2) * med
    managed = [r if rv[r[0]] and rv[r[0]] <= thr else [r[0], 0.0, 0] for r in base]
    inverse = [r if rv[r[0]] and rv[r[0]] > thr else [r[0], 0.0, 0] for r in base]
    out = {"is_median_rv20": round(med, 2), "threshold_rv20": round(thr, 2),
           "base": halves(base), "managed": halves(managed), "inverse": halves(inverse)}
    json.dump(out, open(os.path.join(ROOT, "results/hunt/round7_vol_managed.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    {"calendar": calendar, "volman": volman}[sys.argv[1]]()
