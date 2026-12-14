#!/usr/bin/env python3
"""Round 8 quant specs (NIFTY). Two new data sources, neither used in rounds 1-7:

spill  : round8_us_vol_spill.md. FRED VIXCLS (CBOE VIX, US close) -> does India VIX / the Nifty day move keep reacting to the
         overnight US volatility shock after 09:20, i.e. is the 09:20 option price stale? Index pre-check first.
disp   : round8_sector_dispersion.md. NSE sector indices 1-min (Upstox v3 historical, 2022 on) -> morning cross-sector
         dispersion predicts afternoon Nifty realised volatility (vol arm), and breadth of the morning move predicts its
         continuation (breadth arm, a filter for the 12:30 trend buy near miss).

Subcommands (run from the repo root):
  fetch-vix      FRED VIXCLS -> data/hunt/vixcls.csv (public CSV, no key)
  fetch-sectors  Upstox v3 historical 1-min candles for the sector keys in SECTORS -> data/upstox/index/SECT_<name>_1min.parquet
                 (read-only market data; sends UPSTOX_ACCESS_TOKEN / data/upstox/token.txt if present, stops on 401)
  configs        write configs/hunt/round8_spill_nifty.jsonl and round8_disp_nifty.jsonl (already committed)
  spill          pre-check -> results/hunt/round8_us_vol_spill.json   [--deb DIR with "INDIA VIX_minute.csv" for 2015-2021]
  disp           pre-check -> results/hunt/round8_sector_dispersion.json
  spill-opt      after batch-sweep of round8_spill_nifty.jsonl -> raw/round8_spill.json: bucket filter -> round8_spill_options.json
  disp-opt       after batch-sweep of round8_disp_nifty.jsonl -> raw/round8_disp.json (+ raw/round7_trend_base.json for the
                 breadth arm) -> results/hunt/round8_disp_options.json
Minute index m: 0 = 09:15 bar; a value "at m" is the close of the last bar starting <= m (m 4 = 09:20, 194 = 12:30, 359 = 15:15).
"""
import csv, datetime as dt, json, math, os, sys, time, urllib.error, urllib.parse, urllib.request
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.join(HERE, "..", "r13"), os.path.join(HERE, "..", "r15")):
    sys.path.insert(0, p)
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SPLIT, M0920, M1230, M1515 = 20250101, 4, 194, 359
SECTORS = {"BANK": "Nifty Bank", "FIN": "Nifty Fin Service", "IT": "Nifty IT", "FMCG": "Nifty FMCG", "AUTO": "Nifty Auto",
           "METAL": "Nifty Metal", "PHARMA": "Nifty Pharma", "ENERGY": "Nifty Energy", "REALTY": "Nifty Realty",
           "PSUBANK": "Nifty PSU Bank", "MEDIA": "Nifty Media", "INFRA": "Nifty Infra"}
P = lambda *a: os.path.join(ROOT, *a)


# ------------------------------------------------------------------ small stats
def nw_ols(y, X, lags=5):
    """OLS with a constant; returns (beta, Newey-West t) per regressor (constant first)."""
    y, X = np.asarray(y, float), np.column_stack([np.ones(len(y)), np.asarray(X, float)])
    XtXi = np.linalg.pinv(X.T @ X)
    b = XtXi @ X.T @ y
    u = y - X @ b
    Xu = X * u[:, None]
    S = Xu.T @ Xu
    for L in range(1, lags + 1):
        w = 1 - L / (lags + 1)
        G = Xu[L:].T @ Xu[:-L]
        S += w * (G + G.T)
    se = np.sqrt(np.maximum(np.diag(XtXi @ S @ XtXi), 1e-30))
    return [round(float(v), 5) for v in b], [round(float(v), 2) for v in b / se]


def tt(x):
    x = np.asarray([v for v in x if v is not None and np.isfinite(v)], float)
    if len(x) < 3:
        return {"n": int(len(x)), "mean": None, "t": None}
    return {"n": int(len(x)), "mean": round(float(x.mean()), 5), "t": round(float(x.mean() / (x.std(ddof=1) + 1e-12) * math.sqrt(len(x))), 2)}


def diff(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 3 or len(b) < 3:
        return {"diff": None, "t": None, "n": [int(len(a)), int(len(b))]}
    d = a.mean() - b.mean()
    return {"diff": round(float(d), 5), "t": round(float(d / math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b) + 1e-30)), 2),
            "n": [int(len(a)), int(len(b))]}


# ------------------------------------------------------------------ minute data -> {date: {m: close}}
def minutes(path_or_frame):
    import polars as pl
    x = path_or_frame if not isinstance(path_or_frame, str) else (pl.read_parquet(path_or_frame) if path_or_frame.endswith(".parquet") else
                                                                    pl.read_csv(path_or_frame).rename({"date": "ts"}))
    if x.schema["ts"] == pl.Utf8:
        x = x.with_columns(pl.col("ts").str.to_datetime("%Y-%m-%d %H:%M:%S"))
    x = x.with_columns(pl.col("ts").dt.replace_time_zone(None)).with_columns(
        pl.col("ts").dt.strftime("%Y%m%d").cast(pl.Int64).alias("d"),
        (pl.col("ts").dt.hour().cast(pl.Int32) * 60 + pl.col("ts").dt.minute().cast(pl.Int32) - 555).alias("m"))
    out = {}
    for d, m, c in x.filter(pl.col("m").is_between(0, 374)).select("d", "m", "close").iter_rows():
        out.setdefault(int(d), {})[int(m)] = float(c)
    return out


def at(day, m):
    k = [i for i in day if i <= m]
    return day[max(k)] if k else None


def path(day, m0, m1):
    """1-min closes from m0..m1 with forward fill (None if the day has no bar <= m0)."""
    c, out = at(day, m0), []
    if c is None:
        return None
    for m in range(m0, m1 + 1):
        c = day.get(m, c)
        out.append(c)
    return np.array(out)


def rv(day, m0, m1):
    p = path(day, m0, m1)
    return None if p is None or len(p) < 10 else float(np.sqrt(np.sum(np.diff(np.log(p)) ** 2)))


# ------------------------------------------------------------------ fetchers (Strategy environment only)
def fetch_vix():
    os.makedirs(P("data/hunt"), exist_ok=True)
    with urllib.request.urlopen("https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS", timeout=60) as r:
        open(P("data/hunt/vixcls.csv"), "wb").write(r.read())
    print("wrote data/hunt/vixcls.csv", sum(1 for _ in open(P("data/hunt/vixcls.csv"))) - 1, "rows")


def fetch_sectors(start="2022-01-01"):
    import polars as pl
    tok = os.environ.get("UPSTOX_ACCESS_TOKEN", "")
    tf = P("data/upstox/token.txt")
    if not tok and os.path.exists(tf):
        tok = open(tf).read().strip()
    os.makedirs(P("data/upstox/index"), exist_ok=True)
    for name, label in SECTORS.items():
        key, frames, cur, end = urllib.parse.quote("NSE_INDEX|" + label, safe=""), [], dt.date.fromisoformat(start), dt.date.today()
        while cur <= end:
            to = min(end, (cur.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1))
            h = {"Accept": "application/json", "User-Agent": "stock-data-research/1.0"} | ({"Authorization": "Bearer " + tok} if tok else {})
            for attempt in range(5):
                try:
                    with urllib.request.urlopen(urllib.request.Request(f"https://api.upstox.com/v3/historical-candle/{key}/minutes/1/{to}/{cur}", headers=h), timeout=60) as r:
                        c = json.loads(r.read().decode()).get("data", {}).get("candles", [])
                    break
                except urllib.error.HTTPError as e:
                    if e.code == 401:
                        sys.exit("401 from Upstox historical: needs a read token in UPSTOX_ACCESS_TOKEN or data/upstox/token.txt")
                    if e.code in (429, 500, 502, 503):
                        time.sleep(5 * (attempt + 1)); continue
                    print(name, "HTTP", e.code, cur); c = []; break
            else:
                c = []
            if c:
                frames.append(pl.DataFrame(c, schema=["ts", "open", "high", "low", "close", "volume", "oi"], orient="row")
                              .with_columns(pl.col("ts").str.to_datetime("%Y-%m-%dT%H:%M:%S%z").dt.convert_time_zone("Asia/Kolkata").dt.replace_time_zone(None)))
            cur = to + dt.timedelta(days=1)
            time.sleep(0.2)
        if frames:
            df = pl.concat(frames).unique("ts").sort("ts")
            df.write_parquet(P(f"data/upstox/index/SECT_{name}_1min.parquet"), compression="zstd")
            print(name, df.height, df["ts"].min(), df["ts"].max())
        else:
            print(name, "no data (key may differ; spec needs >= 6 sectors)")


# ------------------------------------------------------------------ configs
def cfg(id_, entry, exit_, dte, legs, sl):
    s = {"kind": "algotest", "name": id_, "entry_time": entry, "exit_time": exit_, "no_reentry_after": exit_, "dte": dte,
         "underlying": "cash", "legs": legs, "square_off": "partial", "trail_to_breakeven": "none", "overall": {"sl_mtm": sl},
         "sizing": {"mode": "fixed", "multiplier": 1}}
    return {"id": id_, "config": {"strategy": s, "exec": {"lot_size": 65}}}


STRADDLE = [{"side": "buy", "opt": "CE", "strike": {"mode": "atm"}}, {"side": "buy", "opt": "PE", "strike": {"mode": "atm"}}]
def fly(n):
    return [{"side": "sell", "opt": "CE", "strike": {"mode": "atm"}}, {"side": "buy", "opt": "CE", "strike": {"mode": "otm", "n": n}},
            {"side": "sell", "opt": "PE", "strike": {"mode": "atm"}}, {"side": "buy", "opt": "PE", "strike": {"mode": "otm", "n": n}}]


def configs():
    cells = {"round8_spill_nifty.jsonl": ("R8S", "09:20", [0, 1, 2, 3, 4]), "round8_disp_nifty.jsonl": ("R8D", "12:30", [0, 1])}
    for fn, (tag, entry, dte) in cells.items():
        rows = [cfg(f"{tag} straddle sl{sl}", entry, "15:15", dte, STRADDLE, sl) for sl in (1000, 1500)]
        rows += [cfg(f"{tag} fly n{n} sl{sl}", entry, "15:15", dte, fly(n), sl) for n in (4, 6) for sl in (1500, 2000)]
        with open(P("configs/hunt", fn), "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        print(fn, len(rows))


# ------------------------------------------------------------------ spill pre-check
def read_fred(fn):
    out = {}
    for r in csv.reader(open(fn)):
        if len(r) == 2 and r[0][:2] in ("19", "20"):
            try:
                out[int(r[0].replace("-", ""))] = float(r[1])
            except ValueError:
                pass
    return out


def spill_table(nifty, vix, us):
    us_d = sorted(us)
    days = sorted(d for d in nifty if d in vix)
    rows, j = [], 0
    for i, d in enumerate(days):
        while j < len(us_d) and us_d[j] < d:
            j += 1
        if j < 2 or i == 0:
            continue
        a, b = us_d[j - 1], us_d[j - 2]                     # last two US closes before the India session
        if (dt.datetime.strptime(str(d), "%Y%m%d") - dt.datetime.strptime(str(a), "%Y%m%d")).days > 4:
            continue
        vp, v0, v1 = at(vix[days[i - 1]], 374), at(vix[d], M0920), at(vix[d], M1515)
        r_day = rv(nifty[d], M0920, M1515)
        if None in (vp, v0, v1, r_day) or min(vp, v0, v1) <= 0 or r_day <= 0:
            continue
        implied = v0 / 100 * math.sqrt((M1515 - M0920) / (375 * 252))
        rows.append({"date": d, "u": math.log(us[a] / us[b]), "y0": math.log(v0 / vp), "y1": math.log(v1 / v0),
                     "q": math.log(r_day / implied), "lv": math.log(v0)})
    return rows


def spill_stats(rows, lo, hi, cuts):
    sel = [r for r in rows if lo <= r["date"] < hi]
    if len(sel) < 30:
        return {"days": len(sel)}
    u = np.array([r["u"] for r in sel])
    out = {"days": len(sel)}
    for y in ("y0", "y1", "q"):
        Y = np.array([r[y] for r in sel])
        b, t = nw_ols(Y, np.column_stack([u, [r["lv"] for r in sel]]))
        q5, q1 = Y[u >= cuts[1]], Y[u <= cuts[0]]
        mid = Y[(u > cuts[0]) & (u < cuts[1])]
        out[y] = {"slope_u": b[1], "t_nw": t[1], "q5_minus_mid": diff(q5, mid), "q1_minus_mid": diff(q1, mid)}
    return out


def spill(deb=None):
    vix = minutes(P("data/upstox/index/VIX_1min.parquet"))
    if deb:
        old = minutes(os.path.join(deb, "INDIA VIX_minute.csv"))
        vix = {d: v for d, v in old.items() if d < min(vix)} | vix
    rows = spill_table(minutes(P("data/r13/idx_min.parquet")), vix, read_fred(P("data/hunt/vixcls.csv")))
    is_u = np.array([r["u"] for r in rows if r["date"] < SPLIT])
    cuts = [float(np.quantile(is_u, .2)), float(np.quantile(is_u, .8))]
    out = {"cuts_u_q20_q80": [round(c, 4) for c in cuts], "first": rows[0]["date"], "last": rows[-1]["date"],
           "is": spill_stats(rows, 0, SPLIT, cuts), "is_2015_2020": spill_stats(rows, 0, 20210101, cuts),
           "is_2021_2024": spill_stats(rows, 20210101, SPLIT, cuts), "oos": spill_stats(rows, SPLIT, 99999999, cuts)}
    out["gate"] = spill_gate(out)
    json.dump(out, open(P("results/hunt/round8_us_vol_spill.json"), "w"), indent=1)
    json.dump({r["date"]: round(r["u"], 5) for r in rows}, open(P("results/hunt/raw/round8_spill_u.json"), "w"))
    print(json.dumps(out, indent=1))


def spill_gate(o):
    res = {}
    for y in ("y1", "q"):
        for tail in ("q5_minus_mid", "q1_minus_mid"):
            s = [o[k].get(y, {}).get(tail, {}).get("diff") for k in ("is", "is_2015_2020", "is_2021_2024", "oos")]
            t_is = (o["is"].get(y) or {}).get(tail, {}).get("t")
            nw = (o["is"].get(y) or {}).get("t_nw")
            subs = [v for v in s[1:3] if v is not None]
            ok = (t_is is not None and abs(t_is) >= 2.5 and nw is not None and abs(nw) >= 2.5 and s[0] is not None
                  and all(np.sign(v) == np.sign(s[0]) for v in subs + ([s[3]] if s[3] is not None else [])))
            res[f"{y} {tail}"] = bool(ok)
    res["pass"] = any(res.values())
    return res


# ------------------------------------------------------------------ dispersion pre-check
def disp_table(nifty, sect, vix, tdte):
    rows = []
    for d in sorted(nifty):
        rs = [math.log(at(s[d], M1230) / at(s[d], M0920)) for s in sect.values()
              if d in s and at(s[d], M0920) and at(s[d], M1230)]
        n = nifty[d]
        if len(rs) < 6 or at(n, M0920) is None or at(n, M1515) is None:
            continue
        r_am, r_pm = math.log(at(n, M1230) / at(n, M0920)), math.log(at(n, M1515) / at(n, M1230))
        am, pm = rv(n, M0920, M1230), rv(n, M1230, M1515)
        D = float(np.std(rs, ddof=1))
        if not am or not pm or D <= 0:
            continue
        v = at(vix.get(d, {}), M1230) if d in vix else None
        sg = 1 if r_am > 0 else -1 if r_am < 0 else 0
        rows.append({"date": d, "D": D, "B": float(np.mean([np.sign(x) == sg for x in rs])) if sg else None, "lam": math.log(am),
                     "lpm": math.log(pm), "lD": math.log(D), "lv": math.log(v) if v else None, "absam": abs(r_am),
                     "cont": sg * r_pm * 1e4, "tdte": tdte.get(d), "k": len(rs)})
    return rows


def disp_stats(rows, lo, hi, bc):
    sel = [r for r in rows if lo <= r["date"] < hi]
    if len(sel) < 30:
        return {"days": len(sel)}
    out = {"days": len(sel)}
    full = [r for r in sel if r["lv"] is not None]
    if len(full) >= 30:
        b, t = nw_ols([r["lpm"] for r in full], [[r["lD"], r["lam"], r["lv"], r["absam"]] for r in full])
        b0, _ = nw_ols([r["lpm"] for r in full], [[r["lam"], r["lv"], r["absam"]] for r in full])
        y = np.array([r["lpm"] for r in full])
        X1 = np.column_stack([np.ones(len(full)), [[r["lD"], r["lam"], r["lv"], r["absam"]] for r in full]])
        X0 = np.column_stack([np.ones(len(full)), [[r["lam"], r["lv"], r["absam"]] for r in full]])
        r2 = lambda X, bb: 1 - np.sum((y - X @ np.array(bb)) ** 2) / np.sum((y - y.mean()) ** 2)
        out["vol"] = {"beta_lD": b[1], "t_nw": t[1], "r2_with": round(float(r2(X1, b)), 4), "r2_without": round(float(r2(X0, b0)), 4)}
    br = [r for r in sel if r["B"] is not None]
    hi_b, lo_b = [r["cont"] for r in br if r["B"] >= bc[1]], [r["cont"] for r in br if r["B"] <= bc[0]]
    out["breadth"] = {"high_bps": tt(hi_b), "low_bps": tt(lo_b), "high_minus_low": diff(hi_b, lo_b)}
    ex = [r for r in br if r["tdte"] in (0, 1)]
    out["breadth_tdte01"] = {"high_minus_low": diff([r["cont"] for r in ex if r["B"] >= bc[1]], [r["cont"] for r in ex if r["B"] <= bc[0]])}
    return out


def disp():
    sect = {k: minutes(P(f"data/upstox/index/SECT_{k}_1min.parquet")) for k in SECTORS if os.path.exists(P(f"data/upstox/index/SECT_{k}_1min.parquet"))}
    if len(sect) < 6:
        sys.exit(f"only {len(sect)} sector files; run fetch-sectors (need >= 6)")
    vix = minutes(P("data/upstox/index/VIX_1min.parquet"))
    try:
        import lib
        tdte = {int(d): (v or {}).get("tdte") for d, v in lib.load()[1].items()}
    except Exception as e:  # features are optional for the index pre-check
        print("no tdte:", e); tdte = {}
    rows = disp_table(minutes(P("data/r13/idx_min.parquet")), sect, vix, tdte)
    isB = [r["B"] for r in rows if r["date"] < SPLIT and r["B"] is not None]
    isD = [r["D"] for r in rows if r["date"] < SPLIT]
    bc = [float(np.quantile(isB, 1 / 3)), float(np.quantile(isB, 2 / 3))]
    dc = [float(np.quantile(isD, 1 / 3)), float(np.quantile(isD, 2 / 3))]
    out = {"sectors": sorted(sect), "first": rows[0]["date"], "last": rows[-1]["date"], "breadth_cuts": bc, "disp_cuts": dc,
           "is": disp_stats(rows, 0, SPLIT, bc), "oos": disp_stats(rows, SPLIT, 99999999, bc)}
    v_is, v_oos = out["is"].get("vol", {}), out["oos"].get("vol", {})
    b_is, b_oos = out["is"]["breadth"]["high_minus_low"], out["oos"]["breadth"]["high_minus_low"]
    out["gate"] = {"vol": bool(v_is.get("t_nw") is not None and v_is["t_nw"] >= 2.5 and (v_oos.get("t_nw") or 0) >= 1.0),
                   "breadth": bool(b_is["diff"] is not None and b_is["diff"] >= 5 and b_is["t"] >= 2.5 and (b_oos["diff"] or 0) > 0)}
    json.dump(out, open(P("results/hunt/round8_sector_dispersion.json"), "w"), indent=1)
    json.dump({r["date"]: [round(r["D"], 6), r["B"]] for r in rows}, open(P("results/hunt/raw/round8_disp_days.json"), "w"))
    print(json.dumps(out, indent=1))


# ------------------------------------------------------------------ option stages (filter unconditional engine runs)
def raw_daily(fn):
    j = json.load(open(fn))
    return {str(r["id"]): [[int(d[0]), d[1], d[5], d[2]] for d in r["daily"]] for r in j["results"] if r.get("status") == "SUCCESS"}


def bucketed(base, keep):
    return [r[:3] if keep(r) else [r[0], 0.0, 0] for r in base]


def spill_opt():
    from round7_quant import halves, spa_is
    u = {int(k): v for k, v in json.load(open(P("results/hunt/raw/round8_spill_u.json"))).items()}
    lo, hi = json.load(open(P("results/hunt/round8_us_vol_spill.json")))["cuts_u_q20_q80"]
    series = {}
    for nm, base in raw_daily(P("results/hunt/raw/round8_spill.json")).items():
        for bk, f in (("q5", lambda x: x >= hi), ("q1", lambda x: x <= lo)):
            for td, g in (("all", lambda t: True), ("tdte0", lambda t: t == 0), ("tdte1-4", lambda t: t != 0)):
                series[f"{nm} {bk} {td}"] = bucketed(base, lambda r: r[0] in u and f(u[r[0]]) and g(r[3]))
        series[f"{nm} unconditional"] = [r[:3] for r in base]
    out = {"spa_is": spa_is({k: v for k, v in series.items() if "unconditional" not in k}), "cells": {k: halves(v) for k, v in series.items()}}
    json.dump(out, open(P("results/hunt/round8_spill_options.json"), "w"), indent=1)
    print(json.dumps(out["spa_is"]))


def disp_opt():
    from round7_quant import halves, spa_is
    days = {int(k): v for k, v in json.load(open(P("results/hunt/raw/round8_disp_days.json"))).items()}
    o = json.load(open(P("results/hunt/round8_sector_dispersion.json")))
    (d1, d2), (b1, b2) = o["disp_cuts"], o["breadth_cuts"]
    series = {}
    for nm, base in raw_daily(P("results/hunt/raw/round8_disp.json")).items():
        for bk, f in (("Dhigh", lambda x: x[0] >= d2), ("Dlow", lambda x: x[0] <= d1)):
            for td in (0, 1):
                series[f"{nm} {bk} tdte{td}"] = bucketed(base, lambda r: r[0] in days and f(days[r[0]]) and r[3] == td)
        series[f"{nm} unconditional"] = [r[:3] for r in base]
    out = {"vol_arm": {"spa_is": spa_is({k: v for k, v in series.items() if "unconditional" not in k}),
                       "cells": {k: halves(v) for k, v in series.items()}}}
    tb = P("results/hunt/raw/round7_trend_base.json")
    if os.path.exists(tb):
        base = next(iter(raw_daily(tb).values()))
        B = lambda r: (days.get(r[0]) or [0, None])[1]
        out["breadth_arm"] = {"base": halves([r[:3] for r in base]),
                              "high": halves(bucketed(base, lambda r: B(r) is not None and B(r) >= b2)),
                              "not_low": halves(bucketed(base, lambda r: B(r) is not None and B(r) > b1)),
                              "low_control": halves(bucketed(base, lambda r: B(r) is not None and B(r) <= b1))}
    json.dump(out, open(P("results/hunt/round8_disp_options.json"), "w"), indent=1)
    print(json.dumps(out["vol_arm"]["spa_is"]), json.dumps(out.get("breadth_arm", {}), indent=1))


if __name__ == "__main__":
    a = sys.argv[1:]
    os.makedirs(P("results/hunt/raw"), exist_ok=True)
    {"fetch-vix": fetch_vix, "fetch-sectors": fetch_sectors, "configs": configs, "disp": disp, "spill-opt": spill_opt,
     "disp-opt": disp_opt, "spill": lambda: spill(a[a.index("--deb") + 1] if "--deb" in a else None)}[a[0]]()
