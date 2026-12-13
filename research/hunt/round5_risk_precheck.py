#!/usr/bin/env python3
"""Round 5 risk pre-checks (research/hunt/specs/round5_intraday_drift.md, round5_intraday_long_vol.md). No trades, no costs.

Per NIFTY session in the research/sim store, with E = the first expiry after today (so expiry days are reported apart):
  S0, S1   spot at 09:20 and 15:15; drift = S1 / S0 - 1 (the tradable part of the session)
  K        ATM at 09:20 (fixed for the day); gross P&L in Rs for 1 lot (65) of each long option held 09:20 -> 15:15:
           put = PE(K), call = CE(K), straddle = PE(K) + CE(K), strangle = PE(K-50) + CE(K+50)
  gap      today's 09:15 open / previous session's last close - 1 (report-only split, never used to pick anything)
Gates (fixed before any result) are printed and stored in results/hunt/round5_risk_precheck.json.
Usage: python3 research/hunt/round5_risk_precheck.py     (needs data/sim from research/sim)
"""
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
import lib  # noqa: E402
from lib import run, IDX, Strategy, LOT  # noqa: E402

ROOT = os.path.join(HERE, "..", "..")
OUT = os.path.join(ROOT, "results/hunt/round5_risk_precheck.json")
SPLIT = 20250101
M0, M1 = IDX("09:20"), IDX("15:15")
# Rough round-trip cost of one long option leg: 2 fills x engine slippage (0.5 % of a ~Rs 120 premium) + charges.
COST_LEG = 110


class Recorder(Strategy):
    def __init__(self):
        self.rows, self.prev_close, self.last, self.cur = [], None, None, None

    def on_day(self, ctx):
        self.cur, self.prev_close = None, self.last

    def on_minute(self, ctx, m):
        self.last = ctx.spot(m)
        if m == M0:
            s0, k = ctx.spot(m), ctx.atm(m)
            es = [e for e in ctx.expiries if e > ctx.date]
            if s0 is None or k is None or not es:
                return
            e = es[0]
            legs = {"pe": (e, k, "PE"), "ce": (e, k, "CE"), "pe1": (e, k - 50, "PE"), "ce1": (e, k + 50, "CE")}
            p0 = {n: ctx.px(*a, m) for n, a in legs.items()}
            if any(v is None for v in p0.values()):
                return
            op = float(ctx.day["spot"][0, 0])
            self.cur = dict(date=ctx.date, s0=s0, legs=legs, p0=p0, expiry_day=ctx.expiries[0] == ctx.date,
                            tdte=int(ctx.didx.get(e, -1) - ctx.didx[ctx.date]) if e in ctx.didx else None,
                            gap=(op / self.prev_close - 1) if self.prev_close else None)
        elif m == M1 and self.cur:
            c, s1 = self.cur, ctx.spot(m)
            p1 = {n: ctx.px(*a, m) for n, a in c["legs"].items()}
            if s1 is not None and all(v is not None for v in p1.values()):
                g = {n: (p1[n] - c["p0"][n]) * LOT for n in p1}
                self.rows.append(dict(date=c["date"], tdte=c["tdte"], expiry_day=c["expiry_day"], gap=c["gap"],
                                      drift=s1 / c["s0"] - 1, put=g["pe"], call=g["ce"], straddle=g["pe"] + g["ce"],
                                      strangle=g["pe1"] + g["ce1"]))
            self.cur = None

    def on_stop(self, ctx, legs, m):
        pass


def st(x):
    n = len(x)
    if n < 3:
        return dict(n=n)
    mu = sum(x) / n
    sd = math.sqrt(sum((v - mu) ** 2 for v in x) / (n - 1))
    return dict(n=n, mean=round(mu, 6 if abs(mu) < 1 else 1), t=round(mu / sd * math.sqrt(n), 2) if sd else None)


def block(rows, key):
    out = {"all": st([r[key] for r in rows]), "is": st([r[key] for r in rows if r["date"] < SPLIT]),
           "oos": st([r[key] for r in rows if r["date"] >= SPLIT])}
    out["by_year"] = {y: st([r[key] for r in rows if r["date"] // 10000 == y]) for y in sorted({r["date"] // 10000 for r in rows})}
    out["by_tdte"] = {d: st([r[key] for r in rows if r["tdte"] == d]) for d in sorted({r["tdte"] for r in rows if r["tdte"] is not None})}
    out["gap_up"] = st([r[key] for r in rows if r["gap"] is not None and r["gap"] > 0])
    out["gap_down"] = st([r[key] for r in rows if r["gap"] is not None and r["gap"] <= 0])
    return out


def gates(res):
    d, p, c, s = (res["non_expiry"][k] for k in ("drift", "put", "call", "straddle"))
    ok = lambda b, f: all(b[h].get("mean") is not None and f(b[h]) for h in ("is", "oos"))  # noqa: E731
    drift = (d["all"].get("t") or 0) <= -2 and ok(d, lambda x: x["mean"] < 0) \
        and ok(p, lambda x: x["mean"] > COST_LEG * 2) \
        and all((p[h].get("mean") or 0) > (c[h].get("mean") or 0) for h in ("is", "oos"))
    longvol = ok(s, lambda x: x["mean"] > COST_LEG * 2 * 2) and (s["is"].get("t") or 0) >= 2
    return {"drift_gate": bool(drift), "long_vol_gate": bool(longvol)}


def main():
    days, f = lib.load()
    rec = Recorder()
    run(rec, days, f)
    rows = rec.rows
    res = {}
    for name, sel in (("non_expiry", [r for r in rows if not r["expiry_day"]]), ("expiry_day", [r for r in rows if r["expiry_day"]])):
        res[name] = {k: block(sel, k) for k in ("drift", "put", "call", "straddle", "strangle")}
    res["gates"] = gates(res)
    res["cost_leg_rs"] = COST_LEG
    for k in ("drift", "put", "call", "straddle", "strangle"):
        b = res["non_expiry"][k]
        print(f"non-expiry {k:9s} all {b['all']}  is {b['is']}  oos {b['oos']}")
    print("gates", res["gates"])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, "w"), indent=1)


if __name__ == "__main__":
    main()
