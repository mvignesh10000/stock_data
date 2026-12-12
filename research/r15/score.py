#!/usr/bin/env python3
"""Round 15: score daily P&L series against a Rs 1 lakh account and the user's risk limits
(about 2 % per trade, stop the day at 2-3 %, cap the week at 5 %, aim for 3-5 % a month).

Input: a dict {name: [[yyyymmdd, pnl_rs, margin_rs, ...], ...]} (research/r13 and research/r15/narrow.py format), or an
opt_engine batch-sweep output run with --with-daily (rows [date, pnl, tdte, stops, exit_minute, margin, lots, traded]).
Usage: python3 research/r15/score.py FILE.json [--capital 100000]
"""
import collections, datetime as dt, json, sys

DAY_STOP, WEEK_STOP = 0.03, 0.05


def score(rows, capital=100_000):
    rows = sorted(rows)
    if not rows:
        return {}
    d0, d1 = (dt.datetime.strptime(str(int(rows[i][0])), "%Y%m%d") for i in (0, -1))
    months = max((d1 - d0).days / 30.44, 1.0)
    wk, mo, qt = collections.defaultdict(float), collections.defaultdict(float), collections.defaultdict(float)
    eq = pk = dd = 0.0
    for r in rows:
        x = dt.datetime.strptime(str(int(r[0])), "%Y%m%d")
        p = r[1]
        wk[x.isocalendar()[:2]] += p
        mo[(x.year, x.month)] += p
        qt[(x.year, (x.month - 1) // 3)] += p
        eq += p; pk = max(pk, eq); dd = max(dd, pk - eq)
    pnl = [r[1] for r in rows]
    margin = max(r[2] for r in rows)
    out = dict(
        trades=sum(p != 0 for p in pnl),
        per_month_pct=round(sum(pnl) / months / capital * 100, 2),
        worst_day_pct=round(min(pnl) / capital * 100, 2),
        days_below_day_stop=sum(p < -DAY_STOP * capital for p in pnl),
        worst_week_pct=round(min(wk.values()) / capital * 100, 2),
        weeks_below_week_stop=sum(v < -WEEK_STOP * capital for v in wk.values()),
        max_dd_pct=round(dd / capital * 100, 2),
        profitable_months=f"{sum(v > 0 for v in mo.values())}/{len(mo)}",
        profitable_quarters=f"{sum(v > 0 for v in qt.values())}/{len(qt)}",
        peak_margin=round(margin),
    )
    out["fits"] = bool(margin <= capital and out["days_below_day_stop"] == 0 and out["weeks_below_week_stop"] == 0)
    return out


def load(path):
    j = json.load(open(path))
    if isinstance(j, dict) and "results" in j:  # opt_engine batch-sweep
        return {str(r["id"]): [[d[0], d[1], d[5]] for d in r["daily"]] for r in j["results"] if r.get("status") == "SUCCESS"}
    return j


def table(series, capital=100_000):
    cols = ["per_month_pct", "worst_day_pct", "days_below_day_stop", "worst_week_pct", "weeks_below_week_stop", "max_dd_pct",
            "profitable_months", "profitable_quarters", "peak_margin", "fits"]
    print(f"{'strategy':28s} " + " ".join(f"{c[:12]:>12s}" for c in cols))
    res = {}
    for name, rows in series.items():
        s = res[name] = score(rows, capital)
        if s:
            print(f"{name[:28]:28s} " + " ".join(f"{str(s[c]):>12s}" for c in cols))
    return res


if __name__ == "__main__":
    cap = float(sys.argv[sys.argv.index("--capital") + 1]) if "--capital" in sys.argv else 100_000
    table(load(sys.argv[1]), cap)
