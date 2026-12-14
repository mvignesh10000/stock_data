#!/usr/bin/env python3
"""Round 10 trader specs (research/hunt/specs/round10_cpr_width.md, round10_value_area.md, round10_open_volume.md).
Three factor families no earlier round used: the Central Pivot Range (prior close location), the prior day's Market
Profile value area (time at price), and traded volume (Nifty 50 stocks' first-hour volume against their own norm).

Inputs (all read-only):
  data/r13/idx_min.parquet           Nifty 1-min 2015 on (m = minutes since 09:15; built by research/r13/idx.py)
  --vix FILE [--vix FILE]            India VIX 1-min, e.g. the debashis "INDIA VIX_minute.csv" and
                                     data/upstox/index/VIX_1min.parquet (later files win on the same minute)
  --stocks DIR                       Nifty 50 stock 1-min CSVs (Kaggle shreyashautomation/nifty50-1min-data,
                                     <SYM>-EQ_1min.csv with timestamp, ..., close, volume); open_volume only
Part A (no options, no costs) writes results/hunt/round10_<name>_index.json and the signal days to
results/hunt/raw/round10_<name>_signals.json:
  python3 research/hunt/round10_trader.py cpr  --vix F [--vix F]
  python3 research/hunt/round10_trader.py va
  python3 research/hunt/round10_trader.py rvol --vix F [--vix F] --stocks DIR
Part B (only for a spec whose gate passed) writes configs/hunt/round10_<name>.jsonl for opt_engine batch-sweep, then
scores the raw output (results/hunt/raw/round10_<name>.json) into results/hunt/round10_<name>.json:
  python3 research/hunt/round10_trader.py grid  cpr|va|rvol
  python3 research/hunt/round10_trader.py score cpr|va|rvol
"""
import json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.join(HERE, "..", "..")
SPLIT, HALF = 20250101, 20210101
NAMES = {"cpr": "cpr_width", "va": "value_area", "rvol": "open_volume"}
M0920, M1015, M1515 = 4, 59, 359  # close of the 09:19 / 10:14 / 15:14 bar = the 09:20 / 10:15 / 15:15 price


def P(*a):
    return os.path.join(ROOT, *a)


def args(flag):
    return [sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == flag]


# ---------------------------------------------------------------- data
def day_arrays(frame, cols):
    """polars frame d, m, cols... -> {d: {col: float array[375] forward filled}} (days with > 300 bars)."""
    out = {}
    for (d,), g in frame.sort("d", "m").partition_by("d", as_dict=True).items():
        if g.height <= 300 and "high" in cols:
            continue
        m = g["m"].to_numpy()
        day = {}
        for c in cols:
            a = np.full(375, np.nan)
            a[m] = g[c].to_numpy()
            for i in range(1, 375):  # forward fill
                if a[i] != a[i]:
                    a[i] = a[i - 1]
            for i in range(373, -1, -1):  # back fill the first bars
                if a[i] != a[i]:
                    a[i] = a[i + 1]
            day[c] = a
        out[int(d)] = day
    return out


def nifty():
    import polars as pl
    p = P("data/r13/idx_min.parquet")
    if not os.path.exists(p):
        sys.exit("data/r13/idx_min.parquet missing: build it with research/r13/idx.py (see research/hunt/HANDOFF.md)")
    x = pl.read_parquet(p).select("d", "m", "open", "high", "low", "close").filter(pl.col("m").is_between(0, 374))
    return day_arrays(x, ("open", "high", "low", "close"))


def vix():
    import round8_trader as r8
    files = args("--vix")
    if not files:
        sys.exit("pass --vix FILE (India VIX 1-min)")
    return {d: v["close"] for d, v in day_arrays(r8.read_bank(files), ("close",)).items()}


def imp(v, minutes):
    """VIX-implied 1-sigma move (fraction) over `minutes` of the 375-minute session."""
    return v / 100 * math.sqrt(minutes / 375 / 252)


# ---------------------------------------------------------------- stats
def mean_t(v):
    v = np.asarray(v, float)
    if len(v) < 3:
        return {"n": int(len(v))}
    sd = v.std(ddof=1)
    return {"n": int(len(v)), "mean": round(float(v.mean()), 4), "t": round(float(v.mean() / sd * math.sqrt(len(v))), 2) if sd else None}


def diff_t(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 3 or len(b) < 3:
        return {"n": [int(len(a)), int(len(b))]}
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return {"n": [int(len(a)), int(len(b))], "diff": round(float(a.mean() - b.mean()), 4), "t": round(float((a.mean() - b.mean()) / se), 2) if se else None}


def ols_t(y, X, names):
    y, X = np.asarray(y, float), np.column_stack([np.ones(len(y))] + [np.asarray(c, float) for c in X])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    s2 = e @ e / (len(y) - X.shape[1])
    se = np.sqrt(np.diag(s2 * np.linalg.pinv(X.T @ X))) + 1e-12
    return {n: [round(float(bb), 4), round(float(bb / ss), 2)] for n, bb, ss in zip(["const"] + names, b, se)}


PERIODS = (("2015-20", 0, HALF), ("2021-24", HALF, SPLIT), ("IS", 0, SPLIT), ("OOS", SPLIT, 99999999))


def by_period(rows, f):
    return {nm: f([r for r in rows if lo <= r["d"] < hi]) for nm, lo, hi in PERIODS if any(lo <= r["d"] < hi for r in rows)}


def qcuts(rows, key, qs):
    v = np.array([r[key] for r in rows if r["d"] < SPLIT])
    return [float(np.quantile(v, q)) for q in qs]


def save(name, index, signals):
    json.dump(index, open(P(f"results/hunt/round10_{name}_index.json"), "w"), indent=1)
    os.makedirs(P("results/hunt/raw"), exist_ok=True)
    json.dump(signals, open(P(f"results/hunt/raw/round10_{name}_signals.json"), "w"))
    print(json.dumps(index.get("gate"), indent=1))
    print(P(f"results/hunt/round10_{name}_index.json"))


def gate_ok(stat, lo_mean, lo_t):
    """stat: {"diff"|"mean": x, "t": t}; True when x >= lo_mean and t >= lo_t (both signs flipped for negative bars)."""
    x = stat.get("diff", stat.get("mean"))
    t = stat.get("t")
    if x is None or t is None:
        return False
    return (x >= lo_mean and t >= lo_t) if lo_mean >= 0 else (x <= lo_mean and t <= lo_t)


# ---------------------------------------------------------------- 1. CPR width
def cpr_rows(N, V):
    ds, rows = sorted(N), []
    for i in range(21, len(ds)):
        d, p = ds[i], ds[i - 1]
        a, b = N[p], N[d]
        if d not in V:
            continue
        H, L, C = float(a["high"].max()), float(a["low"].min()), float(a["close"][-1])
        piv, bc = (H + L + C) / 3, (H + L) / 2
        tc = 2 * piv - bc
        atr = np.mean([(N[q]["high"].max() - N[q]["low"].min()) / N[q]["close"][-1] for q in ds[i - 20:i]])
        o, p0, p1 = float(b["open"][0]), float(b["close"][M0920]), float(b["close"][M1515])
        iv = imp(float(V[d][M0920]), M1515 - M0920)
        rng = (b["high"][M0920 + 1:M1515 + 1].max() - b["low"][M0920 + 1:M1515 + 1].min()) / p0
        rows.append({"d": d, "w": abs(tc - bc) / piv * 100, "x": abs(C - bc) / (H - L) if H > L else 0.0,
                     "r1": (H - L) / C / atr, "atr_iv": atr / iv, "y": abs(math.log(p1 / p0)) / iv, "rg": rng / iv,
                     "s_cpr": 1 if o > max(tc, bc) else -1 if o < min(tc, bc) else 0, "s_gap": 1 if o > C else -1 if o < C else 0,
                     "ret": (p1 / p0 - 1) * 1e4})
    return rows


def cpr():
    rows = cpr_rows(nifty(), vix())
    out, sig = {"days": [rows[0]["d"], rows[-1]["d"], len(rows)]}, {}
    for key in ("w", "x"):
        q10, q20, q80, q90 = qcuts(rows, key, (.1, .2, .8, .9))
        for r in rows:
            r[key + "_q"] = 1 if r[key] <= q20 else 5 if r[key] >= q80 else 3
            r[key + "_n10"], r[key + "_w10"] = r[key] <= q10, r[key] >= q90
        mid = lambda z, k=key: [r for r in z if r[k + "_q"] == 3]  # noqa: E731
        out[key] = {"cuts_q10_q20_q80_q90": [q10, q20, q80, q90]}
        for tgt in ("y", "rg"):
            out[key][f"narrow_minus_mid_{tgt}"] = by_period(rows, lambda z, k=key, t=tgt: diff_t([r[t] for r in z if r[k + "_q"] == 1], [r[t] for r in mid(z)]))
            out[key][f"wide_minus_mid_{tgt}"] = by_period(rows, lambda z, k=key, t=tgt: diff_t([r[t] for r in z if r[k + "_q"] == 5], [r[t] for r in mid(z)]))
        out[key]["ols_y_IS"] = ols_t([r["y"] for r in rows if r["d"] < SPLIT],
                                     [[r[key + "_q"] == 1 for r in rows if r["d"] < SPLIT], [r[key + "_q"] == 5 for r in rows if r["d"] < SPLIT],
                                      [math.log(r["r1"]) for r in rows if r["d"] < SPLIT], [math.log(r["atr_iv"]) for r in rows if r["d"] < SPLIT]],
                                     ["narrow", "wide", "ln_prev_range_atr", "ln_atr_iv"])
        out[key]["dir_narrow_cpr"] = by_period(rows, lambda z, k=key: mean_t([r["s_cpr"] * r["ret"] for r in z if r[k + "_q"] == 1 and r["s_cpr"]]))
        out[key]["dir_narrow_gap_control"] = by_period(rows, lambda z, k=key: mean_t([r["s_gap"] * r["ret"] for r in z if r[k + "_q"] == 1 and r["s_cpr"]]))
    g = {}
    for key in ("w", "x"):
        o = out[key]
        for arm, bar in (("narrow", .10), ("wide", -.10)):
            s = o[f"{arm}_minus_mid_y"]
            tb = 2.5 if bar > 0 else -2.5
            ok = gate_ok(s.get("IS", {}), bar, tb) and all(gate_ok(s.get(h, {}), 0 if bar > 0 else -1e-9, 0 if bar > 0 else -1e-9) for h in ("2015-20", "2021-24", "OOS"))
            ok = ok and abs(o["ols_y_IS"][arm][1]) >= 2.5 and math.copysign(1, o["ols_y_IS"][arm][0]) == math.copysign(1, bar)
            g[f"{key}_{arm}"] = ok
        dn, dc = o["dir_narrow_cpr"], o["dir_narrow_gap_control"]
        g[f"{key}_dir"] = (gate_ok(dn.get("IS", {}), 10, 2.5) and all((dn.get(h, {}).get("mean") or 0) > 0 for h in ("2015-20", "2021-24", "OOS"))
                           and (dn["IS"]["mean"] - (dc.get("IS", {}).get("mean") or 0)) >= 5)
    out["gate"] = g
    for key in ("w", "x"):
        for cut in ("q20", "q10"):
            nk = (lambda r, k=key: r[k + "_q"] == 1) if cut == "q20" else (lambda r, k=key: r[k + "_n10"])
            wk = (lambda r, k=key: r[k + "_q"] == 5) if cut == "q20" else (lambda r, k=key: r[k + "_w10"])
            sig[f"{key} narrow {cut}"] = [r["d"] for r in rows if nk(r)]
            sig[f"{key} wide {cut}"] = [r["d"] for r in rows if wk(r)]
            sig[f"{key} dir {cut}"] = {str(r["d"]): r["s_cpr"] for r in rows if nk(r) and r["s_cpr"]}
    save("cpr_width", out, sig)


# ---------------------------------------------------------------- 2. value area (Market Profile 80 % rule)
def value_area(day, frac=.70):
    """TPO profile of one day: 13 periods of 30 minutes, bin = 0.02 % of the close (at least 1 point).
    POC = bin with most TPOs (tie: nearest the range midpoint); VA grows from the POC one bin at a time on the side with
    more TPOs (tie: above) until it holds >= 70 % of all TPOs. Returns (VAL, VAH, POC price)."""
    b = max(1.0, round(float(day["close"][-1]) * 0.0002))
    lo0 = math.floor(day["low"].min() / b)
    cnt = np.zeros(math.floor(day["high"].max() / b) - lo0 + 1)
    for k in range(13):
        s = slice(30 * k, min(30 * k + 30, 375))
        cnt[math.floor(day["low"][s].min() / b) - lo0: math.floor(day["high"][s].max() / b) - lo0 + 1] += 1
    mid = (len(cnt) - 1) / 2
    poc = max(range(len(cnt)), key=lambda i: (cnt[i], -abs(i - mid)))
    a = z = poc
    tot = cnt[poc]
    while tot < frac * cnt.sum():
        up = cnt[z + 1] if z + 1 < len(cnt) else -1
        dn = cnt[a - 1] if a > 0 else -1
        if up >= dn:
            z += 1
            tot += up
        else:
            a -= 1
            tot += dn
    return (lo0 + a) * b, (lo0 + z + 1) * b, (lo0 + poc + .5) * b


def va_walk(b, m_t, side, tgt):
    """From the bar after m_t to 15:15: (hit, exit price) with exit at the target on first touch."""
    for m in range(m_t + 1, M1515 + 1):
        if (side > 0 and b["high"][m] >= tgt) or (side < 0 and b["low"][m] <= tgt):
            return 1, tgt
    return 0, float(b["close"][M1515])


def va_rows(N):
    ds, sig, ctl = sorted(N), [], []
    slots = [30 * k + 29 for k in range(1, 8)]  # period closes 10:14 .. 13:14
    for i in range(1, len(ds)):
        d, a, b = ds[i], N[ds[i - 1]], N[ds[i]]
        val, vah, _ = value_area(a)
        o = float(b["open"][0])
        inside = lambda m: val <= b["close"][m] <= vah  # noqa: E731
        side = -1 if o > vah else 1 if o < val else 0
        done = False
        if side:
            for k, m_t in enumerate(slots, start=1):
                if inside(30 * k - 1) and inside(m_t):
                    tgt, p = (vah if side > 0 else val), float(b["close"][m_t])
                    hit, px = va_walk(b, m_t, side, tgt)
                    sig.append({"d": d, "m": m_t, "side": side, "dist": abs(tgt - p) / p * 1e4, "hit": hit, "F": side * (px / p - 1) * 1e4,
                                "F1515": side * (b["close"][M1515] / p - 1) * 1e4})
                    done = True
                    break
        if done or side:
            continue
        for m_t in slots:  # control: days that opened inside value, every period close inside value, toward the farther edge
            if inside(m_t):
                p = float(b["close"][m_t])
                sd = 1 if vah - p > p - val else -1
                tgt = vah if sd > 0 else val
                hit, px = va_walk(b, m_t, sd, tgt)
                ctl.append({"d": d, "m": m_t, "dist": abs(tgt - p) / p * 1e4, "hit": hit, "F": sd * (px / p - 1) * 1e4})
    return sig, ctl


def va():
    sig, ctl = va_rows(nifty())
    edges = [float(np.quantile([r["dist"] for r in sig if r["d"] < SPLIT], q)) for q in (.2, .4, .6, .8)]
    cell = lambda r: (int(np.searchsorted(edges, r["dist"])), r["m"] >= 119)  # noqa: E731  (distance quintile, before/after 11:15)
    base = {}
    for r in ctl:
        if r["d"] < SPLIT:
            base.setdefault(cell(r), []).append((r["hit"], r["F"]))
    for r in sig:
        c = base.get(cell(r), [])
        r["x_hit"] = r["hit"] - (np.mean([h for h, _ in c]) if c else np.nan)
        r["x_F"] = r["F"] - (np.mean([f for _, f in c]) if c else np.nan)
    sig = [r for r in sig if r["x_hit"] == r["x_hit"]]
    out = {"signals": len(sig), "control_rows": len(ctl), "dist_quintile_edges_bps": edges,
           "hit_rate": by_period(sig, lambda z: mean_t([r["hit"] for r in z])),
           "excess_hit": by_period(sig, lambda z: mean_t([r["x_hit"] for r in z])),
           "F_bps": by_period(sig, lambda z: mean_t([r["F"] for r in z])),
           "excess_F_bps": by_period(sig, lambda z: mean_t([r["x_F"] for r in z])),
           "F1515_bps": by_period(sig, lambda z: mean_t([r["F1515"] for r in z])),
           "by_side_IS": {s: mean_t([r["F"] for r in sig if r["side"] == v and r["d"] < SPLIT]) for s, v in (("from_above", -1), ("from_below", 1))}}
    xh, xf, f = out["excess_hit"], out["excess_F_bps"], out["F_bps"]
    out["gate"] = {"pass": gate_ok(xh.get("IS", {}), .10, 2.5) and gate_ok(f.get("IS", {}), 10, 2.5) and (xf.get("IS", {}).get("mean") or 0) > 0
                   and all((xh.get(h, {}).get("mean") or 0) > 0 and (f.get(h, {}).get("mean") or 0) > 0 for h in ("2015-20", "2021-24", "OOS"))}
    save("value_area", out, {str(r["d"]): [r["m"], r["side"]] for r in sig})


# ---------------------------------------------------------------- 3. opening volume
def stocks_first_hour(folder):
    """{d: {sym: (first-hour volume, first-hour turnover)}} from <SYM>-EQ_1min.csv files."""
    import polars as pl
    out = {}
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".csv"):
            continue
        x = pl.read_csv(os.path.join(folder, fn), infer_schema_length=10000)
        cols = {c.lower(): c for c in x.columns}
        t = x[cols.get("timestamp") or cols.get("date") or cols.get("ts")].cast(pl.Utf8).str.slice(0, 16).str.replace("T", " ")
        x = pl.DataFrame({"t": t, "c": x[cols["close"]].cast(pl.Float64), "v": x[cols["volume"]].cast(pl.Float64)})
        x = x.with_columns(pl.col("t").str.slice(0, 10).str.replace_all("-", "").cast(pl.Int64).alias("d"),
                           (pl.col("t").str.slice(11, 2).cast(pl.Int32) * 60 + pl.col("t").str.slice(14, 2).cast(pl.Int32) - 555).alias("m"))
        g = x.filter(pl.col("m").is_between(0, 59)).group_by("d").agg(pl.col("v").sum(), (pl.col("v") * pl.col("c")).sum().alias("tv"), pl.len().alias("k"))
        sym = fn.split("-EQ")[0].split("_1min")[0]
        for d, v, tv, k in g.select("d", "v", "tv", "k").iter_rows():
            if k >= 50 and v > 0:
                out.setdefault(int(d), {})[sym] = (v, tv)
    return out


def rvol_rows(N, V, S):
    import bisect
    ds, nd = sorted(d for d in S if d in N and d in V), sorted(N)
    hist, rows = {}, []
    for i, d in enumerate(ds):
        ratios = []
        for sym, (v, tv) in S[d].items():
            h = hist.get(sym, [])
            if len(h) >= 15:
                ratios.append(v / np.mean([x[0] for x in h[-20:]]))
        prev = [sum(x[1] for x in S[q].values()) / max(len(S[q]), 1) for q in ds[max(0, i - 20):i]]
        tv_now = sum(x[1] for x in S[d].values()) / len(S[d])
        for sym, x in S[d].items():
            hist.setdefault(sym, []).append(x)
        k = bisect.bisect_left(nd, d)
        if len(ratios) < 40 or len(prev) < 15 or k == 0:
            continue
        b, pd_ = N[d], nd[k - 1]
        o, p10, p15, c0 = float(b["open"][0]), float(b["close"][M1015]), float(b["close"][M1515]), float(N[pd_]["close"][-1])
        iv = imp(float(V[d][M1015]), M1515 - M1015)
        ib = (b["high"][:M1015 + 1].max() - b["low"][:M1015 + 1].min()) / o / imp(float(V[d][M1015]), 60)
        r30 = float(b["close"][29]) / o - 1
        rows.append({"d": d, "rvol": float(np.median(ratios)), "tvr": tv_now / float(np.mean(prev)), "ib": ib, "gap": abs(o / c0 - 1) * 100,
                     "y": abs(math.log(p15 / p10)) / iv, "rg": (b["high"][M1015 + 1:M1515 + 1].max() - b["low"][M1015 + 1:M1515 + 1].min()) / p10 / iv,
                     "r30": r30, "ret": (p15 / p10 - 1) * 1e4})
    return rows


def rvol():
    folder = (args("--stocks") or [None])[0]
    if not folder:
        sys.exit("pass --stocks DIR (Nifty 50 stock 1-min CSVs with volume)")
    N = nifty()
    rows = rvol_rows(N, vix(), stocks_first_hour(folder))
    out, sig = {"days": [rows[0]["d"], rows[-1]["d"], len(rows)]}, {}
    q10, q20, q80, q90 = qcuts(rows, "rvol", (.1, .2, .8, .9))
    a80 = qcuts([dict(r, a=abs(r["r30"])) for r in rows], "a", (.8,))[0]
    for r in rows:
        r["q"] = 1 if r["rvol"] <= q20 else 5 if r["rvol"] >= q80 else 3
        r["rev"] = -1 if r["r30"] > 0 else 1
    mid = lambda z: [r for r in z if r["q"] == 3]  # noqa: E731
    out["cuts_q10_q20_q80_q90"], out["abs_r30_q80"] = [q10, q20, q80, q90], a80
    for tgt in ("y", "rg"):
        out[f"high_minus_mid_{tgt}"] = by_period(rows, lambda z, t=tgt: diff_t([r[t] for r in z if r["q"] == 5], [r[t] for r in mid(z)]))
        out[f"low_minus_mid_{tgt}"] = by_period(rows, lambda z, t=tgt: diff_t([r[t] for r in z if r["q"] == 1], [r[t] for r in mid(z)]))
    is_ = [r for r in rows if r["d"] < SPLIT]
    out["ols_y_IS"] = ols_t([r["y"] for r in is_], [[math.log(r["rvol"]) for r in is_], [math.log(max(r["ib"], 1e-6)) for r in is_], [r["gap"] for r in is_]],
                            ["ln_rvol", "ln_ib_ratio", "abs_gap_pct"])
    out["ols_y_IS_turnover"] = ols_t([r["y"] for r in is_], [[math.log(r["tvr"]) for r in is_], [math.log(max(r["ib"], 1e-6)) for r in is_], [r["gap"] for r in is_]],
                                     ["ln_turnover_ratio", "ln_ib_ratio", "abs_gap_pct"])
    out["reversal_high"] = by_period(rows, lambda z: mean_t([r["rev"] * r["ret"] for r in z if r["q"] == 5 and abs(r["r30"]) >= a80]))
    out["reversal_mid_control"] = by_period(rows, lambda z: mean_t([r["rev"] * r["ret"] for r in z if r["q"] == 3 and abs(r["r30"]) >= a80]))
    g = {}
    for arm, bar in (("high", .10), ("low", -.10)):
        s = out[f"{arm}_minus_mid_y"]
        ok = gate_ok(s.get("IS", {}), bar, 2.5 if bar > 0 else -2.5)
        ok = ok and ((s.get("OOS", {}).get("diff") or 0) * bar > 0)
        ok = ok and out["ols_y_IS"]["ln_rvol"][1] >= 2.5  # more volume, more movement, beyond the first-hour range
        g[arm] = ok
    rv, rc = out["reversal_high"], out["reversal_mid_control"]
    g["reversal"] = (gate_ok(rv.get("IS", {}), 10, 2.5) and (rv.get("OOS", {}).get("mean") or 0) > 0
                     and rv["IS"]["mean"] - (rc.get("IS", {}).get("mean") or 0) >= 5)
    out["gate"] = g
    for cut, hi, lo in (("q20", lambda r: r["q"] == 5, lambda r: r["q"] == 1), ("q10", lambda r: r["rvol"] >= q90, lambda r: r["rvol"] <= q10)):
        sig[f"high {cut}"] = [r["d"] for r in rows if hi(r)]
        sig[f"low {cut}"] = [r["d"] for r in rows if lo(r)]
        sig[f"rev {cut}"] = {str(r["d"]): r["rev"] for r in rows if hi(r) and abs(r["r30"]) >= a80}
    save("open_volume", out, sig)


# ---------------------------------------------------------------- Part B
def leg(side, opt, n=0):
    return {"side": side, "opt": opt, "strike": {"mode": "otm", "n": n} if n else {"mode": "atm"}}


STRUCT = {
    "straddle": lambda s: [leg("buy", "CE"), leg("buy", "PE")],
    "fly150": lambda s: [leg("sell", "CE"), leg("sell", "PE"), leg("buy", "CE", 3), leg("buy", "PE", 3)],
    "fly200": lambda s: [leg("sell", "CE"), leg("sell", "PE"), leg("buy", "CE", 4), leg("buy", "PE", 4)],
    "buy": lambda s: [leg("buy", "CE" if s > 0 else "PE")],
    "ds100": lambda s: [leg("buy", "CE" if s > 0 else "PE"), leg("sell", "CE" if s > 0 else "PE", 2)],
}


def cfg(cid, entry, struct, side, dates, sl, tgt=0):
    overall = {"sl_mtm": sl} | ({"tgt_mtm": tgt} if tgt else {})
    s = {"kind": "algotest", "name": cid, "entry_time": entry, "exit_time": "15:15", "no_reentry_after": entry, "underlying": "cash",
         "legs": STRUCT[struct](side), "square_off": "partial", "trail_to_breakeven": "none", "overall": overall,
         "sizing": {"mode": "fixed", "multiplier": 1}, "allowed_dates": sorted(int(d) for d in dates)}
    return {"id": cid, "config": {"strategy": s, "exec": {"lot_size": 65}}}


def hhmm(m):
    return f"{9 + (m + 16) // 60:02d}:{(m + 16) % 60:02d}"  # bar index m closes at 09:15 + m + 1 minutes


def grid(spec):
    name = NAMES[spec]
    sg = json.load(open(P(f"results/hunt/raw/round10_{name}_signals.json")))
    gate = json.load(open(P(f"results/hunt/round10_{name}_index.json")))["gate"]
    out = []
    if spec == "cpr":
        for key in ("w", "x"):
            for cut in ("q20", "q10"):
                if gate[f"{key}_narrow"]:
                    for sl in (1500, 2000):
                        out.append(cfg(f"R10C {key} narrow {cut} straddle sl{sl}|all", "09:20", "straddle", 0, sg[f"{key} narrow {cut}"], sl))
                if gate[f"{key}_wide"]:
                    for st in ("fly150", "fly200"):
                        out.append(cfg(f"R10C {key} wide {cut} {st} sl1500|all", "09:20", st, 0, sg[f"{key} wide {cut}"], 1500))
                if gate[f"{key}_dir"]:
                    dd = sg[f"{key} dir {cut}"]
                    for s, nm in ((1, "up"), (-1, "dn")):
                        out.append(cfg(f"R10C {key} dir {cut} ds100 sl1500|{nm}", "09:20", "ds100", s, [d for d, v in dd.items() if v == s], 1500))
    elif spec == "va" and gate["pass"]:
        by = {}
        for d, (m, s) in sg.items():
            by.setdefault((m, s), []).append(d)
        for st in ("buy", "ds100"):
            for sl in (1000, 1500):
                for tgt in (0, 1500):
                    for (m, s), dd in sorted(by.items()):
                        out.append(cfg(f"R10V {st} sl{sl} tgt{tgt}|{hhmm(m)} {'up' if s > 0 else 'dn'}", hhmm(m), st, s, dd, sl, tgt))
    elif spec == "rvol":
        for cut in ("q20", "q10"):
            if gate["high"]:
                for sl in (1500, 2000):
                    out.append(cfg(f"R10R high {cut} straddle sl{sl}|all", "10:15", "straddle", 0, sg[f"high {cut}"], sl))
            if gate["low"]:
                for st in ("fly150", "fly200"):
                    out.append(cfg(f"R10R low {cut} {st} sl1500|all", "10:15", st, 0, sg[f"low {cut}"], 1500))
            if gate["reversal"]:
                for sl in (1000, 1500):
                    for s, nm in ((1, "up"), (-1, "dn")):
                        out.append(cfg(f"R10R rev {cut} buy sl{sl}|{nm}", "10:15", "buy", s, [d for d, v in sg[f"rev {cut}"].items() if v == s], sl))
    if not out:
        sys.exit(f"{name}: no Part A gate passed, so there is nothing to run (record the Part A result)")
    p = P(f"configs/hunt/round10_{name}.jsonl")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in out)
    print(p, len(out), "configs")


def score(spec):
    sys.path.insert(0, os.path.join(HERE, "..", "r15"))
    from score import load  # noqa: E402
    from round5_tod import line, spa_is  # noqa: E402
    name = NAMES[spec]
    joined = {}
    for cid, rows in load(P(f"results/hunt/raw/round10_{name}.json")).items():
        cell = cid.split("|")[0]
        by = joined.setdefault(cell, {})
        for r in rows:
            a = by.setdefault(int(r[0]), [int(r[0]), 0.0, 0.0])
            a[1] += r[1]
            a[2] = max(a[2], r[2])
    joined = {k: sorted(v.values()) for k, v in joined.items()}
    lines = {k: line(v) for k, v in joined.items()}
    ok = {k: v for k, v in lines.items() if v["is"].get("trades", 0) >= 30 and (v["is"].get("peak_margin") or 9e9) <= 100000
          and (v["is"].get("worst_day_pct") or -99) >= -3 and (v["is"].get("worst_week_pct") or -99) >= -5}
    pick = max(ok, key=lambda k: ok[k]["is"]["per_month_pct"]) if ok else None
    out = {"cells": lines, "is_pick": pick, "spa_is": spa_is(joined)}
    if pick:
        key = pick.split()
        nb = [c for c in lines if c != pick and len(c.split()) == len(key) and sum(a != b for a, b in zip(c.split(), key)) == 1]
        out["pick_oos"] = lines[pick]["oos"]
        out["neighbours_oos_positive"] = f"{sum((lines[c]['oos'].get('per_month_pct') or 0) > 0 for c in nb)}/{len(nb)}"
    json.dump(out, open(P(f"results/hunt/round10_{name}.json"), "w"), indent=1)
    print(json.dumps({k: out[k] for k in out if k != "cells"}))


if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    if c in ("grid", "score"):
        {"grid": grid, "score": score}[c](sys.argv[2])
    elif c in ("cpr", "va", "rvol"):
        {"cpr": cpr, "va": va, "rvol": rvol}[c]()
    else:
        sys.exit(__doc__)
