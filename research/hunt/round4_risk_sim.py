#!/usr/bin/env python3
"""Round 4 risk specs (research/hunt/specs/round4_event_crush.md, round4_turn_of_month.md), Python simulator (research/sim),
because both hold positions overnight, which opt_engine does not.

EventFly: a narrow NIFTY iron fly (sell ATM CE + PE, buy wings +/- `wing`) on the next expiry after the exit day, so no short
  is open on its own expiry day. Kinds from research/hunt/round4_events.csv:
  "india" (rbi, budget, election: announced in Indian hours): enter `entry` on the event session, exit `exit_` same day;
  "fomc" (US decision after the Indian close): enter 15:15 on the last session <= the US decision date, exit next session.
  Skipped when the structure's max loss (wing - credit) x 65 exceeds `max_loss`. Optional overall stop `sl` on open P&L.
  control=True runs the same trade 5 sessions earlier (else 5 later) on a date with no event within 2 sessions.
TomSpread: bullish defined-risk spread over the turn of the month. Enter 15:15 on the last session of the month (T-1),
  exit 15:15 `hold` sessions later. "pcs" sells the PE `off` points below ATM and buys the PE `width` lower; "cds" buys
  the ATM CE and sells the CE `width` higher. Next expiry after the exit day. control=True enters 10 sessions after T-1.

Writes results/hunt/round4_risk_sim.json ({name: [[date, pnl, margin], ...]}, for risk_overlay.py) and
results/hunt/round4_risk_summary.json (per-trade event vs control). With --index CSV (date,close daily NIFTY 50, oldest
first, e.g. from niftyindices.com), also runs the long-history turn-of-month check on the index.
Usage: python3 research/hunt/round4_risk_sim.py [--index nifty50_daily.csv]   (needs data/sim from research/sim)
"""
import csv, datetime as dt, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
import lib  # noqa: E402
from lib import run, line, yearly, IDX, Strategy, LOT  # noqa: E402

ROOT = os.path.join(HERE, "..", "..")
SPLIT = 20250101
INDIA = {"rbi", "budget", "election"}


def events():
    out = {"india": set(), "fomc": set()}
    for r in csv.reader(l for l in open(os.path.join(HERE, "round4_events.csv")) if not l.startswith("#")):
        if r and r[1] in INDIA:
            out["india"].add(int(r[0]))
        elif r and r[1] == "fomc":
            out["fomc"].add(int(r[0]))
    return out


def schedule(kind, dates, control):
    """-> {entry_date: exit_date} for the kind, on dates in the store."""
    ev, idx = events()[kind], {d: i for i, d in enumerate(dates)}
    trades = {}
    for e in sorted(ev):
        if kind == "india":
            if e not in idx:
                continue
            i, j = idx[e], idx[e]
        else:
            i = max((k for k, d in enumerate(dates) if d <= e), default=None)
            if i is None or i + 1 >= len(dates):
                continue
            j = i + 1
        trades[i] = j
    allev = set().union(*events().values())
    busy = {k for i, j in trades.items() for k in range(i - 2, j + 3)}
    busy |= {k for k, d in enumerate(dates) if any(abs(k - idx[e]) <= 2 for e in allev if e in idx)}
    if control:
        moved = {}
        for i, j in trades.items():
            for s in (-5, 5):
                if 0 <= i + s and j + s < len(dates) and not ({i + s, j + s} & busy):
                    moved[i + s] = j + s
                    break
        trades = moved
    return {int(dates[i]): int(dates[j]) for i, j in trades.items()}


class Base(Strategy):
    def __init__(self, entry, exit_, sl, max_loss):
        self.me, self.mx, self.sl, self.max_loss = IDX(entry), IDX(exit_), sl, max_loss
        self.plan, self.exit_date, self.entries = None, None, []

    def build(self, ctx, m, exit_date):
        raise NotImplementedError

    def on_minute(self, ctx, m):
        if self.plan is None:
            self.plan = self.schedule(ctx.dates)
        if ctx.legs:
            if self.sl and ctx.open_pnl(m) <= -self.sl:
                ctx.close_all(m, "SL")
            elif ctx.date >= self.exit_date and m >= self.mx:
                ctx.close_all(m, "time")
            return
        if m == self.me and ctx.date in self.plan and self.build(ctx, m, self.plan[ctx.date]):
            self.exit_date = self.plan[ctx.date]
            self.entries.append(ctx.date)

    def open_all(self, ctx, e, legs, m):
        for o, k, sd in sorted(legs, key=lambda x: x[2]):  # buys first ("B" < "S")
            if ctx.open(e, k, o, sd, 1, m, "r4") is None:
                ctx.close_all(m, "unfilled")
                return False
        return True


class EventFly(Base):
    def __init__(self, kind, wing=150, entry="09:25", exit_="11:30", sl=None, max_loss=2800, control=False):
        super().__init__("15:15" if kind == "fomc" else entry, exit_, sl, max_loss)
        self.kind, self.wing, self.control = kind, wing, control

    def schedule(self, dates):
        return schedule(self.kind, list(map(int, dates)), self.control)

    def build(self, ctx, m, exit_date):
        es, k = [e for e in ctx.expiries if e > exit_date], ctx.atm(m)
        if not es or k is None:
            return False
        legs = [("CE", k, "S"), ("PE", k, "S"), ("CE", k + self.wing, "B"), ("PE", k - self.wing, "B")]
        px = [ctx.px(es[0], kk, o, m) for o, kk, _ in legs]
        if any(p is None for p in px) or (self.wing - (px[0] + px[1] - px[2] - px[3])) * LOT > self.max_loss:
            return False
        return self.open_all(ctx, es[0], legs, m)


class TomSpread(Base):
    def __init__(self, struct="pcs", width=50, off=0, hold=3, sl=None, max_loss=2800, control=False):
        super().__init__("15:15", "15:15", sl, max_loss)
        self.struct, self.width, self.off, self.hold, self.control = struct, width, off, hold, control

    def schedule(self, dates):
        dates = list(map(int, dates))
        last = [i for i in range(len(dates) - 1) if dates[i] // 100 != dates[i + 1] // 100]
        s = 10 if self.control else 0
        return {dates[i + s]: dates[i + s + self.hold] for i in last if i + s + self.hold < len(dates)}

    def build(self, ctx, m, exit_date):
        es, k = [e for e in ctx.expiries if e > exit_date], ctx.atm(m)
        if not es or k is None:
            return False
        if self.struct == "pcs":
            legs = [("PE", k - self.off, "S"), ("PE", k - self.off - self.width, "B")]
            p = [ctx.px(es[0], kk, o, m) for o, kk, _ in legs]
            risk = None if None in p else (self.width - (p[0] - p[1])) * LOT
        else:
            legs = [("CE", k, "B"), ("CE", k + self.width, "S")]
            p = [ctx.px(es[0], kk, o, m) for o, kk, _ in legs]
            risk = None if None in p else (p[0] - p[1]) * LOT
        if risk is None or risk > self.max_loss:
            return False
        return self.open_all(ctx, es[0], legs, m)


def grid():
    g = []
    for c in (False, True):
        t = " ctl" if c else ""
        g += [(f"EV india w{w} e{e.replace(':', '')} x{x.replace(':', '')} sl{s or 0}{t}",
               lambda w=w, e=e, x=x, s=s, c=c: EventFly("india", w, e, x, s, control=c))
              for w in (100, 150, 200) for e in ("09:25", "09:45") for x in ("10:30", "11:30", "15:15") for s in (None, 1500)]
        g += [(f"EV fomc w{w} x{x.replace(':', '')} sl{s or 0}{t}", lambda w=w, x=x, s=s, c=c: EventFly("fomc", w, exit_=x, sl=s, control=c))
              for w in (100, 150, 200) for x in ("09:20", "09:45", "10:30") for s in (None, 1500)]
        g += [(f"TOM pcs w{w} off{o} h{h}{t}", lambda w=w, o=o, h=h, c=c: TomSpread("pcs", w, o, h, control=c))
              for w in (50, 100) for o in (0, 100) for h in (1, 3)]
        g += [(f"TOM cds w{w} h{h}{t}", lambda w=w, h=h, c=c: TomSpread("cds", w, 0, h, control=c)) for w in (50, 100) for h in (1, 3)]
    return g


def per_trade(daily, entries):
    """Net Rs per trade: daily P&L summed from each entry date up to the next one."""
    out, k = [], -1
    for d, p, *_ in sorted(daily):
        while k + 1 < len(entries) and d >= entries[k + 1]:
            k += 1
            out.append([entries[k], 0.0])
        if k >= 0:
            out[-1][1] += p
    return out


def tstat(x):
    n = len(x)
    if n < 3:
        return None
    m = sum(x) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in x) / (n - 1))
    return round(m / sd * math.sqrt(n), 2) if sd else None


def summary(trades):
    res = {}
    for name, tr in trades.items():
        if name.endswith(" ctl"):
            continue
        ctl = trades.get(name + " ctl", [])
        row = {}
        for blk, lo, hi in (("all", 0, 99999999), ("is", 0, SPLIT), ("oos", SPLIT, 99999999)):
            a = [p for d, p in tr if lo <= d < hi]
            b = [p for d, p in ctl if lo <= d < hi]
            row[blk] = dict(n=len(a), mean=round(sum(a) / len(a)) if a else None, t=tstat(a), worst=round(min(a)) if a else None,
                            ctl_n=len(b), ctl_mean=round(sum(b) / len(b)) if b else None,
                            diff=round(sum(a) / len(a) - sum(b) / len(b)) if a and b else None)
        res[name] = row
    return res


def tom_index(path):
    """Long-history check: close T-1 -> close T+h (h = 1, 3) vs every h-session window; halves split at 2013."""
    rows = [(int(r[0].replace("-", "")), float(r[1])) for r in csv.reader(open(path)) if r and r[0][:1].isdigit()]
    rows.sort()
    d, c = [r[0] for r in rows], [r[1] for r in rows]
    out = {}
    for h in (1, 3):
        for lo, hi in ((0, 20130101), (20130101, 99999999)):
            tom = [c[i + h] / c[i] - 1 for i in range(len(d) - h) if lo <= d[i] < hi and d[i] // 100 != d[i + 1] // 100]
            base = [c[i + h] / c[i] - 1 for i in range(len(d) - h) if lo <= d[i] < hi]
            if not tom:
                continue
            out[f"h{h} {lo // 10000 or 'start'}-{hi // 10000 if hi < 99999999 else 'end'}"] = dict(
                n=len(tom), tom_mean_pct=round(100 * sum(tom) / len(tom), 3), t=tstat(tom),
                all_windows_mean_pct=round(100 * sum(base) / len(base), 3))
    for k, v in out.items():
        print(f"TOM index {k}: {v}")
    return out


def main():
    summ = {}
    if "--index" in sys.argv:
        summ["tom_index"] = tom_index(sys.argv[sys.argv.index("--index") + 1])
    days, f = lib.load()
    series, trades = {}, {}
    for nm, mk in grid():
        s = mk()
        r = run(s, days, f)
        print(line(nm, r)); print("    ", yearly(r), flush=True)
        series[nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
        trades[nm] = per_trade(r["daily"], s.entries)
    summ["event_vs_control"] = summary(trades)
    os.makedirs(os.path.join(ROOT, "results/hunt"), exist_ok=True)
    json.dump(series, open(os.path.join(ROOT, "results/hunt/round4_risk_sim.json"), "w"))
    json.dump(summ, open(os.path.join(ROOT, "results/hunt/round4_risk_summary.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
