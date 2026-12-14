#!/usr/bin/env python3
"""Round 8 trader spec research/hunt/specs/round8_bank_lead.md: does Bank Nifty's move in the first hour or two, beyond
what Nifty itself did, tell where Nifty goes for the rest of the day?

Inputs: data/r13/idx_min.parquet (Nifty 1-min 2015 on; m = minutes since 09:15) and Bank Nifty 1-min bars from any
mix of files given with --bank (CSV with a date/ts column and a close column, e.g. the Kaggle debashis "NIFTY BANK"
minute CSV, or the parquet the `fetch` step writes from the Upstox v3 historical API).

At decision time T (10:00 or 11:00; last bar before T): rN, rB = index close(T) / day's first open - 1.
beta = OLS slope of rB on rN over 2015-2020 (one per T). z = rB - beta * rN (Bank's own move, Nifty's part removed).
rest = Nifty 15:00 (14:59 bar close) / Nifty close(T) - 1.
Arms (each a signal s in {+1, -1}):
  resid0.2 / resid0.4 : s = sign(z) on days with |z| >= 0.2 / 0.4 %
  diverge             : rB and rN of opposite sign, both |r| >= 0.15 %: s = sign(rB) (follow Bank)
  control own         : s = sign(rN) on days with |rN| >= 0.2 % (Nifty's own momentum; the arms must beat it)
F = s * rest in bps.

A     -> results/hunt/round8_bank_lead_index.json: beta, F per arm and T for 2015-20, 2021-24, IS 2015-24, OOS 2025-26.
grid  -> configs/hunt/round8_bank_lead.jsonl: per cell an "up" config (s > 0: sell a put credit spread) and a "dn"
         config (s < 0: sell a call credit spread), entry T, exit 15:00, Rs 1,500 MTM stop, allowed_dates from the arm.
         Cells: T {10:00, 11:00} x arm {resid0.2, resid0.4, diverge} x wing {w100, w150} = 12 cells, 24 configs.
score -> results/hunt/round8_bank_lead.json (same scorer as round 7: IS pick, OOS line, neighbours, SPA_c).
fetch -> data/hunt/banknifty_upx_1min.parquet from the Upstox v3 historical-candle API (GET only, read-only; needs
         UPSTOX_ACCESS_TOKEN in the environment; 1-minute data exists from 2022-01; one request per month).
Usage: python3 research/hunt/round8_trader.py fetch [--from 2022-01-01]
       python3 research/hunt/round8_trader.py A --bank FILE [--bank FILE ...]
       python3 research/hunt/round8_trader.py grid --bank FILE [...]
       python3 research/hunt/round8_trader.py score
"""
import datetime as dt, json, math, os, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import round7_trader as r7  # noqa: E402  (ols, mean_t, PERIODS, SPLIT)

ROOT = os.path.join(HERE, "..", "..")
OUT_A = os.path.join(ROOT, "results/hunt/round8_bank_lead_index.json")
CFG = os.path.join(ROOT, "configs/hunt/round8_bank_lead.jsonl")
RAW = os.path.join(ROOT, "results/hunt/raw/round8_bank_lead.json")
OUT = os.path.join(ROOT, "results/hunt/round8_bank_lead.json")
UPX = os.path.join(ROOT, "data/hunt/banknifty_upx_1min.parquet")
TIMES = {"10:00": 44, "11:00": 104}  # m of the last bar before T (09:15 bar = 0)
M1500 = 344
ARMS = ("resid0.2", "resid0.4", "diverge")
WINGS = {"w100": 2, "w150": 3}
BETA_FIT = (0, 20210101)


# ---------------------------------------------------------------- data
def minutes(frame):
    """polars frame with columns ts (naive IST datetime), open, close -> d, m, open, close (09:15..15:29)."""
    import polars as pl
    return frame.with_columns(pl.col("ts").dt.strftime("%Y%m%d").cast(pl.Int64).alias("d"),
                              (pl.col("ts").dt.hour().cast(pl.Int32) * 60 + pl.col("ts").dt.minute().cast(pl.Int32) - 555).alias("m")
                              ).filter(pl.col("m").is_between(0, 374)).select("d", "m", "open", "close")


def read_bank(paths):
    import polars as pl
    parts = []
    for p in paths:
        x = pl.read_parquet(p) if p.endswith(".parquet") else pl.read_csv(p, infer_schema_length=10000)
        cols = {c.lower(): c for c in x.columns}
        tc = cols.get("ts") or cols.get("date") or cols.get("datetime") or cols.get("timestamp")
        if tc is None or "close" not in cols or "open" not in cols:
            sys.exit(f"{p}: need a ts/date column, open and close; got {x.columns}")
        t = x[tc]
        if t.dtype == pl.Utf8:
            t = t.str.slice(0, 19).str.replace("T", " ").str.to_datetime("%Y-%m-%d %H:%M:%S")
        elif getattr(t.dtype, "time_zone", None):
            t = t.dt.convert_time_zone("Asia/Kolkata").dt.replace_time_zone(None)
        parts.append(pl.DataFrame({"ts": t.cast(pl.Datetime("us")), "open": x[cols["open"]].cast(pl.Float64),
                                   "close": x[cols["close"]].cast(pl.Float64)}))
    b = pl.concat(parts).unique("ts", keep="last").sort("ts")
    return minutes(b)


def day_table(bank):
    """{T: [(d, rN, rB, rest)]} for days where both indices have the bars needed."""
    import polars as pl
    p = os.path.join(ROOT, "data/r13/idx_min.parquet")
    if not os.path.exists(p):
        sys.exit("data/r13/idx_min.parquet missing: build it with research/r13/idx.py (see research/hunt/HANDOFF.md)")
    n = pl.read_parquet(p).select("d", "m", "open", "close")
    full = n.group_by("d").agg(pl.len().alias("k")).filter(pl.col("k") > 300).select("d")
    n = n.join(full, on="d")

    def at(x, m, nm):
        return x.filter(pl.col("m") <= m).group_by("d").agg(pl.col("close").sort_by("m").last().alias(nm))

    def first_open(x, nm):
        return x.filter(pl.col("m") <= 2).group_by("d").agg(pl.col("open").sort_by("m").first().alias(nm))

    out = {}
    for T, mT in TIMES.items():
        t = (first_open(n, "n0").join(at(n, mT, "nT"), on="d").join(at(n, M1500, "n15"), on="d")
             .join(first_open(bank, "b0"), on="d").join(at(bank, mT, "bT"), on="d").drop_nulls().sort("d"))
        out[T] = [(int(d), nT / n0 - 1, bT / b0 - 1, n15 / nT - 1) for d, n0, nT, n15, b0, bT in
                  t.select("d", "n0", "nT", "n15", "b0", "bT").iter_rows()]
    return out


# ---------------------------------------------------------------- signals
def beta_of(rows):
    fit = [r for r in rows if BETA_FIT[0] <= r[0] < BETA_FIT[1]]
    if len(fit) < 100:
        sys.exit(f"only {len(fit)} days in 2015-20 to fit beta: the Bank Nifty file must start by 2015-20")
    return r7.ols([r[2] for r in fit], [r[1] for r in fit])


def signals(rows, beta, arm):
    out = {}
    for d, rn, rb, _ in rows:
        z = rb - beta * rn
        if arm.startswith("resid") and abs(z) * 100 >= float(arm[5:]):
            out[d] = 1 if z > 0 else -1
        elif arm == "diverge" and rn * rb < 0 and min(abs(rn), abs(rb)) * 100 >= 0.15:
            out[d] = 1 if rb > 0 else -1
        elif arm == "own" and abs(rn) * 100 >= 0.2:
            out[d] = 1 if rn > 0 else -1
    return out


# ---------------------------------------------------------------- parts
def part_a(tab):
    res = {}
    for T, rows in tab.items():
        beta, bt, r2 = beta_of(rows)
        rT = {"days": [rows[0][0], rows[-1][0], len(rows)], "beta_2015_20": beta, "beta_t": bt, "r2": r2, "periods": {}}
        for nm, lo, hi in r7.PERIODS:
            z = [r for r in rows if lo <= r[0] < hi]
            if len(z) < 30:
                continue
            p = {"days": len(z), "rest_on_z": r7.ols([q[3] for q in z], [q[2] - beta * q[1] for q in z])[:2]}
            for arm in ARMS + ("own",):
                sg = signals(z, beta, arm)
                p[arm] = r7.mean_t([sg[q[0]] * q[3] * 1e4 for q in z if q[0] in sg])
            rT["periods"][nm] = p
            print(T, nm, json.dumps(p), flush=True)
        res[T] = rT
    json.dump(res, open(OUT_A, "w"), indent=1)
    print(OUT_A)


def cfg(name, T, opt, wing, dates):
    legs = [{"side": "sell", "opt": opt, "strike": {"mode": "atm"}},
            {"side": "buy", "opt": opt, "strike": {"mode": "otm", "n": WINGS[wing]}}]
    s = {"kind": "algotest", "name": name, "entry_time": T, "exit_time": "15:00", "no_reentry_after": T,
         "underlying": "cash", "legs": legs, "square_off": "partial", "trail_to_breakeven": "none",
         "overall": {"sl_mtm": 1500}, "sizing": {"mode": "fixed", "multiplier": 1}, "allowed_dates": sorted(dates)}
    return {"id": name, "config": {"strategy": s, "exec": {"lot_size": 65}}}


def cells():
    return [(T, arm, w) for T in TIMES for arm in ARMS for w in WINGS]


def tag(T, arm, w):
    return f"R8B t{T.replace(':', '')} {arm} {w}"


def grid(tab):
    out = []
    for T, arm, w in cells():
        rows = tab[T]
        sg = signals(rows, beta_of(rows)[0], arm)
        out.append(cfg(f"{tag(T, arm, w)} up", T, "PE", w, [d for d, s in sg.items() if s > 0]))
        out.append(cfg(f"{tag(T, arm, w)} dn", T, "CE", w, [d for d, s in sg.items() if s < 0]))
    os.makedirs(os.path.dirname(CFG), exist_ok=True)
    with open(CFG, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in out)
    print(CFG, len(out))


def score_all():
    sys.path.insert(0, os.path.join(HERE, "..", "r15"))
    from score import load  # noqa: E402
    from round5_tod import line, spa_is  # noqa: E402
    ser = load(RAW)
    joined = {}
    for T, arm, w in cells():
        by = {}
        for side in ("up", "dn"):
            for r in ser.get(f"{tag(T, arm, w)} {side}", []):
                a = by.setdefault(int(r[0]), [int(r[0]), 0.0, 0.0])
                a[1] += r[1]
                a[2] = max(a[2], r[2])
        joined[tag(T, arm, w)] = sorted(by.values())
    lines = {k: line(v) for k, v in joined.items()}
    ok = {k: v for k, v in lines.items() if v["is"].get("trades", 0) >= 30 and (v["is"].get("peak_margin") or 9e9) <= 100000
          and (v["is"].get("worst_day_pct") or -99) >= -3 and (v["is"].get("worst_week_pct") or -99) >= -5}
    pick = max(ok, key=lambda k: ok[k]["is"]["per_month_pct"]) if ok else None
    out = {"cells": lines, "is_pick": pick, "spa_is": spa_is(joined)}
    if pick:
        key = pick.split()[1:]
        nb = [c for c in lines if c != pick and sum(a != b for a, b in zip(c.split()[1:], key)) == 1]
        out["pick_oos"] = lines[pick]["oos"]
        out["neighbours_oos_positive"] = f"{sum((lines[c]['oos'].get('per_month_pct') or 0) > 0 for c in nb)}/{len(nb)}"
    json.dump(out, open(OUT, "w"), indent=1)
    print(json.dumps({k: out[k] for k in out if k != "cells"}))
    print(OUT)


def fetch():
    """Bank Nifty 1-min from the Upstox v3 historical API, month by month, GET only. The token is read from the
    environment and never printed or written."""
    import urllib.parse, urllib.request
    import polars as pl
    tok = os.environ.get("UPSTOX_ACCESS_TOKEN")
    if not tok:
        sys.exit("UPSTOX_ACCESS_TOKEN not set: use the Kaggle file only and say so in the results")
    key = urllib.parse.quote("NSE_INDEX|Nifty Bank", safe="")
    start = dt.date.fromisoformat(r7.arg("--from") or "2022-01-01")
    rows, m0 = [], start.replace(day=1)
    while m0 <= dt.date.today():
        m1 = (m0.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
        url = f"https://api.upstox.com/v3/historical-candle/{key}/minutes/1/{min(m1, dt.date.today())}/{m0}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}", "Accept": "application/json"})
        try:
            data = json.load(urllib.request.urlopen(req, timeout=60))["data"]["candles"]
        except Exception as e:  # report the month and carry on; the error text holds no token
            print(m0, "failed:", type(e).__name__, flush=True)
            data = []
        rows += [(c[0][:19].replace("T", " "), float(c[1]), float(c[4])) for c in data]
        print(m0, len(data), flush=True)
        m0 = m1 + dt.timedelta(days=1)
        time.sleep(0.5)
    if not rows:
        sys.exit("no candles fetched")
    x = pl.DataFrame(rows, schema=["ts", "open", "close"], orient="row").with_columns(pl.col("ts").str.to_datetime("%Y-%m-%d %H:%M:%S"))
    os.makedirs(os.path.dirname(UPX), exist_ok=True)
    x.unique("ts").sort("ts").write_parquet(UPX)
    print(UPX, x.height, x["ts"].min(), x["ts"].max())


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "A"
    if cmd == "score":
        score_all()
    elif cmd == "fetch":
        fetch()
    else:
        files = [sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--bank"]
        if not files:
            sys.exit("pass --bank FILE (Bank Nifty 1-min; see the spec)")
        tab = day_table(read_bank(files))
        {"A": part_a, "grid": grid}[cmd](tab)
