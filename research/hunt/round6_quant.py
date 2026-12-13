#!/usr/bin/env python3
"""Round 6 quant spec round6_vix_runs.md (NIFTY, Python simulator, positions held overnight).

Day table (all at 15:15 = minute 359, so nothing after the entry is used):
  vix     India VIX at 15:15 (last 1-min bar starting <= 15:14, data/upstox/index/VIX_1min.parquet)
  run     signed count of consecutive same-sign 15:15-to-15:15 VIX changes ending today (+3 = three rises in a row)
  dvix    next session's VIX 15:15 minus today's (the outcome; not used by any rule)
precheck : results/hunt/round6_precheck.json (gates in the spec; IS days < 2025-01-01)
sim      : results/hunt/round6_sim.json {name: [[date, pnl, margin], ...]} and results/hunt/round6_summary.json (per trade)
Usage: python3 research/hunt/round6_quant.py precheck | sim     (needs data/sim and the VIX parquet)
"""
import json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
ROOT = os.path.join(HERE, "..", "..")
SPLIT, M = 20250101, 359


def vix_1515(path):
    import polars as pl
    v = pl.read_parquet(path).with_columns(pl.col("ts").dt.strftime("%Y%m%d").cast(pl.Int64).alias("d"),
                                           pl.col("ts").dt.strftime("%H%M").cast(pl.Int64).alias("hm"))
    v = v.filter(pl.col("hm") <= 1514).sort("ts").group_by("d").agg(pl.col("close").last())
    return {int(d): float(c) for d, c in v.iter_rows()}


def table(days, ctx, vix):
    dates = [int(d) for d in ctx.dates]
    rows = []
    for d in dates:
        ctx.date, ctx.day = d, days[d]
        S = ctx.spot(M)
        if S is None:
            continue
        rows.append({"date": d, "spot": S, "vix": vix.get(d)})
    for i, r in enumerate(rows):  # VIX run and next change
        if i + 1 < len(rows) and r["vix"] is not None and rows[i + 1]["vix"] is not None:
            r["dvix"] = rows[i + 1]["vix"] - r["vix"]
        run = 0
        for j in range(i, 0, -1):
            a, b = rows[j - 1]["vix"], rows[j]["vix"]
            if a is None or b is None or b == a:
                break
            s = 1 if b > a else -1
            if run and (run > 0) != (s > 0):
                break
            run += s
        r["run"] = run
    return rows


def tt(x):
    x = np.asarray(x, float)
    if len(x) < 3:
        return {"n": int(len(x)), "mean": round(float(x.mean()), 3) if len(x) else None, "t": None}
    return {"n": int(len(x)), "mean": round(float(x.mean()), 3), "t": round(float(x.mean() / (x.std(ddof=1) + 1e-12) * math.sqrt(len(x))), 2)}


def precheck(rows):
    out = {"vix_runs": {}}
    for name, lo, hi in (("is", 0, SPLIT), ("oos", SPLIT, 99999999)):
        sel = [r for r in rows if lo <= r["date"] < hi and "dvix" in r]
        blk = {"all": tt([r["dvix"] for r in sel])}
        for k in (2, 3, 4):
            blk[f"up{k}"] = tt([r["dvix"] for r in sel if r["run"] >= k])
            blk[f"down{k}"] = tt([r["dvix"] for r in sel if r["run"] <= -k])
        out["vix_runs"][name] = blk
    v = out["vix_runs"]["is"]
    out["vix_runs"]["sell_arm_pass"] = bool(v["up3"]["t"] is not None and v["up3"]["mean"] <= -0.3 and v["up3"]["t"] <= -2)
    out["vix_runs"]["buy_arm_pass"] = bool(v["down3"]["t"] is not None and v["down3"]["mean"] >= 0.2 and v["down3"]["t"] >= 2)
    return out


def strategies(rows):
    from round4_risk_sim import Base, LOT

    class Fly(Base):  # sell ATM CE+PE, buy wings, on the first expiry after the exit day
        def __init__(self, plan, wing=100, sl=2000, max_loss=3000):
            super().__init__("15:15", "15:15", sl, max_loss)
            self.p, self.wing = plan, wing

        def schedule(self, dates):
            return self.p

        def build(self, ctx, m, exit_date):
            es, k = [e for e in ctx.expiries if e > exit_date], ctx.atm(m)
            if not es or k is None:
                return False
            legs = [("CE", k, "S"), ("PE", k, "S"), ("CE", k + self.wing, "B"), ("PE", k - self.wing, "B")]
            px = [ctx.px(es[0], kk, o, m) for o, kk, _ in legs]
            if any(p is None for p in px) or (self.wing - (px[0] + px[1] - px[2] - px[3])) * LOT > self.max_loss:
                return False
            return self.open_all(ctx, es[0], legs, m)

    class Straddle(Base):  # buy ATM CE+PE on the first expiry after the exit day
        def __init__(self, plan, sl=2000):
            super().__init__("15:15", "15:15", sl, None)
            self.p = plan

        def schedule(self, dates):
            return self.p

        def build(self, ctx, m, exit_date):
            es, k = [e for e in ctx.expiries if e > exit_date], ctx.atm(m)
            if not es or k is None:
                return False
            return self.open_all(ctx, es[0], [("CE", k, "B"), ("PE", k, "B")], m)

    nxt = {rows[i]["date"]: rows[i + 1]["date"] for i in range(len(rows) - 1)}
    byd = {r["date"]: r for r in rows}
    up = {d: nxt[d] for d in nxt if byd[d]["run"] >= 3}
    dn = {d: nxt[d] for d in nxt if byd[d]["run"] <= -3}
    every = dict(nxt)
    return [("V6 fly after 3 VIX rises", lambda: Fly(up)), ("V6 fly every day", lambda: Fly(every)),
            ("V6 straddle after 3 VIX falls", lambda: Straddle(dn)), ("V6 straddle every day", lambda: Straddle(every))]


def main():
    import lib
    from engine import Ctx
    days, f = lib.load()
    dates = np.array(sorted(days), dtype=np.int64)
    rows = table(days, Ctx(days, f, dates), vix_1515(os.path.join(ROOT, "data/upstox/index/VIX_1min.parquet")))
    pre = precheck(rows)
    os.makedirs(os.path.join(ROOT, "results/hunt"), exist_ok=True)
    json.dump({"precheck": pre, "days": rows}, open(os.path.join(ROOT, "results/hunt/round6_precheck.json"), "w"), indent=1)
    print(json.dumps(pre, indent=1))
    if sys.argv[1:2] != ["sim"]:
        return
    from round4_risk_sim import per_trade, summary
    series, trades = {}, {}
    for nm, mk in strategies(rows):
        s = mk()
        r = lib.run(s, days, f)
        print(lib.line(nm, r), flush=True)
        series[nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
        trades[nm] = per_trade(r["daily"], s.entries)
    json.dump(series, open(os.path.join(ROOT, "results/hunt/round6_sim.json"), "w"))
    json.dump(summary(trades), open(os.path.join(ROOT, "results/hunt/round6_summary.json"), "w"), indent=1)


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    main()
