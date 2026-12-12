#!/usr/bin/env python3
"""Spec research/hunt/specs/quant_nontrading_fly.md: narrow NIFTY iron fly / condor held overnight, with the nights chosen
by the non-trading-period effect (Jones & Shemesh 2018) and an implied-vs-realised filter.

Entry `entry` (default 15:20) on day d, exit `exit_` on the next trading day. Short strikes ATM +/- `off` points, wings `wing`
points beyond the shorts. Contract: the nearest expiry AFTER the next trading day, so no short option is open at the start of
its expiry day (that would add the 2 % expiry-day ELM per short lot and break Rs 1 lakh).
nights: "nontrading" = the next trading day is 2+ calendar days away (weekends, holidays); "weekday" = 1 day away; "all".
vrp: trade only when India VIX (09:15 today) / RV20 >= vrp. vixspike: trade only when VIX rose >= vixspike points at today's open.
Skip when the structure's max loss (wing - credit) x 65 exceeds `max_loss` Rs.
The opt_engine (Rust) runs intraday days only, so overnight holds use the Python simulator (validated against it, research/sim).
Writes results/hunt/quant_night_fly.json ({name: [[date, pnl, margin], ...]}) for research/hunt/risk_overlay.py.
Usage: python3 research/hunt/quant_night_fly.py   (needs data/sim from research/sim/store.py and features.py)
"""
import datetime as dt, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
import lib
from lib import run, line, yearly, IDX, Strategy, LOT

ROOT = os.path.join(HERE, "..", "..")
OUT = os.path.join(ROOT, "results/hunt/quant_night_fly.json")


def cal_gap(a, b):
    f = lambda d: dt.date(d // 10000, d // 100 % 100, d % 100)
    return (f(b) - f(a)).days


class NightFly(Strategy):
    def __init__(self, nights="nontrading", off=0, wing=150, vrp=None, vixspike=None, entry="15:20", exit_="09:20", max_loss=3000):
        self.nights, self.off, self.wing, self.vrp, self.vixspike = nights, off, wing, vrp, vixspike
        self.me, self.mx, self.max_loss = IDX(entry), IDX(exit_), max_loss

    def on_minute(self, ctx, m):
        if ctx.legs:
            if ctx.legs[0].entry_date != ctx.date and m >= self.mx:
                ctx.close_all(m, "time")
            return
        if m != self.me:
            return
        i = ctx.didx[ctx.date]
        if i + 1 >= len(ctx.dates):
            return
        nxt = int(ctx.dates[i + 1])
        gap = cal_gap(ctx.date, nxt)
        if (self.nights == "nontrading" and gap < 2) or (self.nights == "weekday" and gap != 1):
            return
        f = ctx.f
        if self.vrp is not None and not (f.get("vix") and f.get("rv20") and f["vix"] / f["rv20"] >= self.vrp):
            return
        if self.vixspike is not None and not (f.get("vix_chg") is not None and f["vix_chg"] >= self.vixspike):
            return
        es = [e for e in ctx.expiries if e > nxt]
        if not es:
            return
        e, k = es[0], ctx.atm(m)
        legs = [("CE", k + self.off, "S"), ("PE", k - self.off, "S"),
                ("CE", k + self.off + self.wing, "B"), ("PE", k - self.off - self.wing, "B")]
        px = [ctx.px(e, kk, o, m) for o, kk, _ in legs]
        if any(p is None for p in px):
            return
        credit = px[0] + px[1] - px[2] - px[3]
        if (self.wing - credit) * LOT > self.max_loss:
            return
        for (o, kk, sd) in sorted(legs, key=lambda x: x[2]):  # buys first ("B" < "S")
            ctx.open(e, kk, o, sd, 1, m, "nf")


GRID = [(f"NF {n} off{o} w{w} vrp{v} x{x.replace(':', '')}", dict(nights=n, off=o, wing=w, vrp=v, exit_=x))
        for n in ("nontrading", "weekday", "all") for o in (0, 100) for w in (100, 150, 200)
        for v in (None, 1.2) for x in ("09:20", "10:15")]
GRID += [(f"NF spike{s} off{o} w150", dict(nights="all", off=o, wing=150, vixspike=s)) for s in (1.0, 2.0) for o in (0, 100)]


def main():
    days, f = lib.load()
    out = {}
    for nm, kw in GRID:
        r = run(NightFly(**kw), days, f)
        print(line(nm, r)); print("    ", yearly(r), flush=True)
        out[nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w"))


if __name__ == "__main__":
    main()
