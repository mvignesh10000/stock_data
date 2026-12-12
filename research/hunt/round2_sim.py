#!/usr/bin/env python3
"""Round-2 practitioner strategies (specs research/hunt/specs/round2_*.md) on the Python simulator.

  SAR   Supertrend(10,3) on 3-min Heikin-Ashi Nifty, 0.1 % confirm buffer, stop-and-reverse, always in a one-sided
        credit spread: put spread when long, call spread when short (Lemonn / Darshan Rathod, YouTube k3AtM-2gu90).
        Source trades monthly options; the store holds only this week (rank 0) and next week (rank 1), so `rank`
        picks the proxy and `roll` moves the spread to the next week when the held one has `roll` trading days left.
  MSTR  15-delta short strangle on 100-point strikes with Rs-2 wings for margin, held about a week and closed before
        its expiry week, with the source's two adjustments (Lemonn / Darshan Rathod, YouTube eljZrAZB0-A). Source
        trades the monthly contract from its first day to the third weekly expiry; the proxy enters next week's
        contract the day after a weekly expiry and closes it at 15:15 on this week's expiry day.
Output: results/hunt/round2_sim.json as {name: [[yyyymmdd, net_rs, margin_rs], ...]} (score with risk_overlay.py),
        plus results/hunt/round2_sar_signal.json: the SAR signal traded as 1 lot of spot points (no options, no costs),
        to tell whether the signal has any edge before option friction.
Usage: python3 research/hunt/round2_sim.py [SAR|MSTR ...] [--only NAME ...]   (resumes from the output file)
"""
import itertools, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)
from trader_sim import delta, line, load, run, yearly, IDX, LOT, Strategy  # noqa: E402

OUT = os.path.join(ROOT, "results/hunt/round2_sim.json")
SIG = os.path.join(ROOT, "results/hunt/round2_sar_signal.json")
EOD = IDX("15:15")


def ddelta(ctx, leg, m):
    """|delta| of an open leg from its own price, or None."""
    p, s = ctx.px(leg.expiry, leg.strike, leg.opt, m), ctx.spot(m)
    if p is None or s is None or p <= 0.05:
        return None
    T = (ctx.tdte(leg.expiry) + (374 - m) / 375) / 252
    return delta(s, leg.strike, T, p, leg.opt == "CE")


def otm100(ctx, e, opt, m):
    """OTM strikes on the 100-point grid with a price, nearest first."""
    ch, s = ctx.day["chains"].get(e), ctx.spot(m)
    if ch is None or s is None:
        return []
    ks = sorted((int(k) for k in ch["strikes"] if k % 100 == 0 and ((k > s) if opt == "CE" else (k < s))),
                key=lambda k: abs(k - s))
    return [k for k in ks if ctx.px(e, k, opt, m) is not None]


class SAR(Strategy):
    def __init__(self, buf=0.1, rank=1, width=600, credit=115, roll=1, atr=10, mult=3.0):
        self.buf, self.rank, self.width, self.credit, self.roll, self.n, self.k = buf / 100, rank, width, credit, roll, atr, mult
        self.ha = None          # previous HA (open, close)
        self.prev_c = None      # previous HA close, for true range
        self.rma = None         # ATR (Wilder)
        self.ub = self.lb = None
        self.trend = 0          # supertrend direction after the last bar: +1 / -1
        self.arm = None         # (direction, trigger level) waiting for the buffer
        self.pos = 0            # direction of the spread held
        self.bar = None         # current 3-min bar [o, h, l, c]
        self.sig = []           # (date, minute, direction, spot) of every executed flip

    def on_day(self, ctx):
        self.bar = None

    def _close_bar(self):
        o, h, l, c = self.bar
        hc = (o + h + l + c) / 4
        ho = (o + c) / 2 if self.ha is None else (self.ha[0] + self.ha[1]) / 2
        hh, hl = max(h, ho, hc), min(l, ho, hc)
        tr = hh - hl if self.prev_c is None else max(hh - hl, abs(hh - self.prev_c), abs(hl - self.prev_c))
        self.rma = tr if self.rma is None else (self.rma * (self.n - 1) + tr) / self.n
        mid = (hh + hl) / 2
        ub, lb = mid + self.k * self.rma, mid - self.k * self.rma
        if self.ub is not None:
            ub = ub if (ub < self.ub or self.prev_c > self.ub) else self.ub
            lb = lb if (lb > self.lb or self.prev_c < self.lb) else self.lb
            flip = 1 if (self.trend <= 0 and hc > self.ub) else -1 if (self.trend >= 0 and hc < self.lb) else 0
            if flip:  # the level the HA close crossed, plus / minus the buffer
                lvl = self.ub if flip > 0 else self.lb
                self.arm = (flip, lvl * (1 + flip * self.buf)) if flip != self.pos else None
                self.trend = flip
        self.ha, self.prev_c, self.ub, self.lb = (ho, hc), hc, ub, lb

    def _expiry(self, ctx):
        ex = [e for e in ctx.expiries if ctx.tdte(e) > self.roll]
        return ex[min(self.rank, len(ex) - 1)] if ex else None

    def _open(self, ctx, m):
        e = self._expiry(ctx)
        if e is None:
            return
        opt = "PE" if self.pos > 0 else "CE"
        best = None
        for k in otm100(ctx, e, opt, m):
            kh = k - self.width if opt == "PE" else k + self.width
            p, ph = ctx.px(e, k, opt, m), ctx.px(e, kh, opt, m)
            if ph is None:
                continue
            gap = abs(p - ph - self.credit)
            if best is None or gap < best[0]:
                best = (gap, k, kh)
        if best is not None:
            ctx.open(e, best[2], opt, "B", 1, m, "hedge")
            ctx.open(e, best[1], opt, "S", 1, m, "short")

    def on_minute(self, ctx, m):
        o, h, l, c = (float(x) for x in ctx.day["spot"][m])
        if self.bar is None or m % 3 == 0:
            if self.bar is not None:
                self._close_bar()
            self.bar = [o, h, l, c]
        else:
            self.bar = [self.bar[0], max(self.bar[1], h), min(self.bar[2], l), c]
        if m > EOD:
            return
        if self.arm and (c >= self.arm[1] if self.arm[0] > 0 else c <= self.arm[1]):
            self.pos, self.arm = self.arm[0], None
            ctx.close_all(m, "reverse")
            self._open(ctx, m)
            self.sig.append((ctx.date, m, self.pos, c))
        elif m == EOD and ctx.legs and ctx.tdte(ctx.legs[0].expiry) <= self.roll:
            ctx.close_all(m, "roll")
            self._open(ctx, m)
        elif m == EOD and self.pos and not ctx.legs:  # nothing priced at the flip: try again at the close
            self._open(ctx, m)


class MSTR(Strategy):
    def __init__(self, entry="09:30", d=0.15, wing=2.0, dbl=2.0, dmax=0.45, every=15, max_adj=3):
        self.e, self.d, self.wing, self.dbl, self.dmax, self.every, self.max_adj = IDX(entry), d, wing, dbl, dmax, every, max_adj
        self.go = False

    def on_day(self, ctx):
        i = ctx.didx[ctx.date]
        prev = int(ctx.dates[i - 1]) if i else None
        # enter on the first session after a weekly expiry (the source enters on the monthly's first day)
        self.go = not ctx.legs and prev is not None and prev in ctx.days[prev]["chains"] and len(ctx.expiries) >= 2

    def _short_by_delta(self, ctx, e, opt, target, m):
        s = ctx.spot(m)
        best = None
        for k in otm100(ctx, e, opt, m):
            p = ctx.px(e, k, opt, m)
            T = (ctx.tdte(e) + (374 - m) / 375) / 252
            dd = abs(delta(s, k, T, p, opt == "CE") - target)
            if best is None or dd < best[0]:
                best = (dd, k)
        return None if best is None else best[1]

    def _short_by_prem(self, ctx, e, opt, target, m):
        ks = otm100(ctx, e, opt, m)
        return min(ks, key=lambda k: abs(ctx.px(e, k, opt, m) - target)) if ks else None

    def _sell(self, ctx, e, opt, k, m):
        if k is not None:
            leg = ctx.open(e, k, opt, "S", 1, m, "short")
            if leg is not None:
                self.ref[id(leg)] = leg.entry

    def on_minute(self, ctx, m):
        if self.go and m == self.e:
            self.go, self.adj, self.ref = False, 0, {}
            e = ctx.expiries[1]
            kc, kp = self._short_by_delta(ctx, e, "CE", self.d, m), self._short_by_delta(ctx, e, "PE", self.d, m)
            wc, wp = ctx.strike_by_premium(e, "CE", self.wing, m), ctx.strike_by_premium(e, "PE", self.wing, m)
            if None in (kc, kp, wc, wp):
                return
            ctx.open(e, wc, "CE", "B", 1, m, "wing")
            ctx.open(e, wp, "PE", "B", 1, m, "wing")
            self._sell(ctx, e, "CE", kc, m)
            self._sell(ctx, e, "PE", kp, m)
            return
        if not ctx.legs:
            return
        e = ctx.legs[0].expiry
        if m >= EOD and ctx.tdte(e) <= 4 and ctx.expiries and ctx.tdte(ctx.expiries[0]) == 0:
            ctx.close_all(m, "cycle end")  # this week's expiry day: the held contract enters its last week
            return
        if m % self.every or m > EOD or self.adj >= self.max_adj:
            return
        shorts = [l for l in ctx.legs if l.side == "S"]
        info = [(l, ctx.px(l.expiry, l.strike, l.opt, m), ddelta(ctx, l, m)) for l in shorts]
        if any(p is None or dl is None for _, p, dl in info):
            return
        worst = max(info, key=lambda x: x[2]) if info else None
        if worst and worst[2] > self.dmax:  # adjustment 2: flatten both shorts, re-sell both at half the loser's price
            half = worst[1] / 2
            for l, _, _ in info:
                ctx.close(l, m, "adj2")
            self._sell(ctx, e, "CE", self._short_by_prem(ctx, e, "CE", half, m), m)
            self._sell(ctx, e, "PE", self._short_by_prem(ctx, e, "PE", half, m), m)
            self.adj += 1
            return
        for l, p, dl in info:
            if p >= self.dbl * self.ref.get(id(l), l.entry) and len(info) == 2:
                # adjustment 1: book the other (profitable) short, re-sell its side at the loser's current delta
                other = next(x for x in info if x[0] is not l)[0]
                ctx.close(other, m, "adj1")
                self._sell(ctx, e, other.opt, self._short_by_delta(ctx, e, other.opt, dl, m), m)
                self.ref[id(l)] = p
                self.adj += 1
                return


def grids():
    g = {}
    g["SAR"] = [(f"SAR r{r} w{w} c{c} b{b} roll{rl}", SAR, dict(rank=r, width=w, credit=c, buf=b, roll=rl))
                for r, w, c, b, rl in itertools.product((1, 0), (300, 600), (60, 115), (0.1, 0.2), (1,))]
    g["SAR"] += [("SAR r1 w600 c115 b0.1 roll3", SAR, dict(rank=1, width=600, credit=115, buf=0.1, roll=3))]
    g["MSTR"] = [(f"MSTR d{d} dmax{dm} adj{a} {e}", MSTR, dict(d=d, dmax=dm, max_adj=a, entry=e))
                 for d, dm, a, e in itertools.product((0.15, 0.10), (0.45, 0.35), (3, 0), ("09:30", "15:00"))]
    return g


def signal_stats(sig, name):
    """The SAR signal as 1 lot of spot points between flips (no costs): the edge the options have to carry."""
    tr = [(b[3] - a[3]) * a[2] * LOT for a, b in zip(sig, sig[1:])]
    w = [x for x in tr if x > 0]
    l = [-x for x in tr if x <= 0]
    return {"name": name, "flips": len(sig), "net_rs": round(sum(tr)), "pf": round(sum(w) / sum(l), 2) if l else None,
            "win_pct": round(100 * len(w) / len(tr)) if tr else None,
            "per_year": {y: round(sum(x for (a, _), x in zip(zip(sig, sig[1:]), tr) if a[0] // 10000 == y))
                         for y in sorted({s[0] // 10000 for s in sig})}}


if __name__ == "__main__":
    a = sys.argv[1:]
    only = set(a[a.index("--only") + 1:]) if "--only" in a else None
    fams = (a[:a.index("--only")] if only else a) or ["SAR", "MSTR"]
    out = json.load(open(OUT)) if os.path.exists(OUT) else {}
    sigs = json.load(open(SIG)) if os.path.exists(SIG) else {}
    days, f = load()
    for fam in fams:
        for name, cls, kw in grids()[fam]:
            if name in out or (only and name not in only):
                continue
            st = cls(**kw)
            r = run(st, days, f)
            print(line(name, r), "|", yearly(r), flush=True)
            out[name] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
            if fam == "SAR":
                sigs[name] = signal_stats(st.sig, name)
                print("  signal:", sigs[name], flush=True)
            os.makedirs(os.path.dirname(OUT), exist_ok=True)
            json.dump(out, open(OUT, "w"))
            json.dump(sigs, open(SIG, "w"))
