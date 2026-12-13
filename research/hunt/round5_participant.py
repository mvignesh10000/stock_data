#!/usr/bin/env python3
"""Round 5 (specs research/hunt/specs/round5_fii_positioning.md, round5_client_crowding.md): NSE participant-wise
open interest in index futures as a daily positioning signal, traded as rolled credit spreads.

Data: NSE publishes fao_participant_oi_DDMMYYYY.csv after each session (contracts held by Client, DII, FII, Pro).
  fetch  downloads one file per trading day (dates from data/r13/idx_daily.parquet, 2016 on) into
         data/hunt/participant_oi/ (git-ignored), skipping files already there. It stops after 25 failures in a row,
         which means the host is unreachable from this environment: report that, do not look for a mirror.
Signals use day t's file (published after the close) and trade at 15:20 on day t+1; exits are fixed holds in trading days.
  FII_EXT   FII long % = long / (long + short) index-futures contracts, 5-day mean, against its trailing 250-day
            distribution: below the 10th percentile -> long (short covering). No short arm: the two sources disagree on
            what a crowded FII long means, so it is not traded.
  FII_FLIP  FII net (long - short) crosses from <= 0 to > 0 -> long; from >= 0 to < 0 -> short.
  FII_SER   FII long / short ratio < 0.15 on the first trading day of a monthly F&O series -> long to the series end
            (the rule HDFC Securities cites; series end = last Thursday of the month to Aug 2025, last Tuesday from
            Sep 2025, moved to the previous trading day when that is a holiday).
  CLI_EXT   Client (retail) long % extremes, contrarian: above the 90th percentile -> short, below the 10th -> long.
Part A, index check: points and % per trade at 15:20 closes, halves 2016-20 / 2021-26, random-hold drift control.
Part B, options: round4_daily.Daily (ps50, ps100, ps50otm1 credit spreads, Rs 2,000 trade stop, weekly roll).
Output: results/hunt/round5_participant_index.json, results/hunt/round5_participant.json ({name: [[d, net, margin]]}).
Usage: python3 research/hunt/round5_participant.py fetch | A | B
"""
import csv, datetime as dt, io, json, math, os, sys, time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
import round4_daily as r4  # noqa: E402

DATA = os.path.join(ROOT, "data/hunt/participant_oi")
OUT_A = os.path.join(ROOT, "results/hunt/round5_participant_index.json")
OUT_B = os.path.join(ROOT, "results/hunt/round5_participant.json")
URL = "https://nsearchives.nseindia.com/content/nsccl/fao_participant_oi_{}.csv"
START = 20160101


# ---------------------------------------------------------------- data
def trading_days():
    return [d for d, _ in r4.closes() if d >= START]


def fetch():
    import requests
    os.makedirs(DATA, exist_ok=True)
    s = requests.Session()
    s.headers.update({"User-Agent": "Mozilla/5.0", "Accept": "text/csv,*/*", "Referer": "https://www.nseindia.com/"})
    fails = got = 0
    for d in trading_days():
        fn = os.path.join(DATA, f"{d}.csv")
        if os.path.exists(fn):
            continue
        tag = f"{d % 100:02d}{d // 100 % 100:02d}{d // 10000}"
        try:
            r = s.get(URL.format(tag), timeout=20)
            ok = r.status_code == 200 and b"Client" in r.content[:600]
        except Exception as e:  # noqa: BLE001
            ok, r = False, e
        if ok:
            open(fn, "wb").write(r.content)
            fails, got = 0, got + 1
        else:
            fails += 1
            print(d, "failed:", getattr(r, "status_code", r), flush=True)
            if fails >= 25:
                sys.exit("25 failures in a row: the NSE archive is unreachable from here. Report it; do not use a mirror.")
        time.sleep(0.4)
    print("downloaded", got, "files into", DATA)


def parse(fn):
    """-> {participant: (index fut long, index fut short)}"""
    rows = list(csv.reader(io.StringIO(open(fn, encoding="utf-8", errors="ignore").read())))
    hi = next(i for i, r in enumerate(rows) if r and r[0].strip().lower().startswith("client type"))
    hdr = [h.strip().lower() for h in rows[hi]]
    il, ish = hdr.index("future index long"), hdr.index("future index short")
    out = {}
    for r in rows[hi + 1:]:
        if len(r) > ish and r[0].strip():
            out[r[0].strip().upper()] = (float(r[il].replace(",", "")), float(r[ish].replace(",", "")))
    return out


def table():
    """-> sorted [(date, fii_long, fii_short, client_long, client_short)] for the files on disk."""
    t = []
    for f in sorted(os.listdir(DATA)) if os.path.isdir(DATA) else []:
        try:
            p = parse(os.path.join(DATA, f))
            t.append((int(f[:8]), *p["FII"], *p["CLIENT"]))
        except (StopIteration, KeyError, ValueError):
            print("unreadable", f, flush=True)
    if len(t) < 300:
        sys.exit(f"only {len(t)} participant files in {DATA}: run `fetch` first")
    return t


# ---------------------------------------------------------------- signals
def series_ends(days):
    """Monthly expiry per month: last Thursday (to Aug 2025) or last Tuesday (from Sep 2025), else the trading day before."""
    ds, out = set(days), set()
    for y in range(days[0] // 10000, days[-1] // 10000 + 1):
        for m in range(1, 13):
            wd = 3 if (y, m) <= (2025, 8) else 1
            d = dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(1)
            while d.weekday() != wd:
                d -= dt.timedelta(1)
            k = d.year * 10000 + d.month * 100 + d.day
            while k not in ds and d.month == m and k > days[0]:
                d -= dt.timedelta(1)
                k = d.year * 10000 + d.month * 100 + d.day
            if k in ds:
                out.add(k)
    return out


def pct_rank(x, i, n=250):
    w = x[max(0, i - n):i]
    w = w[~np.isnan(w)]
    return None if len(w) < 120 or np.isnan(x[i]) else float(np.mean(w < x[i]) * 100)


def mk_trades(days, pos, sig_days, hold):
    """sig_days: [(signal_date, dir)] -> [(entry, exit, dir, c0, c1)] entered at the next day's 15:20, held `hold`
    trading days (hold=None: to the next series end), one trade at a time."""
    di, cl = {d: i for i, d in enumerate(days)}, dict(pos)
    ends = sorted(series_ends(days))
    out, busy_to = [], 0
    for d, sg in sig_days:
        i = di.get(d)
        if i is None or i + 1 >= len(days) or days[i + 1] <= busy_to:
            continue
        e = days[i + 1]
        if hold is None:
            x = next((k for k in ends if k > e), None)
        else:
            x = days[i + 1 + hold] if i + 1 + hold < len(days) else None
        out.append((e, x, sg, cl[e], cl[x] if x else cl[days[-1]]))
        busy_to = x or days[-1]
    return out


def rules(tab, cl):
    days = [d for d, _ in cl]
    have = {d: v for d, *v in tab}
    x = np.array([[*have[d]] if d in have else [np.nan] * 4 for d in days])
    fl = x[:, 0] / (x[:, 0] + x[:, 1]) * 100
    cl_ = x[:, 2] / (x[:, 2] + x[:, 3]) * 100
    sm = lambda a: np.array([np.nanmean(a[max(0, i - 4):i + 1]) if not np.isnan(a[i]) else np.nan for i in range(len(a))])
    fl5, cl5 = sm(fl), sm(cl_)
    net = x[:, 0] - x[:, 1]
    ends = series_ends(days)
    starts = {days[i + 1] for i, d in enumerate(days[:-1]) if d in ends}

    def ext(a, short_high):
        s = []
        for i, d in enumerate(days):
            r = pct_rank(a, i)
            if r is None:
                continue
            if r <= 10:
                s.append((d, 1))
            elif r >= 90 and short_high:
                s.append((d, -1))
        return s

    flip = [(days[i], 1 if net[i] > 0 else -1) for i in range(1, len(days))
            if not (np.isnan(net[i]) or np.isnan(net[i - 1])) and ((net[i - 1] <= 0 < net[i]) or (net[i - 1] >= 0 > net[i]))]
    ser = [(d, 1) for i, d in enumerate(days) if d in starts and not np.isnan(x[i, 1]) and x[i, 1] > 0 and x[i, 0] / x[i, 1] < 0.15]
    out = []
    for h in (5, 20):
        out.append((f"FII_EXT h{h}", mk_trades(days, cl, ext(fl5, False), h)))
        out.append((f"FII_FLIP h{h}", mk_trades(days, cl, flip, h)))
        out.append((f"CLI_EXT h{h}", mk_trades(days, cl, ext(cl5, True), h)))
    out.append(("FII_SER series", mk_trades(days, cl, ser, None)))
    return out


# ---------------------------------------------------------------- parts
def part_a(cl, rs):
    di = {d: i for i, (d, _) in enumerate(cl)}
    c = np.array([v for _, v in cl])
    drift = float(np.mean(np.diff(c) / c[:-1]) * 100)
    out = {"closes": [cl[0][0], cl[-1][0]], "drift_pct_per_day": round(drift, 4)}
    for nm, tr in rs:
        rows = [(e, sg, di[x] - di[e], sg * (c1 / c0 - 1) * 100, sg * (c1 - c0)) for e, x, sg, c0, c1 in tr if x]
        res = {}
        for key, f in (("all", lambda r: True), ("long", lambda r: r[1] > 0), ("short", lambda r: r[1] < 0),
                       ("2016-20", lambda r: r[0] < 20210101), ("2021-26", lambda r: r[0] >= 20210101),
                       ("2025-26", lambda r: r[0] >= 20250101)):
            z = [r for r in rows if f(r)]
            if not z:
                continue
            pct = [r[3] for r in z]
            exc = [r[3] - r[1] * drift * r[2] for r in z]
            res[key] = {"n": len(z), "mean_pct": round(float(np.mean(pct)), 3), "mean_pts": round(float(np.mean([r[4] for r in z])), 1),
                        "excess_pct": round(float(np.mean(exc)), 3), "t": r4.tstat(pct), "t_excess": r4.tstat(exc),
                        "win_pct": round(100 * float(np.mean([p > 0 for p in pct]))), "worst_pct": round(float(min(pct)), 2),
                        "hold_days": round(float(np.mean([r[2] for r in z])), 1)}
        out[nm] = res
        print(nm, {k: res[k] for k in ("all", "2016-20", "2021-26") if k in res}, flush=True)
    json.dump(out, open(OUT_A, "w"), indent=1)


def part_b(cl, rs):
    days, f = r4.load()
    out = json.load(open(OUT_B)) if os.path.exists(OUT_B) else {}
    meta = out.setdefault("_meta", {})
    for nm, tr in rs:
        for st in ("ps50", "ps100", "ps50otm1"):
            key = f"{nm} {st}"
            if key in out:
                continue
            s = r4.Daily(tr, st)
            r = r4.run(s, days, f)
            print(r4.line(key, r), "|", r4.yearly(r), f"| trades {s.n_trades} stops {s.n_stop} rolls {s.n_roll} stale {s.stale}", flush=True)
            out[key] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
            meta[key] = {"trades": s.n_trades, "stops": s.n_stop, "rolls": s.n_roll, "stale_marks": s.stale}
            json.dump(out, open(OUT_B, "w"))


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "A"
    if what == "fetch":
        fetch()
        sys.exit()
    cl = r4.closes()
    rs = rules(table(), cl)
    if what == "A":
        part_a(cl, rs)
    elif what == "B":
        part_b(cl, rs)
