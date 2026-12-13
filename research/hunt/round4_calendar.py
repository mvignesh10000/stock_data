#!/usr/bin/env python3
"""Round 4 spec research/hunt/specs/round4_flow_calendar.md: money-flow calendar days (turn of the month, pre-holiday),
NIFTY. Part A (index pre-check, no costs) decides whether Part B (a bull put spread over those days) is run at all.

Turn of the month (Lakonishok & Smidt): trading days -1 (last of the month) to +3 (third of the next). The hold is close of day
-2 to close of day +3, i.e. the returns of days -1..+3. Pre-holiday: the trading day before a weekday market holiday
(next trading day more than one weekday away); hold close to next close.
Part B: at 15:20 sell the put `off` points below ATM and buy the put 50 points lower, nearest weekly expiring AFTER the exit day
(no short open on its own expiry day), skip when (50 - credit) x 65 > Rs 3,000; exit 15:20 on the exit day.
Writes results/hunt/round4_calendar.json ({"precheck": ..., name: rows}) for round2_score/risk_overlay style scoring.
Usage: python3 research/hunt/round4_calendar.py    (needs data/sim)
"""
import datetime as dt, json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
import lib
from lib import run, line, yearly, IDX, Strategy, LOT

ROOT = os.path.join(HERE, "..", "..")
SPLIT = 20250101


def ymd(d):
    return dt.date(d // 10000, d // 100 % 100, d % 100)


def windows(dates):
    """-> {entry_date: exit_date} for TOM and pre-holiday holds, and the set of 'flow days' (return days in the window)."""
    tom, hol = {}, {}
    for i in range(len(dates) - 1):
        a, b = ymd(dates[i]), ymd(dates[i + 1])
        if a.month != b.month and i >= 1 and i + 3 < len(dates):  # dates[i] is day -1
            tom[dates[i - 1]] = dates[i + 3]
        weekdays_between = sum(1 for k in range(1, (b - a).days) if (a + dt.timedelta(k)).weekday() < 5)
        if weekdays_between >= 1:
            hol[dates[i]] = dates[i + 1]
    return tom, hol


def precheck(days, dates):
    close = {d: float(days[d]["spot"][:, 3][~np.isnan(days[d]["spot"][:, 3])][-1]) for d in dates}
    tom, hol = windows(dates)
    ret = {dates[i]: (close[dates[i]] / close[dates[i - 1]] - 1) * 1e4 for i in range(1, len(dates))}
    di = {d: i for i, d in enumerate(dates)}
    tom_days = {dates[j] for e, x in tom.items() for j in range(di[e] + 1, di[x] + 1)}
    hol_days = {x for x in hol.values()}
    out = {}
    for name, S in (("tom", tom_days), ("preholiday", hol_days)):
        for half, lo, hi in (("is", 0, SPLIT), ("oos", SPLIT, 99999999), ("all", 0, 99999999)):
            a = np.array([v for d, v in ret.items() if lo <= d < hi and d in S])
            b = np.array([v for d, v in ret.items() if lo <= d < hi and d not in S])
            se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
            out[f"{name}_{half}"] = {"days": len(a), "mean_bp": round(float(a.mean()), 2), "other_mean_bp": round(float(b.mean()), 2),
                                     "diff_bp": round(float(a.mean() - b.mean()), 2), "t_diff": round(float((a.mean() - b.mean()) / se), 2)}
    return out, tom, hol


class FlowPut(Strategy):
    def __init__(self, holds, off=0):
        self.holds, self.off, self.m, self.exit_day = holds, off, IDX("15:20"), None

    def on_minute(self, ctx, m):
        if m != self.m:
            return
        if ctx.legs:
            if ctx.date == self.exit_day:
                ctx.close_all(m, "time")
            return
        x = self.holds.get(ctx.date)
        if x is None:
            return
        es = [e for e in ctx.expiries if e > x]
        if not es:
            return
        e, k = es[0], ctx.atm(m) - self.off
        ps, pb = ctx.px(e, k, "PE", m), ctx.px(e, k - 50, "PE", m)
        if ps is None or pb is None or (50 - (ps - pb)) * LOT > 3000:
            return
        self.exit_day = x
        ctx.open(e, k - 50, "PE", "B", 1, m, "fp")
        ctx.open(e, k, "PE", "S", 1, m, "fp")


def main():
    days, f = lib.load()
    dates = sorted(days)
    pre, tom, hol = precheck(days, dates)
    print(json.dumps(pre, indent=1))
    out = {"precheck": pre}
    for label, holds in (("tom", tom), ("preholiday", hol), ("both", {**tom, **hol})):
        for off in (0, 100):
            nm = f"FC {label} off{off}"
            r = run(FlowPut(holds, off), days, f)
            print(line(nm, r)); print("    ", yearly(r), flush=True)
            out[nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
    json.dump(out, open(os.path.join(ROOT, "results/hunt/round4_calendar.json"), "w"))


if __name__ == "__main__":
    main()
