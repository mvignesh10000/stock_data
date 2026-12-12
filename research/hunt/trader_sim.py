#!/usr/bin/env python3
"""Trader-sourced strategies (specs research/hunt/specs/trader_*.md) on the Python simulator (research/sim/engine.py).

These need signals the Rust engine doesn't have (gap direction, opening-range breaks, underlying-% stops, delta strikes,
morning-trend side), so they run on the repo's own signal simulator, which uses the same fill/cost model as opt_engine.
Families:
  GNG   Gap-and-Go ITM/ATM option buying (u/curioussharma-007, r/IndiaAlgoTrading, Nov 2026), Williams leg dropped
  HC    hedged intraday delta condor with a Rs stop/target per lot (u/ProfessionalPark8990, r/IndiaAlgoTrading, 2026)
  UFLY  09:30 straddle with underlying-% stop/target, hold the survivor at cost (u/insomniaccapricorn, r/IndianStreetBets), as a fly
  ZH    expiry-day afternoon cheap OTM buying, "hero-zero" (r/NSEbets, r/IndiaAlgoTrading threads, 2026)
  TS    11:00 straddle, 30 % leg stops trailed 5 pts per 5 pts of decay, exit 14:30 (Quantsapp library), with wings
Output: results/hunt/trader_sim.json as {name: [[yyyymmdd, net_rs, margin_rs], ...]} (score with research/hunt/risk_overlay.py).
Usage: python3 research/hunt/trader_sim.py [GNG|HC|UFLY|ZH|TS ...] [--slip2] [--only NAME ...]
  default: all families; resumes from the output file. --slip2 doubles slippage (stress) and writes trader_sim_slip2.json;
  --only runs just the named configs (use it for the stress rerun of the in-sample picks).
"""
import itertools, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
from lib import load, line, yearly  # noqa: E402
import engine  # noqa: E402
from engine import IDX, LOT, Strategy, run  # noqa: E402

SLIP2 = "--slip2" in sys.argv
OUT = os.path.join(ROOT, "results/hunt/trader_sim_slip2.json" if SLIP2 else "results/hunt/trader_sim.json")
if SLIP2:
    engine.slip = lambda p: 2 * max(0.005 * p, 0.10)


def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, v, call):
    if T <= 0 or v <= 0:
        return max(0.0, S - K if call else K - S)
    d1 = (math.log(S / K) + 0.5 * v * v * T) / (v * math.sqrt(T))
    d2 = d1 - v * math.sqrt(T)
    return S * ncdf(d1) - K * ncdf(d2) if call else K * ncdf(-d2) - S * ncdf(-d1)


def delta(S, K, T, price, call):
    """|delta| from the option's own price (implied vol by bisection, r = 0)."""
    lo, hi = 0.01, 3.0
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if bs(S, K, T, mid, call) < price else (lo, mid)
    v = (lo + hi) / 2
    d1 = (math.log(S / K) + 0.5 * v * v * T) / (v * math.sqrt(T))
    return abs(ncdf(d1) - (0 if call else 1))


def strike_by_delta(ctx, e, opt, target, m):
    ch = ctx.day["chains"].get(e)
    s = ctx.spot(m)
    if ch is None or s is None:
        return None
    T = (ctx.tdte(e) + (374 - m) / 375) / 252
    best = None
    for k in ch["strikes"]:
        k = int(k)
        if (opt == "CE" and k <= s) or (opt == "PE" and k >= s):
            continue
        p = ctx.px(e, k, opt, m)
        if p is None or p <= 0.5:
            continue
        dd = abs(delta(s, k, T, p, opt == "CE") - target)
        if best is None or dd < best[0]:
            best = (dd, k)
    return None if best is None else best[1]


class GNG(Strategy):
    """Opening range = high/low of 1-min closes 09:15-09:45; trigger = first close beyond high+0.1W (CE) / low-0.1W (PE)
    between 09:46 and 12:00, in the gap's direction only (gap = 09:15 open vs previous 15:15 close). Stand down if the
    opposite band breaks first, if the previous 15:15 close was touched before the break, or if nothing breaks by 12:00.
    Buy the weekly option `itm` points in the money. Stop when a close is at or below max(entry x (1-sl), entry - cap/65);
    trail: once a close exceeds entry x (1+arm), exit when a close is <= (1-trail) x highest close; time exit."""

    def __init__(self, itm=150, sl=30, cap=0, arm=5, trail=20, skip=False, no_expiry=False, exit_="15:15"):
        self.itm, self.sl, self.cap, self.arm, self.trail, self.skip, self.no_expiry, self.x = itm, sl, cap, arm, trail, skip, no_expiry, IDX(exit_)
        self.closes = []

    def on_day(self, ctx):
        self.state, self.leg = None, None
        sp = ctx.day["spot"]
        i = ctx.didx[ctx.date]
        if i == 0:
            return
        pdy = ctx.days[int(ctx.dates[i - 1])]["spot"]
        ok = pdy[:, 3][pdy[:, 3] == pdy[:, 3]]
        pc = pdy[360, 3] if not math.isnan(pdy[360, 3]) else ok[-1]
        self.closes.append(float(pc))
        if math.isnan(sp[0, 0]) or not ctx.expiries:
            return
        self.pc, self.gap = float(pc), (float(sp[0, 0]) / float(pc) - 1) * 100
        if self.gap == 0 or (self.no_expiry and ctx.tdte(ctx.expiries[0]) == 0):
            return
        if self.skip and len(self.closes) >= 20 and 0.2 <= abs(self.gap) < 0.5:
            if self.closes[-1] >= 1.025 * sum(self.closes[-20:]) / 20:
                return
        self.state = "watch"

    def on_minute(self, ctx, m):
        if self.state == "watch" and 31 <= m <= 165:
            sp = ctx.day["spot"]
            c = sp[:31, 3]
            hi, lo = float(max(c)), float(min(c))
            w = hi - lo
            x = ctx.spot(m)
            up, dn = x > hi + 0.1 * w, x < lo - 0.1 * w
            if not (up or dn):
                if m == 165:
                    self.state = None
                return
            self.state = None
            if up != (self.gap > 0):
                return  # opposite band first
            if any(sp[k, 2] <= self.pc <= sp[k, 1] for k in range(m + 1)):
                return  # gap filled before the break
            opt = "CE" if up else "PE"
            atm = ctx.atm(m)
            k = atm - self.itm if up else atm + self.itm
            leg = ctx.open(ctx.expiries[0], k, opt, "B", 1, m, "gng")
            if leg:
                self.leg, self.peak, self.armed = leg, leg.entry, False
                self.stop = max(leg.entry * (1 - self.sl / 100), leg.entry - self.cap / LOT if self.cap else 0)
        elif self.leg is not None and self.leg in ctx.legs:
            p = ctx.px(self.leg.expiry, self.leg.strike, self.leg.opt, m)
            if p is None:
                return
            self.peak = max(self.peak, p)
            self.armed |= p > self.leg.entry * (1 + self.arm / 100)
            why = "SL" if p <= self.stop else ("TRAIL" if self.armed and p <= (1 - self.trail / 100) * self.peak else None)
            if why or m >= self.x:
                ctx.close(self.leg, m, why or "TIME")
                self.leg = None


class HC(Strategy):
    """Sell the `sd`-delta CE and PE, buy the `wd`-delta wings (wings first), at `entry`; exit everything when the open
    P&L reaches -sl or +tgt Rs per lot, else at 15:15. Trades only on the listed trading-days-to-expiry; vix=(lo, hi)
    keeps days whose 09:15 India VIX is inside the band."""

    def __init__(self, sd=0.20, wd=0.07, sl=250, tgt=300, tdte=(2, 3, 4), entry="09:50", vix=None):
        self.sd, self.wd, self.sl, self.tgt, self.tdte, self.e, self.vix = sd, wd, sl, tgt, tdte, IDX(entry), vix

    def on_day(self, ctx):
        self.on = False

    def on_minute(self, ctx, m):
        if m == self.e and ctx.expiries and ctx.tdte(ctx.expiries[0]) in self.tdte:
            v = ctx.f.get("vix")
            if self.vix and (v is None or not self.vix[0] <= v <= self.vix[1]):
                return
            e = ctx.expiries[0]
            ks = {o: (strike_by_delta(ctx, e, o, self.sd, m), strike_by_delta(ctx, e, o, self.wd, m)) for o in ("CE", "PE")}
            if any(a is None or b is None or a == b for a, b in ks.values()):
                return
            for o, (_, w) in ks.items():
                ctx.open(e, w, o, "B", 1, m, "wing")
            for o, (s, _) in ks.items():
                ctx.open(e, s, o, "S", 1, m, "short")
            self.on = True
        elif self.on and ctx.legs:
            pnl = ctx.open_pnl(m)
            if pnl <= -self.sl or pnl >= self.tgt or m >= IDX("15:15"):
                ctx.close_all(m, "SL" if pnl <= -self.sl else ("TGT" if pnl >= self.tgt else "TIME"))
                self.on = False


class UFLY(Strategy):
    """At `entry` sell ATM CE+PE and buy wings `w` points away. If NIFTY rises `sl`% from entry, close the call side
    (short + wing); if it falls `sl`%, close the put side; the surviving short then gets a stop at its entry premium.
    If NIFTY moves `tgt`% from entry, or at 15:15, close everything. Non-expiry days only (two shorts on expiry day
    need about 1.3 lakh)."""

    def __init__(self, entry="09:30", sl=0.25, tgt=0.625, w=200):
        self.e, self.sl, self.tgt, self.w = IDX(entry), sl, tgt, w

    def on_day(self, ctx):
        self.side = None

    def on_minute(self, ctx, m):
        if m == self.e and ctx.expiries and ctx.tdte(ctx.expiries[0]) >= 1:
            e, k = ctx.expiries[0], ctx.atm(m)
            if any(ctx.px(e, kk, o, m) is None for kk, o in ((k + self.w, "CE"), (k - self.w, "PE"), (k, "CE"), (k, "PE"))):
                return
            self.side = {"CE": [ctx.open(e, k + self.w, "CE", "B", 1, m), ctx.open(e, k, "CE", "S", 1, m)],
                         "PE": [ctx.open(e, k - self.w, "PE", "B", 1, m), ctx.open(e, k, "PE", "S", 1, m)]}
            self.s0 = ctx.spot(m)
        elif self.side and ctx.legs:
            mv = (ctx.spot(m) / self.s0 - 1) * 100
            if abs(mv) >= self.tgt or m >= IDX("15:15"):
                ctx.close_all(m, "TGT" if abs(mv) >= self.tgt else "TIME")
                self.side = None
                return
            for o, bad in (("CE", mv >= self.sl), ("PE", mv <= -self.sl)):
                legs = [l for l in self.side.get(o, []) if l in ctx.legs]
                if bad and legs:
                    for l in legs:
                        ctx.close(l, m, "USL")
                    for l in self.side["PE" if o == "CE" else "CE"]:
                        if l in ctx.legs and l.side == "S":
                            l.sl = l.entry  # survivor stop at cost

    def on_stop(self, ctx, legs, m):
        for l in legs:  # survivor stopped at cost -> drop its wing
            for side in (self.side or {}).values():
                if l in side:
                    for w in side:
                        if w in ctx.legs:
                            ctx.close(w, m, "wing out")


class ZH(Strategy):
    """Expiry day only. At `entry`, compare NIFTY with 09:20: 'fade' buys the option against the morning move (the
    verbatim hero-zero rule), 'trend' buys with it. Strike: OTM option with premium closest to `prem`. Stop 50 % of
    premium, target `tgt` x premium, time exit `exit_` (15:10 by default: the closing-auction change of Dec 2026 ends
    expiring index options at 15:30 with a 15:00-15:30 VWAP settlement)."""

    def __init__(self, side="fade", prem=15, entry="13:30", tgt=3.0, exit_="15:10"):
        self.sd, self.prem, self.e, self.tgt, self.x = side, prem, IDX(entry), tgt, IDX(exit_)

    def on_minute(self, ctx, m):
        if not ctx.expiries or ctx.tdte(ctx.expiries[0]) != 0:
            return
        if m == self.e:
            mv = ctx.spot(m) - ctx.spot(IDX("09:20"))
            if mv == 0:
                return
            opt = ("PE" if mv > 0 else "CE") if self.sd == "fade" else ("CE" if mv > 0 else "PE")
            e = ctx.expiries[0]
            k = ctx.strike_by_premium(e, opt, self.prem, m)
            leg = k and ctx.open(e, k, opt, "B", 1, m, "zh")
            if leg:
                leg.sl, leg.tgt = leg.entry * 0.5, leg.entry * self.tgt
        elif m >= self.x and ctx.legs:  # >=: a missing 1-min bar must not carry legs overnight
            ctx.close_all(m, "TIME")


class TS(Strategy):
    """At `entry` sell ATM CE+PE and buy wings `w` points away. Each short starts with a stop `sl`% above its entry;
    for every `step` points its premium falls below entry the stop moves down `step` points (whole steps only, never
    up). A stopped short takes its wing out with it. Everything left closes at `exit_`. `days`='nonexp' trades only
    days before expiry (two shorts on expiry day need about 1.3 lakh); 'all' is the source's every-day version; 'exp'
    expiry days only. w=0 trades the naked straddle (the source's form; diagnostics only, it doesn't fit 1 lakh)."""

    def __init__(self, entry="11:00", sl=30, step=5, w=200, exit_="14:30", days="nonexp"):
        self.e, self.sl, self.st, self.w, self.x, self.days = IDX(entry), sl, step, w, IDX(exit_), days

    def on_day(self, ctx):
        self.pairs, self.sl0 = {}, {}

    def on_minute(self, ctx, m):
        if m == self.e and ctx.expiries and {"all": True, "nonexp": ctx.tdte(ctx.expiries[0]) >= 1,
                                              "exp": ctx.tdte(ctx.expiries[0]) == 0}[self.days]:
            e, k = ctx.expiries[0], ctx.atm(m)
            if any(ctx.px(e, kk, o, m) is None for kk, o in ((k + self.w, "CE"), (k - self.w, "PE"), (k, "CE"), (k, "PE"))):
                return
            for o, kw in (("CE", k + self.w), ("PE", k - self.w)):
                wing = ctx.open(e, kw, o, "B", 1, m, "wing") if self.w else None
                short = ctx.open(e, k, o, "S", 1, m, "short")
                self.sl0[id(short)] = short.sl = short.entry * (1 + self.sl / 100)
                self.pairs[id(short)] = wing
        elif m >= self.x and ctx.legs:  # >=: a missing 1-min bar must not carry legs overnight
            ctx.close_all(m, "TIME")
        elif ctx.legs:
            for l in ctx.legs:
                if l.side == "S" and id(l) in self.sl0 and (p := ctx.px(l.expiry, l.strike, l.opt, m)) is not None:
                    l.sl = min(l.sl, self.sl0[id(l)] - self.st * max(0, math.floor((l.entry - p) / self.st)))

    def on_stop(self, ctx, legs, m):
        for l in legs:
            w = self.pairs.get(id(l))
            if w is not None and w in ctx.legs:
                ctx.close(w, m, "wing out")


def grids():
    g = {}
    g["GNG"] = [(f"GNG itm{i} sl{s} cap{c} skip{int(k)} noexp{int(n)}", GNG, dict(itm=i, sl=s, cap=c, skip=k, no_expiry=n))
                for i, s, c, k, n in itertools.product((150, 100, 50, 0), (30, 20), (0, 2500), (False, True), (False, True))]
    g["GNG"] += [(f"GNG itm{i} sl30 cap2500 trail{t} arm{a}", GNG, dict(itm=i, cap=2500, trail=t, arm=a))
                 for i, t, a in itertools.product((150, 50), (15, 30), (5, 15))]
    g["HC"] = [(f"HC d{sd} w{wd} sl{sl} tg{tg} t{''.join(map(str, td))} vix{vx[0] if vx else 0}", HC,
                dict(sd=sd, wd=wd, sl=sl, tgt=tg, tdte=td, vix=vx))
               for sd, wd, (sl, tg), td, vx in itertools.product((0.15, 0.20, 0.25), (0.05, 0.07), ((250, 300), (400, 300), (250, 500)),
                                                                 ((2, 3, 4), (1, 2, 3, 4)), (None, (13, 18)))]
    g["UFLY"] = [(f"UFLY {e} sl{s} tg{t} w{w}", UFLY, dict(entry=e, sl=s, tgt=t, w=w))
                 for e, s, t, w in itertools.product(("09:30", "10:15"), (0.25, 0.35), (0.625, 0.8), (100, 200))]
    g["ZH"] = [(f"ZH {sd} p{p} {e} t{t}", ZH, dict(side=sd, prem=p, entry=e, tgt=t))
               for sd, p, e, t in itertools.product(("fade", "trend"), (10, 20), ("13:00", "13:30", "14:00"), (3.0, 4.0))]
    g["TS"] = [(f"TS {e} sl{s} st{st} w{w} {d}", TS, dict(entry=e, sl=s, step=st, w=w, days=d))
               for e, s, st, w, d in itertools.product(("11:00", "10:00"), (30, 40), (5, 10), (200, 300), ("nonexp", "all"))]
    g["TS"].append(("TS 11:00 sl30 st5 w600 all", TS, dict(w=600, days="all")))  # nearest to the source's naked straddle
    return g


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x != "--slip2"]
    only = set(a[a.index("--only") + 1:]) if "--only" in a else None
    fams = [x for x in (a[:a.index("--only")] if only else a)] or ["GNG", "HC", "UFLY", "ZH", "TS"]
    out = json.load(open(OUT)) if os.path.exists(OUT) else {}
    days, f = load()
    for fam in fams:
        for name, cls, kw in grids()[fam]:
            if name in out or (only and name not in only):
                continue
            r = run(cls(**kw), days, f)
            print(line(name, r), "|", yearly(r), flush=True)
            out[name] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
            os.makedirs(os.path.dirname(OUT), exist_ok=True)
            json.dump(out, open(OUT, "w"))
