#!/usr/bin/env python3
"""Round 7 trader spec research/hunt/specs/round7_us_cue_gap.md: does the part of the Nifty opening gap that the US
session does not explain fade during the day?

Inputs: data/r13/idx_daily.parquet (Nifty daily 2015 on: o = 09:15 open, c = last close, p0920, p1500, p1520) and a
CSV of S&P 500 daily closes (any file with a date column and a close column; see the spec for where to get one).

US window for India day t: u = SPX(last US close dated before t) / SPX(last US close dated before t_prev) - 1, so u is
exactly the US move that happened between Nifty's previous close and today's open.
Gap g = o(t) / c(t_prev) - 1. Beta = OLS slope of g on u over 2015-2020 only. Residual e = g - beta * u.
Rest-of-day r = p1500(t) / p0920(t) - 1 (09:20 to 15:00, the window the option cells hold; p1500 is the 14:59 bar close).

A  -> results/hunt/round7_us_gap_index.json:
      beta, R^2; regressions r ~ e and r ~ u (slope t) per half; fade return F = -sign(e) * r in bps on days with
      |e| >= 0.3 / 0.5 / 0.8 %, mean, t and win rate, for 2015-20, 2021-24, 2015-24 (IS) and 2025-26 (OOS);
      the same F with the raw gap g in place of e (control: does the US adjustment add anything?).
grid -> configs/hunt/round7_us_gap.jsonl (opt_engine batch-sweep, NIFTY): per cell two configs, "up" (e > 0: sell a
      call credit spread) and "dn" (e < 0: sell a put credit spread), 09:20 -> 15:00, allowed_dates from the residual.
      Cells: |e| threshold {0.3, 0.5, 0.8} % x wing {w100, w150} x short strike {atm, otm1} = 12 cells, 24 configs.
score -> results/hunt/round7_us_gap.json: up + dn joined per cell, IS (to 2024-12) / OOS lines (r15 score + t),
      IS pick, neighbours, SPA_c over the 12 cells on IS days.
Usage: python3 research/hunt/round7_trader.py A --spx FILE.csv
       python3 research/hunt/round7_trader.py grid --spx FILE.csv
       python3 research/hunt/round7_trader.py score
"""
import csv, datetime as dt, json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
OUT_A = os.path.join(ROOT, "results/hunt/round7_us_gap_index.json")
CFG = os.path.join(ROOT, "configs/hunt/round7_us_gap.jsonl")
RAW = os.path.join(ROOT, "results/hunt/raw/round7_us_gap.json")
OUT = os.path.join(ROOT, "results/hunt/round7_us_gap.json")
BETA_FIT = (0, 20210101)
SPLIT = 20250101
THR = (0.3, 0.5, 0.8)
WINGS = {"w100": 2, "w150": 3}
PERIODS = (("2015-20", 0, 20210101), ("2021-24", 20210101, SPLIT), ("IS 2015-24", 0, SPLIT), ("OOS 2025-26", SPLIT, 99999999))


def arg(name):
    a = sys.argv
    return a[a.index(name) + 1] if name in a else None


# ---------------------------------------------------------------- data
def load_spx(path):
    """{yyyymmdd: close} from a CSV with a date column and a close column (first matching names)."""
    rows = list(csv.DictReader(open(path, newline="")))
    if not rows:
        sys.exit(f"{path}: empty")
    cols = list(rows[0])
    dc = next((c for c in cols if c.strip().lower() in ("date", "observation_date", "timestamp")), None)
    cc = next((c for c in cols if c.strip().lower() in ("close", "adj close", "s&p500", "sp500", "price", "value")), None)
    if not dc or not cc:
        sys.exit(f"{path}: need a date column and a close column, got {cols}")
    out = {}
    for r in rows:
        v, d = r[cc].strip().replace(",", ""), r[dc].strip()[:10]
        if v in ("", ".", "null", "nan"):
            continue
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%d/%m/%Y"):
            try:
                out[int(dt.datetime.strptime(d, fmt).strftime("%Y%m%d"))] = float(v)
                break
            except ValueError:
                pass
    if len(out) < 500:
        sys.exit(f"{path}: only {len(out)} parsable rows")
    return out


def table(spx):
    """Rows (d, g, u, r) for every Nifty day with a previous Nifty day and two US closes before each."""
    import polars as pl
    p = os.path.join(ROOT, "data/r13/idx_daily.parquet")
    if not os.path.exists(p):
        sys.exit("data/r13/idx_daily.parquet missing: build it with research/r13/idx.py (see research/hunt/HANDOFF.md)")
    x = pl.read_parquet(p).select("d", "o", "c", "p0920", "p1500").drop_nulls().sort("d")
    ud = np.array(sorted(spx), dtype=np.int64)
    uc = np.array([spx[d] for d in ud])

    def us_before(d):  # index of the last US close dated strictly before India day d
        return int(np.searchsorted(ud, d, side="left")) - 1

    rows, prev = [], None
    for d, o, c, p0920, p1500 in x.iter_rows():
        if prev is not None:
            i, j = us_before(d), us_before(prev[0])
            if i >= 0 and j >= 0 and ud[-1] >= prev[0]:
                u = uc[i] / uc[j] - 1 if i > j else 0.0
                rows.append((int(d), o / prev[1] - 1, u, p1500 / p0920 - 1))
        prev = (d, c)
    return rows


# ---------------------------------------------------------------- statistics
def ols(y, x):
    y, x = np.asarray(y, float), np.asarray(x, float)
    xm = x - x.mean()
    b = float((xm * (y - y.mean())).sum() / (xm * xm).sum())
    res = y - y.mean() - b * xm
    se = math.sqrt((res * res).sum() / (len(y) - 2) / (xm * xm).sum())
    r2 = 1 - (res * res).sum() / ((y - y.mean()) ** 2).sum()
    return round(b, 4), round(b / se, 2), round(float(r2), 3)


def mean_t(v):
    v = np.asarray(v, float)
    if len(v) < 3:
        return {"n": int(len(v))}
    sd = v.std(ddof=1)
    return {"n": int(len(v)), "mean_bps": round(float(v.mean()), 1), "t": round(float(v.mean() / sd * math.sqrt(len(v))), 2) if sd else None,
            "win_pct": round(100 * float((v > 0).mean()))}


def beta_of(rows):
    fit = [r for r in rows if BETA_FIT[0] <= r[0] < BETA_FIT[1]]
    return ols([r[1] for r in fit], [r[2] for r in fit])


def residual_days(rows, beta, thr, raw=False):
    """{day: +1 if the (residual) gap is >= thr % up, -1 if <= -thr %}."""
    out = {}
    for d, g, u, _ in rows:
        e = g if raw else g - beta * u
        if abs(e) * 100 >= thr:
            out[d] = 1 if e > 0 else -1
    return out


# ---------------------------------------------------------------- parts
def part_a(rows):
    beta, beta_t, r2 = beta_of(rows)
    res = {"days": [rows[0][0], rows[-1][0], len(rows)], "beta_2015_20": beta, "beta_t": beta_t, "r2": r2, "periods": {}}
    for nm, lo, hi in PERIODS:
        z = [r for r in rows if lo <= r[0] < hi]
        if len(z) < 30:
            continue
        e = [g - beta * u for _, g, u, _ in z]
        r = [q[3] for q in z]
        p = {"days": len(z), "r_on_e": ols(r, e)[:2], "r_on_u": ols(r, [q[2] for q in z])[:2]}
        for thr in THR:
            for tag, raw in (("resid", False), ("raw_gap", True)):
                sig = residual_days(z, beta, thr, raw)
                p[f"fade {tag} {thr}"] = mean_t([-sig[q[0]] * q[3] * 1e4 for q in z if q[0] in sig])
        res["periods"][nm] = p
        print(nm, json.dumps({k: v for k, v in p.items() if "raw" not in k}), flush=True)
    json.dump(res, open(OUT_A, "w"), indent=1)
    print(OUT_A)


def cfg(name, opt, wing, short_n, dates):
    legs = [{"side": "sell", "opt": opt, "strike": {"mode": "otm", "n": short_n} if short_n else {"mode": "atm"}},
            {"side": "buy", "opt": opt, "strike": {"mode": "otm", "n": short_n + WINGS[wing]}}]
    s = {"kind": "algotest", "name": name, "entry_time": "09:20", "exit_time": "15:00", "no_reentry_after": "09:20",
         "underlying": "cash", "legs": legs, "square_off": "partial", "trail_to_breakeven": "none",
         "overall": {"sl_mtm": 1500}, "sizing": {"mode": "fixed", "multiplier": 1}, "allowed_dates": sorted(dates)}
    return {"id": name, "config": {"strategy": s, "exec": {"lot_size": 65}}}


def cells():
    return [(thr, w, k) for thr in THR for w in WINGS for k in (0, 1)]


def grid(rows):
    beta = beta_of(rows)[0]
    out = []
    for thr, w, k in cells():
        sig = residual_days(rows, beta, thr)
        tag = f"R7G e{thr} {w} {'otm1' if k else 'atm'}"
        out.append(cfg(f"{tag} up", "CE", w, k, [d for d, s in sig.items() if s > 0]))
        out.append(cfg(f"{tag} dn", "PE", w, k, [d for d, s in sig.items() if s < 0]))
    os.makedirs(os.path.dirname(CFG), exist_ok=True)
    with open(CFG, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in out)
    print(CFG, len(out), "beta", beta)


def score_all():
    sys.path.insert(0, os.path.join(HERE, "..", "r15"))
    from score import load  # noqa: E402
    from round5_tod import line, spa_is  # noqa: E402
    ser = load(RAW)
    joined = {}
    for thr, w, k in cells():
        tag = f"R7G e{thr} {w} {'otm1' if k else 'atm'}"
        by = {}
        for side in ("up", "dn"):
            for r in ser.get(f"{tag} {side}", []):
                a = by.setdefault(int(r[0]), [int(r[0]), 0.0, 0.0])
                a[1] += r[1]
                a[2] = max(a[2], r[2])
        joined[tag] = sorted(by.values())
    lines = {k: line(v) for k, v in joined.items()}
    ok = {k: v for k, v in lines.items() if v["is"].get("trades", 0) >= 30 and (v["is"].get("peak_margin") or 9e9) <= 100000
          and (v["is"].get("worst_day_pct") or -99) >= -3 and (v["is"].get("worst_week_pct") or -99) >= -5}
    pick = max(ok, key=lambda k: ok[k]["is"]["per_month_pct"]) if ok else None
    out = {"cells": lines, "is_pick": pick, "spa_is": spa_is(joined)}
    if pick:
        thr, w, k = pick.split()[1], pick.split()[2], pick.split()[3]
        nb = [c for c in lines if c != pick and sum(a != b for a, b in zip(c.split()[1:], (thr, w, k))) == 1]
        out["pick_oos"] = lines[pick]["oos"]
        out["neighbours_oos_positive"] = f"{sum((lines[c]['oos'].get('per_month_pct') or 0) > 0 for c in nb)}/{len(nb)}"
    json.dump(out, open(OUT, "w"), indent=1)
    print(json.dumps({k: out[k] for k in out if k != "cells"}))
    print(OUT)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "A"
    if cmd == "score":
        score_all()
    else:
        if not arg("--spx"):
            sys.exit("pass --spx FILE.csv (S&P 500 daily closes; see the spec)")
        rows = table(load_spx(arg("--spx")))
        {"A": part_a, "grid": grid}[cmd](rows)
