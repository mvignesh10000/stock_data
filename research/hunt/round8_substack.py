#!/usr/bin/env python3
"""Round 9 (specs round8_substack_*.md): Part A index gates for the four Quantinuous-Substack ideas, NIFTY only.

  python3 research/hunt/round8_substack.py orb      # opening-range breakout, continuation after the break
  python3 research/hunt/round8_substack.py stadx    # two-timeframe SuperTrend + ADX intraday / swing
  python3 research/hunt/round8_substack.py stday    # weekly filter + daily SuperTrend flip, buy-stop
  python3 research/hunt/round8_substack.py ema      # weekly put-spread regime: Nifty above its 100-day EMA
Inputs: data/r13/idx_min.parquet, data/r13/idx_daily.parquet, results/hunt/round8_expiry_dates.json (from
round8_expiry_cycle.py precheck). Output: results/hunt/round8_substack_<name>.json. No options, no costs (Part A only).
"""
import json, math, os, sys
import numpy as np
import polars as pl

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
P = lambda *a: os.path.join(ROOT, *a)  # noqa: E731
M1515 = 359  # value at 15:15 = close of the 15:14 bar
PERIODS = {"2015-20": (20150101, 20201231), "2021-24": (20210101, 20241231), "2025-26": (20250101, 20261231)}


def tstat(x):
    x = np.asarray([v for v in x if np.isfinite(v)], float)
    if len(x) < 3:
        return {"n": int(len(x)), "mean": None, "t": None}
    return {"n": int(len(x)), "mean": round(float(x.mean()), 3), "t": round(float(x.mean() / (x.std(ddof=1) + 1e-12) * math.sqrt(len(x))), 2)}


def by_period(dates, vals):
    dates, vals = np.asarray(dates), np.asarray(vals, float)
    return {k: tstat(vals[(dates >= a) & (dates <= b)]) for k, (a, b) in PERIODS.items()}


def minute_days():
    x = pl.read_parquet(P("data/r13/idx_min.parquet")).sort("d", "m")
    out = {}
    for d, g in x.group_by("d", maintain_order=True):
        o, h, l, c = (np.full(375, np.nan) for _ in range(4))
        m = g["m"].to_numpy()
        for a, col in zip((o, h, l, c), ("open", "high", "low", "close")):
            a[m] = g[col].to_numpy()
        c = np.where(np.isnan(c), np.nan, c)
        for a in (o, h, l, c):  # forward fill gaps inside the day, back fill the head
            idx = np.where(~np.isnan(a), np.arange(375), 0)
            np.maximum.accumulate(idx, out=idx)
            a[:] = a[idx]
            if np.isnan(a[0]) and (~np.isnan(a)).any():
                a[: np.argmax(~np.isnan(a))] = a[np.argmax(~np.isnan(a))]
        out[int(d[0] if isinstance(d, tuple) else d)] = (o, h, l, c)
    return out


def expiry_set(trading):
    """Weekly + monthly expiry dates: from round8_expiry_dates.json (2019-02 on), every Thursday (previous trading day on a
    holiday) before that."""
    j = json.load(open(P("results/hunt/round8_expiry_dates.json")))
    e = set(j["weekly/T"]) | set(j["monthly/T"])
    import datetime as dt
    td = sorted(trading)
    ts = set(td)
    d = dt.date(2015, 1, 1)
    while d < dt.date(2019, 2, 14):
        if d.weekday() == 3:
            k = int(d.strftime("%Y%m%d"))
            while k not in ts and k > td[0]:
                k = int((dt.date(k // 10000, k // 100 % 100, k % 100) - dt.timedelta(days=1)).strftime("%Y%m%d"))
            e.add(k)
        d += dt.timedelta(days=1)
    return e


# ------------------------------------------------------------------ ORB
def orb():
    days = minute_days()
    td = sorted(days)
    E = expiry_set(td)
    nxt = {td[i]: td[i + 1] for i in range(len(td) - 1)}
    res = {}
    rows = {}
    for rng, mr in (("R15", 15), ("R30", 30)):
        for d in td:
            o, h, l, c = days[d]
            if np.isnan(c).all() or np.isnan(c[M1515]):
                continue
            rh, rl = np.nanmax(h[:mr]), np.nanmin(l[:mr])
            sig = None
            for s in range(mr, 316 - 4, 5):  # 5-min bars; signal bar close at minute s+4, last <= 14:30 (m 315)
                cl = c[s + 4]
                if cl > rh:
                    sig = (1, s + 4, cl); break
                if cl < rl:
                    sig = (-1, s + 4, cl); break
            if sig is None:
                continue
            side, t0, e = sig
            path = side * (c[t0 + 1:M1515 + 1] / e - 1) * 1e4
            dte = 0 if d in E else (1 if nxt.get(d) in E else 9)
            rows.setdefault(rng, []).append((d, side, path[-1], path.min(), dte))
    gate = {}
    for rng, r in rows.items():
        r = np.array(r, float)
        for lab, mask in (("all", np.ones(len(r), bool)), ("dte01", r[:, 4] <= 1)):
            x = r[mask]
            cell = {"signed_bps": by_period(x[:, 0], x[:, 2]),
                    "adverse_bps_mean": {k: tstat(x[(x[:, 0] >= a) & (x[:, 0] <= b)][:, 3])["mean"] for k, (a, b) in PERIODS.items()},
                    "wrong_side_03pct_share": {k: (round(float(np.mean(x[(x[:, 0] >= a) & (x[:, 0] <= b)][:, 2] < -30)), 3)) for k, (a, b) in PERIODS.items()}}
            res[f"{rng}/{lab}"] = cell
    c = res["R30/dte01"]
    g1 = c["signed_bps"]["2021-24"]["mean"] is not None and c["signed_bps"]["2021-24"]["mean"] >= 8 and c["signed_bps"]["2021-24"]["t"] >= 2 and c["signed_bps"]["2015-20"]["mean"] > 0
    g2 = c["signed_bps"]["2025-26"]["mean"] is not None and c["signed_bps"]["2025-26"]["mean"] > 0
    g3 = c["wrong_side_03pct_share"]["2021-24"] <= 0.25
    res["gate"] = {"1 IS >= +8 bps t >= 2 and 2015-20 > 0": bool(g1), "2 OOS > 0": bool(g2), "3 wrong-side share <= 25 %": bool(g3), "pass": bool(g1 and g2 and g3)}
    return res


# ------------------------------------------------------------------ SuperTrend / ADX
def supertrend(h, l, c, n=10, mult=3.0):
    """-> (direction +1/-1 array, line array). Wilder ATR (alpha 1/n); state runs through the whole series."""
    N = len(c)
    tr = np.empty(N)
    tr[0] = h[0] - l[0]
    tr[1:] = np.maximum.reduce([h[1:] - l[1:], np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])])
    atr = np.empty(N)
    atr[0] = tr[0]
    for i in range(1, N):
        atr[i] = tr[i] / n + atr[i - 1] * (1 - 1 / n) if i >= n else (atr[i - 1] * i + tr[i]) / (i + 1)
    hl2 = (h + l) / 2
    ub, lb = hl2 + mult * atr, hl2 - mult * atr
    fu, fl = ub.copy(), lb.copy()
    dr = np.ones(N, int)
    for i in range(1, N):
        fu[i] = ub[i] if (ub[i] < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = lb[i] if (lb[i] > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        if dr[i - 1] == 1:
            dr[i] = -1 if c[i] < fl[i] else 1
        else:
            dr[i] = 1 if c[i] > fu[i] else -1
    return dr, np.where(dr == 1, fl, fu)


def adx(h, l, c, n=14):
    N = len(c)
    up, dn = np.zeros(N), np.zeros(N)
    up[1:], dn[1:] = h[1:] - h[:-1], l[:-1] - l[1:]
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = np.empty(N)
    tr[0] = h[0] - l[0]
    tr[1:] = np.maximum.reduce([h[1:] - l[1:], np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])])
    a = 1 / n
    st, sp, sm = tr[0], pdm[0], mdm[0]
    pdi, mdi, dx = np.zeros(N), np.zeros(N), np.zeros(N)
    out = np.zeros(N)
    for i in range(N):
        if i:
            st, sp, sm = st * (1 - a) + tr[i] * a, sp * (1 - a) + pdm[i] * a, sm * (1 - a) + mdm[i] * a
        pdi[i], mdi[i] = (100 * sp / st, 100 * sm / st) if st > 0 else (0, 0)
        dx[i] = 100 * abs(pdi[i] - mdi[i]) / (pdi[i] + mdi[i]) if pdi[i] + mdi[i] > 0 else 0
        out[i] = dx[i] if i == 0 else out[i - 1] * (1 - a) + dx[i] * a
    return out, pdi, mdi


def bars(days, n):
    """Aggregate minute data to n-minute bars (bar k of a day = minutes [k n, (k+1) n)); -> dict of arrays + day/end-minute."""
    D, E, O, H, L, C = [], [], [], [], [], []
    for d in sorted(days):
        o, h, l, c = days[d]
        if np.isnan(c).all():
            continue
        for k in range(0, 375, n):
            e = min(k + n, 375)
            D.append(d); E.append(e - 1); O.append(o[k]); H.append(np.nanmax(h[k:e])); L.append(np.nanmin(l[k:e])); C.append(c[e - 1])
    return {k: np.array(v) for k, v in zip("D E O H L C".split(), (D, E, O, H, L, C))}


def run_pair(Hb, Lb, a, fresh, use_h, use_adx, intraday):
    """Sequential trades on L bars. -> list of (entry day, side, ret_bps)."""
    dH, _ = supertrend(Hb["H"], Hb["L"], Hb["C"])
    dL, _ = supertrend(Lb["H"], Lb["L"], Lb["C"])
    A, pdi, mdi = adx(Lb["H"], Lb["L"], Lb["C"])
    # last completed H bar for every L bar: compare (day, end minute)
    hkey = Hb["D"].astype(np.int64) * 1000 + Hb["E"]
    lkey = Lb["D"].astype(np.int64) * 1000 + Lb["E"]
    hi = np.searchsorted(hkey, lkey, side="right") - 1
    N = len(dL)
    trades, pos, ent, eday, flip_i = [], 0, 0.0, 0, -99
    for i in range(1, N):
        if dL[i] != dL[i - 1]:
            flip_i = i
        d, e, cl = Lb["D"][i], Lb["E"][i], Lb["C"][i]
        if pos:
            end_day = intraday and (e >= M1515 or Lb["D"][min(i + 1, N - 1)] != d)
            if dL[i] != pos or end_day:
                trades.append((eday, pos, pos * (cl / ent - 1) * 1e4)); pos = 0
            if pos:
                continue
        if not (29 <= e <= 315):  # entries 09:45 .. 14:30
            continue
        for side in (1, -1):
            if dL[i] != side:
                continue
            if use_h and dH[hi[i]] != side:
                continue
            if use_adx and not (A[i] > a and A[i] > A[i - 1] and (pdi[i] > mdi[i] if side == 1 else mdi[i] > pdi[i])):
                continue
            if fresh is True and not (i - flip_i <= 3 and Lb["D"][flip_i] == d):
                continue
            if fresh == "flip" and i != flip_i:
                continue
            pos, ent, eday = side, cl, d
            break
    return trades


def stadx():
    days = minute_days()
    res, cells = {}, {}
    for pair, (hn, ln, intr) in {"15m/3m": (15, 3, True), "60m/15m": (60, 15, False)}.items():
        Hb, Lb = bars(days, hn), bars(days, ln)
        ctrl = {"C1": run_pair(Hb, Lb, 0, "flip", False, False, intr), "C2": run_pair(Hb, Lb, 0, True, True, False, intr)}
        c2n = run_pair(Hb, Lb, 0, False, True, False, intr)
        for nm, tr in (("C1", ctrl["C1"]), ("C2fresh", ctrl["C2"]), ("C2nofresh", c2n)):
            t = np.array(tr, float)
            res[f"{pair}/{nm}"] = by_period(t[:, 0], t[:, 2]) if len(t) else {}
        for a in (20, 25):
            for fr in (True, False):
                tr = np.array(run_pair(Hb, Lb, a, fr, True, True, intr), float)
                key = f"{pair}/a{a}/{'fresh' if fr else 'nofresh'}"
                if not len(tr):
                    res[key] = {}; continue
                res[key] = by_period(tr[:, 0], tr[:, 2])
                shorts = tr[tr[:, 1] == -1]
                res[key]["short_IS_2021-24"] = tstat(shorts[(shorts[:, 0] >= 20210101) & (shorts[:, 0] <= 20241231)][:, 2])
                cells[key] = (tr, pair, fr)
    gate = {}
    for key, (tr, pair, fr) in cells.items():
        r = res[key]
        c1, c2 = res[f"{pair}/C1"]["2021-24"]["mean"], res[f"{pair}/C2{'fresh' if fr else 'nofresh'}"]["2021-24"]["mean"]
        i = r["2021-24"]
        ok1 = i["mean"] is not None and i["mean"] >= 12 and i["t"] >= 2.5 and (r["2015-20"]["mean"] or -1) > 0
        ok2 = i["mean"] is not None and i["mean"] - max(c1 or -99, c2 or -99) >= 4
        ok3 = (r["short_IS_2021-24"]["mean"] or -1) > 0
        ok4 = (r["2025-26"]["mean"] or -1) > 0
        gate[key] = {"1": bool(ok1), "2 beats controls by 4": bool(ok2), "3 short > 0": bool(ok3), "4 OOS > 0": bool(ok4), "pass": bool(ok1 and ok2 and ok3 and ok4)}
    res["gate"] = gate
    res["gate_any_pass"] = any(v["pass"] for v in gate.values())
    return res


# ------------------------------------------------------------------ daily SuperTrend, weekly filter
def stday():
    x = pl.read_parquet(P("data/r13/idx_daily.parquet")).sort("d").with_columns(pl.coalesce("p1520", "c").alias("cl")).drop_nulls("cl")
    d, o, h, l, c = (x[k].to_numpy() for k in ("d", "o", "h", "l", "cl"))
    N = len(d)
    wk = np.array([(int(v) // 10000, __import__("datetime").date(int(v) // 10000, int(v) // 100 % 100, int(v) % 100).isocalendar()[1]) for v in d])
    wid = np.cumsum(np.r_[0, (wk[1:] != wk[:-1]).any(1)])
    W = int(wid[-1]) + 1
    wo, wh, wl, wc = (np.zeros(W) for _ in range(4))
    for w in range(W):
        m = wid == w
        wo[w], wh[w], wl[w], wc[w] = o[m][0], h[m].max(), l[m].min(), c[m][-1]
    wdir, _ = supertrend(wh, wl, wc)
    wprev = np.array([wdir[wid[i] - 1] if wid[i] > 0 else 0 for i in range(N)])  # last completed week
    ddir, dline = supertrend(h, l, c)
    ret = {}
    for h_ in range(1, 80):
        ret[h_] = np.r_[c[h_:] / c[:-h_] - 1, np.full(h_, np.nan)]

    def trades(use_weekly):
        out = []
        i = 1
        pend = None  # (side, trigger, set_day_index)
        pos = 0
        while i < N:
            if pos == 0:
                if pend is not None:
                    side, trig = pend
                    hit = h[i] >= trig if side == 1 else l[i] <= trig
                    if hit:
                        fill = max(o[i], trig) if side == 1 else min(o[i], trig)
                        pos, ent, ei = side, fill, i
                        pend = None
                        if ddir[i] != pos:  # exit the same day
                            out.append((d[ei], pos, ei, i, pos * (c[i] / ent - 1))); pos = 0
                    elif ddir[i] != side:
                        pend = None
                if pos == 0 and pend is None and ddir[i] != ddir[i - 1] and (not use_weekly or wprev[i] == ddir[i]):
                    pend = (int(ddir[i]), h[i] if ddir[i] == 1 else l[i])
            else:
                if ddir[i] != pos:
                    out.append((d[ei], pos, ei, i, pos * (c[i] / ent - 1))); pos, pend = 0, None
            i += 1
        return out

    res = {}
    for nm, uw in (("weekly", True), ("noweekly", False)):
        t = trades(uw)
        rec = []
        for dd, side, ei, xi, r in t:
            hold = max(1, xi - ei)
            drift = side * np.nanmean(ret[min(hold, 79)])
            rec.append((dd, side, r * 1e4, (r - drift) * 1e4, hold))
        rec = np.array(rec, float)
        cell = {"n_trades": len(rec), "mean_hold_days": round(float(rec[:, 4].mean()), 1) if len(rec) else None,
                "raw_bps": by_period(rec[:, 0], rec[:, 2]), "excess_bps": by_period(rec[:, 0], rec[:, 3]), "excess_all": tstat(rec[:, 3])}
        for sd, lab in ((1, "long"), (-1, "short")):
            s = rec[rec[:, 1] == sd]
            cell[lab] = {"n": len(s), "raw_bps": by_period(s[:, 0], s[:, 2]) if len(s) else {}, "excess_all": tstat(s[:, 3]) if len(s) else {}}
        res[nm] = cell
    w, nw = res["weekly"], res["noweekly"]
    ex = w["excess_bps"]
    g1 = bool((ex["2015-20"]["mean"] or -1) > 0 and ((ex["2021-24"]["mean"] or -1) > 0 or (ex["2025-26"]["mean"] or -1) > 0) and
              ((w["excess_all"]["t"] or -9) >= 2 or (w["n_trades"] < 40 and (ex["2025-26"]["mean"] or -1) > 0)))
    g2 = any((w["short"]["raw_bps"].get(k, {}).get("mean") or -1) > 0 for k in ("2015-20", "2021-24", "2025-26"))
    g3 = (w["excess_all"]["mean"] or -99) >= (nw["excess_all"]["mean"] or 99)
    g4 = (w["excess_all"]["t"] or -9) >= 0.9
    res["gate"] = {"1 excess > 0 both halves, t >= 2": g1, "2 short > 0": bool(g2), "3 weekly helps": bool(g3), "4 t_excess >= 0.9": bool(g4), "pass": bool(g1 and g2 and g3 and g4)}
    return res


# ------------------------------------------------------------------ EMA100 regime
def ema():
    x = pl.read_parquet(P("data/r13/idx_daily.parquet")).sort("d").with_columns(pl.coalesce("p1520", "c").alias("cl")).drop_nulls("cl")
    d, c = x["d"].to_numpy(), x["cl"].to_numpy()
    E = sorted(e for e in expiry_set(set(d.tolist())) if e in set(d.tolist()))
    pos = {int(v): i for i, v in enumerate(d)}
    ema_ = lambda n: np.array(pl.Series(c).ewm_mean(span=n, adjust=False).to_list())  # noqa: E731
    sma200 = np.array(pl.Series(c).rolling_mean(200).to_list(), float)
    reg = {"EMA100": c > ema_(100), "EMA200": c > ema_(200), "SMA200": c > sma200}
    ed = np.array(E)
    wr = np.array([c[pos[E[k + 1]]] / c[pos[E[k]]] - 1 for k in range(len(E) - 1)])
    wd = ed[:-1]
    fall = wr < -0.01
    res = {"weeks": int(len(wr))}
    for nm, r in reg.items():
        on = np.array([bool(r[pos[e]]) and pos[e] >= 200 for e in wd])
        cell = {"on_share": round(float(on.mean()), 3)}
        for lab, (a, b) in {"IS 2015-24": (20150101, 20241231), "2015-19": (20150101, 20191231), "2020-24": (20200101, 20241231), "OOS 2025-26": (20250101, 20261231)}.items():
            m = (wd >= a) & (wd <= b)
            non, noff = (m & on).sum(), (m & ~on).sum()
            fon, foff = fall[m & on].mean(), fall[m & ~on].mean()
            pp = (fall[m & on].sum() + fall[m & ~on].sum()) / max(non + noff, 1)
            z = (fon - foff) / math.sqrt(max(pp * (1 - pp) * (1 / max(non, 1) + 1 / max(noff, 1)), 1e-12))
            pval = math.erfc(abs(z) / math.sqrt(2))
            cell[lab] = {"n_on": int(non), "n_off": int(noff), "fall_rate_on": round(float(fon), 4), "fall_rate_off": round(float(foff), 4),
                         "fall_rate_all": round(float(fall[m].mean()), 4), "ratio_on_off": round(float(fon / foff), 3) if foff else None,
                         "z": round(z, 2), "p_two_sided": round(pval, 4),
                         "mean_ret_on_bps": round(float(wr[m & on].mean() * 1e4), 1), "mean_ret_all_bps": round(float(wr[m].mean() * 1e4), 1),
                         "t_on_vs_all": round(float((wr[m & on].mean() - wr[m].mean()) / (wr[m & on].std(ddof=1) / math.sqrt(max(non, 2)) + 1e-12)), 2)}
        i, a_, b_, o_ = cell["IS 2015-24"], cell["2015-19"], cell["2020-24"], cell["OOS 2025-26"]
        g1 = i["ratio_on_off"] is not None and i["ratio_on_off"] <= 0.7 and i["p_two_sided"] <= 0.05 and a_["fall_rate_on"] < a_["fall_rate_off"] and b_["fall_rate_on"] < b_["fall_rate_off"]
        g2 = (i["mean_ret_on_bps"] - i["mean_ret_all_bps"]) >= 10 and i["t_on_vs_all"] >= 2
        g3 = o_["fall_rate_on"] <= o_["fall_rate_all"]
        g4 = cell["on_share"] >= 0.45
        cell["gate"] = {"1 fall rate ratio <= 0.7, p <= 0.05, both halves": bool(g1), "2 +10 bps, t >= 2": bool(g2), "3 OOS rate <= all": bool(g3), "4 on share >= 45 %": bool(g4), "pass": bool(g1 and g2 and g3 and g4)}
        res[nm] = cell
    return res


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__)
    res = {"orb": orb, "stadx": stadx, "stday": stday, "ema": ema}[name]()
    out = P(f"results/hunt/round8_substack_{name}.json")
    json.dump(res, open(out, "w"), indent=1)
    print(json.dumps(res.get("gate", {k: v.get("gate") for k, v in res.items() if isinstance(v, dict)}), indent=1))
    print(out)
