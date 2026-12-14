#!/usr/bin/env python3
"""Round 10 scout specs, Part A (index-level gates; no options, no costs). One subcommand per spec:

  shape  round10_scout_realized_shape   signed semivariance / skewness / jump share today -> next-day realised/implied
  path   round10_scout_path_efficiency  efficiency ratio / variance ratio of the morning -> afternoon whipsaw
  jump   round10_scout_jump_iv_drift    IV drift after a Lee-Mykland price jump (arm A) or an IV-only shock (arm B)
  zoo    round10_scout_indicator_zoo    20 textbook indicators / candlesticks x 2 sides x 2 timeframes, FDR + SPA_c

  python3 research/hunt/round10_scout.py shape|path|zoo|jump --deb <clean debashis dir>   (--deb: INDIA VIX_minute.csv)
Outputs results/hunt/round10_scout_<name>.json. Inputs: data/r13/idx_min.parquet, India VIX (debashis CSV + Upstox lake),
jump also the sim store (data/sim). Prices are read as in the other round-10 scripts: the 09:20 price is the close of the
09:19 bar (m = 4), 12:30 is m = 194, 15:15 is m = 359 (m = minutes since 09:15).
"""
import json, math, os, sys
import numpy as np
import pandas as pd
import polars as pl
from scipy.special import ndtr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
sys.path.insert(0, os.path.join(HERE, "..", "sim"))
ROOT = os.path.join(HERE, "..", "..")
SPLIT, HALF = 20250101, 20210101
M0920, M1230, M1515 = 4, 194, 359
PERIODS = {"is": (0, SPLIT), "2015-20": (0, HALF), "2021-24": (HALF, SPLIT), "oos": (SPLIT, 10 ** 9)}


def P(*a):
    return os.path.join(ROOT, *a)


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


# ------------------------------------------------------------------ data
def ffill(A):
    A = A.copy()
    for j in range(1, A.shape[1]):
        m = np.isnan(A[:, j])
        A[m, j] = A[m, j - 1]
    return A


def load_ohlc():
    x = pl.read_parquet(P("data/r13/idx_min.parquet")).select("d", "m", "open", "high", "low", "close").filter(pl.col("m").is_between(0, 374))
    dates = np.array(sorted(x["d"].unique().to_list()))
    di = np.searchsorted(dates, x["d"].to_numpy())
    out = {}
    for k in ("open", "high", "low", "close"):
        A = np.full((len(dates), 375), np.nan)
        A[di, x["m"].to_numpy()] = x[k].to_numpy()
        out[k] = A
    cover = (~np.isnan(out["close"])).mean(axis=1)
    keep = cover >= 0.8
    out = {k: ffill(v[keep]) for k, v in out.items()}
    return dates[keep], out["open"], out["high"], out["low"], out["close"]


def load_vix_matrix(dates, deb):
    from round10_risk_study import load_vix
    v = load_vix(os.path.join(deb, "INDIA VIX_minute.csv") if deb else None)
    A = np.full((len(dates), 375), np.nan)
    for i, d in enumerate(dates):
        if int(d) in v:
            A[i] = v[int(d)]
    A[A <= 0] = np.nan
    return ffill(A)


def expiry_days():
    """Union of monthly T and weekly T expiries (round8_expiry_dates.json), used only for a tdte label."""
    d = json.load(open(P("results/hunt/round8_expiry_dates.json")))
    wk = sorted(d["weekly/T"])
    mo = [x for x in d["monthly/T"] if x < wk[0]]
    return np.array(sorted(set(mo + wk)))


def tdte_labels(dates, cap=4):
    ex = expiry_days()
    pos = np.searchsorted(ex, dates)  # first expiry >= date
    out = np.full(len(dates), cap)
    for i in range(len(dates)):
        if pos[i] < len(ex):
            out[i] = min(cap, int(np.searchsorted(dates, ex[pos[i]]) - i))
    return out


# ------------------------------------------------------------------ statistics
def tstat(x):
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    if len(x) < 5 or x.std(ddof=1) == 0:
        return dict(n=len(x), mean=None, t=None)
    return dict(n=int(len(x)), mean=float(x.mean()), t=float(x.mean() / x.std(ddof=1) * math.sqrt(len(x))))


def welch(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    a, b = a[~np.isnan(a)], b[~np.isnan(b)]
    if len(a) < 5 or len(b) < 5:
        return dict(diff=None, t=None, n=[len(a), len(b)])
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return dict(diff=float(a.mean() - b.mean()), t=float((a.mean() - b.mean()) / se) if se else None, n=[int(len(a)), int(len(b))])


def nw_ols(y, X, lags=5):
    """OLS with Newey-West (Bartlett) standard errors; rows are consecutive observations. -> (beta, t) with the constant first."""
    X1 = np.column_stack([np.ones(len(y)), X])
    b, *_ = np.linalg.lstsq(X1, y, rcond=None)
    e = y - X1 @ b
    xe = X1 * e[:, None]
    S = xe.T @ xe
    for l in range(1, lags + 1):
        G = xe[l:].T @ xe[:-l]
        S += (1 - l / (lags + 1)) * (G + G.T)
    XtXi = np.linalg.inv(X1.T @ X1)
    V = XtXi @ S @ XtXi
    return b, b / np.sqrt(np.diag(V))


def per_mask(dates, name):
    lo, hi = PERIODS[name]
    return (dates >= lo) & (dates < hi)


def tail_gate(dates, sig, tgt, ctrl, bar, hyp_sign=None):
    """Quintile tails of `sig` cut on in-sample days: spread = mean(tgt | Q1) - mean(tgt | Q5), by period; NW t of sig on tgt
    with the controls, in-sample. Pass: IS |spread| >= bar and |t| >= 2.5, NW |t| >= 2.5, same sign in both IS halves and OOS,
    OOS spread >= half the IS spread."""
    ok = ~np.isnan(sig) & ~np.isnan(tgt) & ~np.isnan(ctrl).any(axis=1)
    ins = ok & per_mask(dates, "is")
    if ins.sum() < 200:
        return dict(n_is=int(ins.sum()), passed=False)
    lo, hi = np.quantile(sig[ins], [0.2, 0.8])
    out = {"cuts": [float(lo), float(hi)]}
    for p in PERIODS:
        m = ok & per_mask(dates, p)
        out[p] = welch(tgt[m & (sig <= lo)], tgt[m & (sig >= hi)])
    b, t = nw_ols(tgt[ins], np.column_stack([sig[ins], ctrl[ins]]))
    out["nw_beta"], out["nw_t"] = float(b[1]), float(t[1])
    sp = {p: out[p]["diff"] for p in PERIODS}
    i = sp["is"]
    ok_all = (i is not None and abs(i) >= bar and abs(out["is"]["t"] or 0) >= 2.5 and abs(t[1]) >= 2.5
              and all(sp[p] is not None and sp[p] * i > 0 for p in ("2015-20", "2021-24", "oos")) and abs(sp["oos"]) >= abs(i) / 2)
    out["passed"] = bool(ok_all)
    return out


def brief(g):
    if not g or "is" not in g:
        return g
    f = lambda p: (None if g[p]["diff"] is None else round(g[p]["diff"], 4), None if g[p]["t"] is None else round(g[p]["t"], 2))
    return {"spread_t": {p: f(p) for p in PERIODS}, "nw_t": round(g["nw_t"], 2), "passed": g["passed"]}


# ------------------------------------------------------------------ shared market quantities
def implied(vix_pts, minutes):
    return vix_pts / 100 * math.sqrt(minutes / (375 * 252))


def logret(C, a, b):
    return np.diff(np.log(C[:, a:b + 1]), axis=1)


# ------------------------------------------------------------------ shape
def shape_signals(r):
    rv = np.nansum(r ** 2, axis=1)
    rsm = np.nansum(np.where(r < 0, r ** 2, 0), axis=1)
    rsp = np.nansum(np.where(r > 0, r ** 2, 0), axis=1)
    bv = (math.pi / 2) * np.nansum(np.abs(r[:, 1:]) * np.abs(r[:, :-1]), axis=1)
    n = r.shape[1]
    with np.errstate(all="ignore"):
        return dict(sjv=(rsp - rsm) / rv, rsk=math.sqrt(n) * np.nansum(r ** 3, axis=1) / rv ** 1.5,
                    js=np.maximum(rv - bv, 0) / rv, rsm_rv=rsm / rv), rv


def cmd_shape(deb):
    dates, O, H, L, C = load_ohlc()
    V = load_vix_matrix(dates, deb)
    D = len(dates)
    ms5 = np.arange(M0920, 370, 5)
    out = {"days": int(D)}
    nxt = lambda a: np.append(a[1:], np.nan)
    rv_day = np.sqrt(np.nansum(logret(C, M0920, M1515) ** 2, axis=1))
    q = np.log(rv_day / implied(V[:, M0920], M1515 - M0920))
    q_next = nxt(q)
    for label, grid in (("5min", ms5), ("1min", np.arange(M0920, 370))):
        r = np.diff(np.log(C[:, grid]), axis=1)
        sig, rv = shape_signals(r)
        ctrl = np.column_stack([np.log(rv), np.log(V[:, 369]), nxt(np.log(V[:, M0920]))])
        res = {}
        for name, s in sig.items():
            res[name] = tail_gate(dates, s, q_next, ctrl, 0.10)
        out[label] = {k: brief(v) for k, v in res.items()}
        if label == "5min":
            out["gate"] = {k: res[k]["passed"] for k in ("sjv", "rsk", "js")}
            out["rsm_rv_reported"] = res["rsm_rv"]["passed"]
    out["gate"]["pass"] = any(out["gate"].values())
    json.dump(out, open(P("results/hunt/round10_scout_shape.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


# ------------------------------------------------------------------ path
def path_stats(C, a, b):
    """ER (net / distance), VR (15-min variance ratio over whole 15-min blocks), ac5 on the window closes C[a..b]."""
    r1 = np.diff(np.log(C[:, a:b + 1]), axis=1)
    dist = np.nansum(np.abs(r1), axis=1)
    with np.errstate(all="ignore"):
        er = np.abs(np.log(C[:, b] / C[:, a])) / dist
        nb = (b - a) // 15
        e15 = a + 15 * nb
        c15 = np.log(C[:, a:e15 + 1:15])
        r15 = np.diff(c15, axis=1)
        vr = np.nanvar(r15, axis=1, ddof=1) / (15 * np.nanvar(np.diff(np.log(C[:, a:e15 + 1]), axis=1), axis=1, ddof=1))
        r5 = np.diff(np.log(C[:, a:b + 1:5]), axis=1)
        x, y = r5[:, 1:], r5[:, :-1]
        ac = np.nansum(x * y, axis=1) / np.sqrt(np.nansum(x ** 2, axis=1) * np.nansum(y ** 2, axis=1))
    return er, vr, ac


def whip(H, L, C, a, b, vix_at, minutes):
    """W = (log range - |net move|) over closes/highs/lows from bar a to bar b, in VIX-implied-move units."""
    with np.errstate(all="ignore"):
        rng = np.log(np.nanmax(H[:, a:b + 1], axis=1) / np.nanmin(L[:, a:b + 1], axis=1))
        net = np.abs(np.log(C[:, b] / C[:, a]))
        return (rng - net) / implied(vix_at, minutes)


def cmd_path(deb):
    dates, O, H, L, C = load_ohlc()
    V = load_vix_matrix(dates, deb)
    tdte = tdte_labels(dates)
    dummies = np.column_stack([(tdte == k).astype(float) for k in range(4)])
    nxt = lambda a: np.append(a[1:], np.nan)
    out = {"days": int(len(dates)), "tests": {}}
    gate_cells = {}
    for T, tag in ((M1230, "12:30"), (134, "11:30")):
        er, vr, ac = path_stats(C, M0920, T)
        er_pm, vr_pm, _ = path_stats(C, T + 1, M1515)
        impl_am, impl_pm = implied(V[:, M0920], T - M0920), implied(V[:, T], M1515 - T)
        r_am = logret(C, M0920, T)
        size = np.abs(np.log(C[:, T] / C[:, M0920])) / impl_am
        rv_am = np.sqrt(np.nansum(r_am ** 2, axis=1)) / impl_am
        ctrl = np.column_stack([size, rv_am, np.log(V[:, T]), dummies])
        w_pm = whip(H, L, C, T + 1, M1515, V[:, T], M1515 - T)
        q_pm = np.log(np.sqrt(np.nansum(logret(C, T + 1, M1515) ** 2, axis=1)) / impl_pm)
        for sname, s in (("ER_am", er), ("VR_am", vr)):
            for tname, tgt, bar in (("ER_pm", er_pm, 0.10), ("W_pm", w_pm, 0.15), ("q_pm", q_pm, 0.10)):
                g = tail_gate(dates, s, tgt, ctrl, bar)
                out["tests"][f"{sname}@{tag} -> {tname}"] = brief(g)
                if tname == "W_pm":
                    gate_cells[f"{sname}@{tag} -> W_pm"] = g["passed"]
        out.setdefault("ac5_reported", {})[tag] = brief(tail_gate(dates, ac, w_pm, ctrl, 0.15))
    er_d, vr_d, _ = path_stats(C, M0920, M1515)
    impl_d = implied(V[:, M0920], M1515 - M0920)
    size_d = np.abs(np.log(C[:, M1515] / C[:, M0920])) / impl_d
    rv_d = np.sqrt(np.nansum(logret(C, M0920, M1515) ** 2, axis=1)) / impl_d
    ctrl_d = np.column_stack([size_d, rv_d, np.log(V[:, M1515]), np.column_stack([nxt(dummies[:, k]) for k in range(4)])])
    w_d = whip(H, L, C, M0920, M1515, V[:, M0920], M1515 - M0920)
    for sname, s in (("ER_day", er_d), ("VR_day", vr_d)):
        for tname, tgt, bar in (("ER_next", nxt(er_d), 0.10), ("W_next", nxt(w_d), 0.15)):
            g = tail_gate(dates, s, tgt, ctrl_d, bar)
            out["tests"][f"{sname} -> {tname}"] = brief(g)
            if tname == "W_next":
                gate_cells[f"{sname} -> W_next"] = g["passed"]
    out["gate"] = gate_cells | {"pass": any(gate_cells.values())}
    json.dump(out, open(P("results/hunt/round10_scout_path.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


# ------------------------------------------------------------------ jump
def lee_mykland(C, dates, K=120, alpha=0.01):
    """Per-minute L statistic on seasonally scaled 1-min returns (BV over the previous K minutes, carried across days)."""
    r = np.full(C.shape, np.nan)
    r[:, 1:] = np.log(C[:, 1:] / C[:, :-1])
    isd = per_mask(dates, "is")
    f = np.nanmedian(np.abs(r[isd]), axis=0)
    f = np.where(np.isfinite(f) & (f > 0), f, np.nanmedian(f[f > 0]))
    f = f / np.nanmedian(np.abs(r[isd]))
    s = (r / f).ravel()
    a = np.abs(s) * np.abs(np.concatenate([[np.nan], s[:-1]]))
    ok = np.isfinite(a)
    cs, cn = np.cumsum(np.where(ok, a, 0)), np.cumsum(ok)
    w = K - 2
    sumA = np.full(len(s), np.nan)
    cnt = np.zeros(len(s))
    idx = np.arange(len(s))
    hi = idx - 1                    # a_{i-1} is the newest term for return i
    lo = idx - w - 1
    good = lo >= 0
    sumA[good] = cs[hi[good]] - cs[lo[good]]
    cnt[good] = cn[hi[good]] - cn[lo[good]]
    sig2 = (math.pi / 2) * sumA / np.maximum(cnt, 1)
    sig2[cnt < 0.75 * w] = np.nan
    L = s / np.sqrt(sig2)
    n = 375
    c = math.sqrt(2 / math.pi)
    Cn = math.sqrt(2 * math.log(n)) / c - (math.log(math.pi) + math.log(math.log(n))) / (2 * c * math.sqrt(2 * math.log(n)))
    Sn = 1 / (c * math.sqrt(2 * math.log(n)))
    thr = -math.log(-math.log(1 - alpha)) * Sn + Cn
    return L.reshape(C.shape), r, float(thr)


def first_event(mask, lo, hi):
    """First True column in [lo, hi] per row, -1 if none."""
    sub = mask[:, lo:hi + 1]
    has = sub.any(axis=1)
    return np.where(has, lo + sub.argmax(axis=1), -1)


def atm_iv_matrices(dates, C):
    """Weekly ATM IV (fraction) per minute for the nearest expiry with tdte >= 1 (IV1) and the expiring one on its day (IV0),
    from the sim store; Black-Scholes r = 0, OTM-side option at the strike nearest the minute's spot. -> {date: (IV1, IV0, tdte1)}."""
    import store
    days = store.load()
    keys = sorted(days)
    kp = {d: i for i, d in enumerate(keys)}
    out = {}
    m = np.arange(375)

    def solve(price, S, K, T, call):
        lo, hi = np.full(price.shape, 1e-3), np.full(price.shape, 5.0)

        def bs(v):
            d1 = (np.log(S / K) + 0.5 * v * v * T) / (v * np.sqrt(T))
            d2 = d1 - v * np.sqrt(T)
            return np.where(call, S * ndtr(d1) - K * ndtr(d2), K * ndtr(-d2) - S * ndtr(-d1))
        for _ in range(45):
            mid = 0.5 * (lo + hi)
            up = bs(mid) < price
            lo, hi = np.where(up, mid, lo), np.where(up, hi, mid)
        iv = 0.5 * (lo + hi)
        bad = ~np.isfinite(price) | (price <= 0) | (bs(np.full(price.shape, 1e-3)) >= price) | (bs(np.full(price.shape, 5.0)) <= price)
        return np.where(bad, np.nan, iv)

    for d, day in days.items():
        S = day["spot"][:, 3].astype(float)
        exps = sorted(day["chains"])
        res = []
        for want in ("t1", "t0"):
            cand = [(kp.get(e, None) - kp[d], e) for e in exps if e in kp]
            cand = [(t, e) for t, e in cand if (t >= 1 if want == "t1" else t == 0)]
            if not cand:
                res.append((np.full(375, np.nan), None))
                continue
            t, e = min(cand)
            ch = day["chains"][e]
            ks = np.asarray(ch["strikes"], dtype=int)
            K = np.round(S / 50) * 50
            pos = np.searchsorted(ks, K.astype(int))
            posc = np.minimum(pos, len(ks) - 1)
            have = ks[posc] == K
            call = K >= S
            price = np.where(call, ch["c"][0][posc, m], ch["c"][1][posc, m]).astype(float)
            price[~have] = np.nan
            T = ((375 - m - 1) + t * 375) / (252 * 375)
            with np.errstate(all="ignore"):
                res.append((solve(price, S, K, T, call), t))
        out[d] = (res[0][0], res[1][0], res[0][1])
    return out


def event_response(dates, ev_m, series, hs, ctrl_key, ctrl_mask, free):
    """Excess response after the event minute: series[t+1+h] - series[t+1] minus the mean of the same quantity at the same
    minute-of-day (and ctrl_key, e.g. tdte) over event-free in-sample days. -> {h: array per event day (NaN if not computable)}."""
    out = {}
    D = len(dates)
    for h in hs:
        resp = np.full(D, np.nan)
        base = np.full(D, np.nan)
        for i in range(D):
            t = ev_m[i]
            if t >= 0 and t + 1 + h < 375:
                resp[i] = series[i, t + 1 + h] - series[i, t + 1]
        # control table: mean of series[m+1+h] - series[m+1] per (m, key) over event-free in-sample days
        diff = np.full((D, 375), np.nan)
        diff[:, : 375 - 1 - h] = series[:, 1 + h:] - series[:, 1:375 - h]
        tab = {}
        for key in np.unique(ctrl_key[ctrl_mask]):
            sel = ctrl_mask & (ctrl_key == key) & free
            tab[key] = np.nanmean(diff[sel], axis=0) if sel.sum() >= 15 else np.full(375, np.nan)
        for i in range(D):
            t = ev_m[i]
            if t >= 0 and t + 1 + h < 375:
                base[i] = tab.get(ctrl_key[i], np.full(375, np.nan))[t]
        out[h] = resp - base
    return out


def arm_summary(dates, ex_h, sign, series_name):
    """Per h, period: mean excess (in vol points) and t over event days of this sign."""
    res = {}
    for h, ex in ex_h.items():
        res[h] = {p: tstat(ex[per_mask(dates, p) & sign]) for p in PERIODS}
    return res


def cmd_jump(deb):
    dates, O, H, L, C = load_ohlc()
    V = load_vix_matrix(dates, deb)
    D = len(dates)
    L_stat, r, thr = lee_mykland(C, dates)
    jump = np.abs(L_stat) > thr
    tm = first_event(jump, 5, 299)
    jsign = np.where(tm >= 0, np.sign(r[np.arange(D), np.maximum(tm, 0)]), 0)
    tdte = tdte_labels(dates)
    isd = per_mask(dates, "is")
    out = {"days": int(D), "lm_threshold": thr, "jump_days": int((tm >= 0).sum()),
           "jump_days_per_year": {int(y): int(((dates // 10000 == y) & (tm >= 0)).sum()) for y in np.unique(dates // 10000)}}
    hs = (15, 30, 60)
    sv = V * 1.0                                    # India VIX in vol points
    out["arm_A_vix"] = {}
    for sname, sg in (("up", 1), ("down", -1)):
        ex = event_response(dates, np.where(jsign == sg, tm, -1), sv, hs, tdte, isd, tm < 0)
        out["arm_A_vix"][sname] = arm_summary(dates, ex, jsign == sg, "vix")
    # weekly ATM IV from the options store (2021-11 on)
    ivm = atm_iv_matrices(dates, C)
    IV1 = np.full((D, 375), np.nan)
    IV0 = np.full((D, 375), np.nan)
    t1 = np.full(D, -1)
    for i, d in enumerate(dates):
        if int(d) in ivm:
            IV1[i], IV0[i], t = ivm[int(d)]
            t1[i] = -1 if t is None else t
    IV1p = IV1 * 100
    has = ~np.isnan(IV1p).all(axis=1)
    out["iv_days"] = int(has.sum())
    out["arm_A_iv"] = {}
    isd_o = isd & has
    for sname, sg in (("up", 1), ("down", -1)):
        evm = np.where((jsign == sg) & has, tm, -1)
        ex = event_response(dates, evm, IV1p, hs, t1, isd_o, tm < 0)
        out["arm_A_iv"][sname] = arm_summary(dates, ex, (jsign == sg) & has, "iv")
    # arm B: IV-only shocks (5-minute IV change beyond 3 sd of its in-sample distribution at that minute, Nifty 5-min move < 0.5 sd)
    def shock_events(series, mask):
        d5 = np.full(series.shape, np.nan)
        d5[:, 5:] = series[:, 5:] - series[:, :-5]
        r5 = np.full(C.shape, np.nan)
        r5[:, 5:] = np.log(C[:, 5:] / C[:, :-5])
        sd_i, sd_r = np.nanstd(d5[mask], axis=0), np.nanstd(r5[mask], axis=0)
        with np.errstate(all="ignore"):
            ev = (np.abs(d5) > 3 * sd_i) & (np.abs(r5) < 0.5 * sd_r)
        t = first_event(ev, 15, 299)
        sgn = np.where(t >= 0, np.sign(d5[np.arange(D), np.maximum(t, 0)]), 0)
        return t, sgn
    out["arm_B_iv"], out["arm_B_vix"] = {}, {}
    for key, ser, msk, hasd in (("arm_B_iv", IV1p, isd_o, has), ("arm_B_vix", sv, isd, np.ones(D, bool))):
        tB, sB = shock_events(ser, msk)
        tB = np.where(hasd, tB, -1)
        out[key + "_events"] = int((tB >= 0).sum())
        if key == "arm_B_iv":  # events for jump-opt: date -> [event bar, sign of the IV move]
            os.makedirs(P("results/hunt/raw"), exist_ok=True)
            json.dump({int(dates[i]): [int(tB[i]), int(sB[i])] for i in range(D) if tB[i] >= 0},
                      open(P("results/hunt/raw/round10_jump_armB_iv_events.json"), "w"))
        for sname, sg in (("iv_up", 1), ("iv_down", -1)):
            ex = event_response(dates, np.where(sB == sg, tB, -1), ser, hs, t1 if key == "arm_B_iv" else tdte, msk, tB < 0)
            out[key][sname] = arm_summary(dates, ex, (sB == sg) & hasd, key)
    # gate: hypothesis direction (reversal / continuation of the source) |excess| >= 0.4 vol points, IS t >= 2.5, VIX arm same sign
    # in both IS halves, OOS same sign and at least half the size; ATM-IV arms from h = 30 or 60
    gate = {}
    for arm, hyp in (("arm_A", {"up": -1, "down": 1}), ("arm_B", {"iv_up": -1, "iv_down": 1})):
        for sname, hs_sign in hyp.items():
            for h in (30, 60):
                iv = (out[arm + "_iv"][sname][h])
                vx = (out[arm + "_vix"][sname][h])
                m = iv["is"]["mean"]
                ok = (m is not None and m * hs_sign >= 0.4 and abs(iv["is"]["t"] or 0) >= 2.5
                      and all(vx[p]["mean"] is not None and vx[p]["mean"] * hs_sign > 0 for p in ("2015-20", "2021-24"))
                      and iv["oos"]["mean"] is not None and iv["oos"]["mean"] * hs_sign >= abs(m) / 2)
                gate[f"{arm} {sname} h{h}"] = bool(ok)
    gate["pass"] = any(gate.values())
    out["gate"] = gate
    js = lambda o: o.item() if isinstance(o, np.generic) else str(o)
    json.dump(out, open(P("results/hunt/round10_scout_jump.json"), "w"), indent=1, default=js)
    print(json.dumps(out, indent=1, default=js))


# ------------------------------------------------------------------ jump-opt (arm B, IV spike up -> sell the ATM iron fly)
def cmd_jump_opt(deb):
    import lib
    from engine import Strategy, run

    class SignalFly(Strategy):
        """Sell the ATM iron fly (wings `wing` strikes of 50) on the nearest weekly at `plan[date]`; exit `h` minutes later or at
        15:15 or when the open loss reaches `sl` Rs."""

        def __init__(self, plan, wing, h, sl):
            self.plan, self.wing, self.h, self.sl, self.until = plan, wing, h, sl, None

        def on_minute(self, ctx, m):
            if ctx.legs:
                if ctx.open_pnl(m) <= -self.sl:
                    ctx.close_all(m, "SL")
                elif m >= min(self.until, M1515):
                    ctx.close_all(m, "time")
                return
            if ctx.date in self.plan and m == self.plan[ctx.date]:
                es, k = [e for e in ctx.expiries if e >= ctx.date], ctx.atm(m)
                if not es or k is None:
                    return
                e, w = es[0], self.wing * 50
                legs = [ctx.open(e, k, "CE", "S", 1, m, "pf"), ctx.open(e, k, "PE", "S", 1, m, "pf"),
                        ctx.open(e, k + w, "CE", "B", 1, m, "pf"), ctx.open(e, k - w, "PE", "B", 1, m, "pf")]
                if None in legs:
                    ctx.close_all(m, "partial")
                    ctx.legs.clear()
                else:
                    self.until = m + self.h

    ev = {int(k): v for k, v in json.load(open(P("results/hunt/raw/round10_jump_armB_iv_events.json"))).items()}
    days, f = lib.load()
    dates = np.array(sorted(days))
    ex0 = {int(d): bool(sorted(e for e in days[int(d)]["chains"] if e >= d)[:1] == [int(d)]) for d in dates}
    ups = {d: t for d, (t, sg) in ev.items() if sg > 0 and d in days}
    free = [int(d) for d in dates if int(d) not in ev]
    out, daily_all = {}, {}
    for grp, sel in (("tdte0", lambda d: ex0[d]), ("tdte1-4", lambda d: not ex0[d])):
        plan = {d: t + 2 for d, t in ups.items() if sel(d)}
        # twin: next event-free day of the same group at the same minute-of-day
        twin, used = {}, set()
        for d, m in plan.items():
            c = next((x for x in free if x > d and sel(x) and x not in used), None)
            if c is not None:
                twin[c] = m
                used.add(c)
        for wing in (4, 6):
            for h in (30, 60):
                for sl in (1000, 1500):
                    for kind, pl in (("event", plan), ("twin", twin)):
                        nm = f"B_iv_up {kind} {grp} w{wing} h{h} sl{sl}"
                        r = run(SignalFly(pl, wing, h, sl), days, f)
                        daily_all[nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
    res = {}
    for nm, dl in daily_all.items():
        x = np.array([[d, p, mg] for d, p, mg in dl])
        row = {}
        for pname, (lo, hi) in (("is", (0, SPLIT)), ("oos", (SPLIT, 10 ** 9))):
            m = (x[:, 0] >= lo) & (x[:, 0] < hi)
            tr = x[m, 1][x[m, 1] != 0]
            months = len({int(d) // 100 for d in x[m, 0]})
            row[pname] = dict(trades=int(len(tr)), mean_rs=float(tr.mean()) if len(tr) else None,
                              t=float(tr.mean() / tr.std(ddof=1) * math.sqrt(len(tr))) if len(tr) > 2 and tr.std() > 0 else None,
                              pct_per_month=float(x[m, 1].sum() / months / 1000) if months else None,
                              worst_day_pct=float(x[m, 1].min() / 1000) if m.any() else None, peak_margin=float(x[m, 2].max()) if m.any() else None)
        res[nm] = row
    names = [n for n in daily_all if " event " in n]
    alld = sorted({int(d) for n in names for d, _, _ in daily_all[n]})
    di = {d: i for i, d in enumerate(alld)}
    X = np.zeros((len(alld), len(names)))
    for j, n in enumerate(names):
        for d, p, _ in daily_all[n]:
            X[di[int(d)], j] = p
    isd = np.array(alld) < SPLIT
    out = {"cells": res, "spa_c_p_is": spa_c(X[isd]), "spa_c_p_all": spa_c(X), "events_up": len(ups)}
    json.dump(out, open(P("results/hunt/round10_scout_jump_options.json"), "w"), indent=1)
    for n in names:
        a, b, tw = res[n]["is"], res[n]["oos"], res[n.replace(" event ", " twin ")]["oos"]
        print(f"{n:42s} IS n{a['trades']:3d} {a['pct_per_month'] or 0:6.2f}%/mo t{a['t'] or 0:5.2f} | OOS n{b['trades']:3d} {b['pct_per_month'] or 0:6.2f}%/mo t{b['t'] or 0:5.2f} worst {b['worst_day_pct'] or 0:5.2f}% mrg {b['peak_margin'] or 0:7.0f} | twin OOS {tw['pct_per_month'] or 0:6.2f}%/mo")
    print("SPA_c IS", out["spa_c_p_is"], "all", out["spa_c_p_all"])


# ------------------------------------------------------------------ zoo
def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def zoo_signals(o, h, l, c):
    """-> {rule: (long_event, short_event)} boolean arrays on closed bars; textbook parameters, none tuned."""
    S = {}
    s = pd.Series
    sh = lambda x, k=1: s(x).shift(k).to_numpy()
    cr_up = lambda a, b: (a > b) & (sh(a) <= sh(b))
    cr_dn = lambda a, b: (a < b) & (sh(a) >= sh(b))
    macd = ema(c, 12) - ema(c, 26)
    sig = ema(macd, 9)
    hist = macd - sig
    S["macd_cross"] = (cr_up(macd, sig), cr_dn(macd, sig))
    S["macd_hist"] = ((hist > 0) & (sh(hist) <= 0), (hist < 0) & (sh(hist) >= 0))
    cs = s(c)
    ma, sd = cs.rolling(20).mean().to_numpy(), cs.rolling(20).std(ddof=0).to_numpy()
    ub, lb = ma + 2 * sd, ma - 2 * sd
    above, below = c > ub, c < lb
    S["boll_reversal"] = (sh(below).astype(bool) & (c >= lb), sh(above).astype(bool) & (c <= ub))
    S["boll_breakout"] = (above & ~sh(above).astype(bool), below & ~sh(below).astype(bool))
    bw = (ub - lb) / ma
    sq = sh(bw) <= s(bw).shift(1).rolling(120).min().to_numpy()
    S["boll_squeeze"] = (sq & above, sq & below)
    hh14, ll14 = s(h).rolling(14).max().to_numpy(), s(l).rolling(14).min().to_numpy()
    with np.errstate(all="ignore"):
        k = s(100 * (c - ll14) / (hh14 - ll14)).rolling(3).mean().to_numpy()
    dd = s(k).rolling(3).mean().to_numpy()
    S["stochastic"] = (cr_up(k, dd) & (k < 20), cr_dn(k, dd) & (k > 80))
    with np.errstate(all="ignore"):
        wr = -100 * (hh14 - c) / (hh14 - ll14)
    S["williams_r"] = ((wr > -80) & (sh(wr) <= -80), (wr < -20) & (sh(wr) >= -20))
    tp = (h + l + c) / 3
    tps = s(tp)
    mad = tps.rolling(20).apply(lambda x: np.mean(np.abs(x - x.mean())), raw=True).to_numpy()
    with np.errstate(all="ignore"):
        cci = (tp - tps.rolling(20).mean().to_numpy()) / (0.015 * mad)
    S["cci"] = ((cci > 100) & (sh(cci) <= 100), (cci < -100) & (sh(cci) >= -100))
    tr = np.maximum.reduce([h - l, np.abs(h - sh(c)), np.abs(l - sh(c))])
    atr = s(tr).rolling(10).mean().to_numpy()
    ku, kl = ema(c, 20) + 2 * atr, ema(c, 20) - 2 * atr
    S["keltner"] = ((c > ku) & (sh(c) <= sh(ku)), (c < kl) & (sh(c) >= sh(kl)))
    mid = lambda n: ((s(h).rolling(n).max() + s(l).rolling(n).min()) / 2).to_numpy()
    ten, kij = mid(9), mid(26)
    spa, spb = s((ten + kij) / 2).shift(26).to_numpy(), s(mid(52)).shift(26).to_numpy()
    top, bot = np.maximum(spa, spb), np.minimum(spa, spb)
    S["ichimoku"] = (cr_up(ten, kij) & (c > top), cr_dn(ten, kij) & (c < bot))
    argmax = lambda x: np.argmax(x[::-1])
    since_hi = s(h).rolling(26).apply(argmax, raw=True).to_numpy()
    since_lo = s(l).rolling(26).apply(lambda x: np.argmin(x[::-1]), raw=True).to_numpy()
    aup, adn = 100 * (25 - since_hi) / 25, 100 * (25 - since_lo) / 25
    S["aroon"] = (cr_up(aup, adn), cr_dn(aup, adn))
    body, rng = c - o, h - l
    ab = np.abs(body)
    ush, lsh = h - np.maximum(o, c), np.minimum(o, c) - l
    bull, bear = body > 0, body < 0
    B = lambda x, k=1: sh(x, k).astype(bool)
    S["engulfing"] = (B(bear) & bull & (c >= sh(o)) & (o <= sh(c)), B(bull) & bear & (c <= sh(o)) & (o >= sh(c)))
    down_tr, up_tr = sh(c) < sh(c, 6), sh(c) > sh(c, 6)
    ham = (rng > 0) & (lsh >= 2 * ab) & (lsh >= 0.6 * rng) & (ush <= 0.1 * rng)
    star = (rng > 0) & (ush >= 2 * ab) & (ush >= 0.6 * rng) & (lsh <= 0.1 * rng)
    S["hammer"] = (ham & down_tr, ham & up_tr)
    S["shooting_star"] = (star & down_tr, star & up_tr)
    doji = (rng > 0) & (ab <= 0.1 * rng)
    S["doji_extreme"] = (doji & (l <= s(l).rolling(20).min().to_numpy()), doji & (h >= s(h).rolling(20).max().to_numpy()))
    big = lambda k: (sh(ab, k) >= 0.6 * sh(rng, k)) & (sh(rng, k) > 0)
    small = (sh(ab, 1) <= 0.3 * sh(ab, 2)) & (sh(rng, 1) > 0)
    mid2 = (sh(o, 2) + sh(c, 2)) / 2
    S["star3"] = (B(bear, 2) & big(2) & small & bull & (c > mid2), B(bull, 2) & big(2) & small & bear & (c < mid2))
    S["harami"] = (B(bear) & big(1) & bull & (o >= sh(c)) & (c <= sh(o)) & (ab <= 0.5 * sh(ab)),
                   B(bull) & big(1) & bear & (o <= sh(c)) & (c >= sh(o)) & (ab <= 0.5 * sh(ab)))
    st = lambda k: sh(ab, k) >= 0.5 * sh(rng, k)
    S["three_soldiers"] = (bull & B(bull) & B(bull, 2) & st(0) & st(1) & st(2) & (c > sh(c)) & (sh(c) > sh(c, 2)) & (o >= sh(o)) & (o <= sh(c)) & (sh(o) >= sh(o, 2)) & (sh(o) <= sh(c, 2)),
                          bear & B(bear) & B(bear, 2) & st(0) & st(1) & st(2) & (c < sh(c)) & (sh(c) < sh(c, 2)) & (o <= sh(o)) & (o >= sh(c)) & (sh(o) <= sh(o, 2)) & (sh(o) >= sh(c, 2)))
    S["piercing"] = (B(bear) & (sh(ab) >= 0.5 * sh(rng)) & bull & (o <= sh(c)) & (c > (sh(o) + sh(c)) / 2) & (c < sh(o)),
                     B(bull) & (sh(ab) >= 0.5 * sh(rng)) & bear & (o >= sh(c)) & (c < (sh(o) + sh(c)) / 2) & (c > sh(o)))
    S["marubozu"] = ((rng > 0) & (ab >= 0.9 * rng) & bull, (rng > 0) & (ab >= 0.9 * rng) & bear)
    return S


def stat_boot(x, block=5.0, B=1000, seed=3):
    """t of the mean from a stationary bootstrap over time-ordered events."""
    x = np.asarray(x, float)
    n = len(x)
    if n < 10:
        return None
    rng = np.random.default_rng(seed)
    idx = np.empty((B, n), dtype=np.int64)
    idx[:, 0] = rng.integers(n, size=B)
    new = rng.random((B, n)) < 1 / block
    rnd = rng.integers(n, size=(B, n))
    for t in range(1, n):
        idx[:, t] = np.where(new[:, t], rnd[:, t], (idx[:, t - 1] + 1) % n)
    means = x[idx].mean(axis=1)
    sd = means.std(ddof=1)
    return float(x.mean() / sd) if sd > 0 else None


def bh(p, q=0.10):
    p = np.asarray(p)
    o = np.argsort(p)
    m = len(p)
    thr = q * (np.arange(1, m + 1) / m)
    ok = p[o] <= thr
    k = np.max(np.where(ok)[0]) + 1 if ok.any() else 0
    sig = np.zeros(m, bool)
    sig[o[:k]] = True
    return sig


def spa_c(X, block=4.0, nboot=2000):
    from round3_snoop import stationary_idx
    n = X.shape[0]
    mu, sd = X.mean(0), X.std(0, ddof=1) + 1e-9
    T = max((math.sqrt(n) * mu / sd).max(), 0.0)
    keep = math.sqrt(n) * mu / sd > -math.sqrt(2 * math.log(math.log(n)))
    rng = np.random.default_rng(7)
    spa = 0
    for _ in range(nboot):
        m = X[stationary_idx(n, block, rng)].mean(0)
        spa += max((math.sqrt(n) * (m - mu * keep) / sd).max(), 0.0) >= T
    return spa / nboot


def cmd_zoo(deb):
    dates, O, H, L, C = load_ohlc()
    D = len(dates)
    # ---- 15-minute bars (25 a day, 09:15 anchored), signal bars closing 09:45..13:30 (k = 2..17)
    o15 = O[:, 0::15]
    c15 = C[:, 14::15]
    h15 = np.nanmax(H.reshape(D, 25, 15), axis=2)
    l15 = np.nanmin(L.reshape(D, 25, 15), axis=2)
    nxt_open = np.full((D, 25), np.nan)
    nxt_open[:, :-1] = o15[:, 1:]
    ret15 = (C[:, M1515][:, None] / nxt_open - 1) * 1e4
    mu15 = np.nanmean(ret15[per_mask(dates, "is")], axis=0)
    # ---- daily bars
    od, cd = O[:, 0], C[:, 374]
    hd, ld = np.nanmax(H, axis=1), np.nanmin(L, axis=1)
    retd = np.full(D, np.nan)
    retd[:-1] = (C[1:, M1515] / C[1:, M0920] - 1) * 1e4
    retc = np.full(D, np.nan)
    retc[:-1] = (C[1:, M1515] / cd[:-1] - 1) * 1e4
    wd = pd.to_datetime(dates.astype(str)).dayofweek.to_numpy()
    wd_next = np.append(wd[1:], -1)
    mud = {k: np.nanmean(retd[per_mask(dates, "is") & (wd_next == k)]) for k in range(5)}
    mud_arr = np.array([mud.get(k, 0.0) for k in wd_next])
    rows = []
    for tf in ("15m", "daily"):
        if tf == "15m":
            sig = zoo_signals(o15.ravel(), h15.ravel(), l15.ravel(), c15.ravel())
        else:
            sig = zoo_signals(od, hd, ld, cd)
        for name, (lg, sh_) in sig.items():
            for side, ev in ((1, lg), (-1, sh_)):
                ev = np.nan_to_num(ev.astype(float)).astype(bool)
                if tf == "15m":
                    E = ev.reshape(D, 25)
                    E[:, :2] = False
                    E[:, 18:] = False
                    ex = np.where(E, side * (ret15 - mu15[None, :]), np.nan)
                    day_ex = np.nansum(ex, axis=1)
                    ev_dates = np.repeat(dates, 25).reshape(D, 25)[E]
                    ev_ex = ex[E]
                    ev_dates = ev_dates[~np.isnan(ev_ex)]
                    ev_ex = ev_ex[~np.isnan(ev_ex)]
                else:
                    E = ev
                    ex = np.where(E, side * (retd - mud_arr), np.nan)
                    day_ex = np.nan_to_num(ex)
                    ev_ex = ex[E & ~np.isnan(ex)]
                    ev_dates = dates[E & ~np.isnan(ex)]
                if tf == "daily":
                    ev_c = side * (retc - np.nanmean(retc[per_mask(dates, "is")]))[E & ~np.isnan(ex)]
                row = dict(rule=name, side="long" if side == 1 else "short", tf=tf, day_ex=day_ex)
                for p in PERIODS:
                    m = (ev_dates >= PERIODS[p][0]) & (ev_dates < PERIODS[p][1])
                    row[p] = dict(n=int(m.sum()), mean=float(np.mean(ev_ex[m])) if m.sum() else None,
                                  hit=float(np.mean(ev_ex[m] > 0)) if m.sum() else None)
                m_is = (ev_dates < SPLIT)
                row["t_boot_is"] = stat_boot(ev_ex[m_is]) if m_is.sum() >= 40 else None
                if tf == "daily":
                    row["close_to_close_is_mean"] = float(np.mean(ev_c[m_is])) if m_is.sum() else None
                rows.append(row)
    isd = per_mask(dates, "is")
    X = np.column_stack([r["day_ex"][isd] for r in rows])
    testable = [i for i, r in enumerate(rows) if r["is"]["n"] >= 40 and r["t_boot_is"] is not None]
    pv = np.array([math.erfc(abs(rows[i]["t_boot_is"]) / math.sqrt(2)) for i in testable])
    sigbh = bh(pv, 0.10)
    spa = spa_c(X[:, testable])
    best_i = testable[int(np.argmax([rows[i]["t_boot_is"] for i in testable]))]
    out_rows, passes = [], []
    for i, r in enumerate(rows):
        bar = 15 if r["tf"] == "15m" else 20
        isb = i in testable and bool(sigbh[testable.index(i)])
        pick = (isb or (i == best_i and spa <= 0.10))
        m = r["is"]["mean"]
        ok = (pick and m is not None and m >= bar and all(r[p]["mean"] is not None and r[p]["mean"] > 0 for p in ("2015-20", "2021-24", "oos"))
              and r["oos"]["mean"] >= m / 2)
        # a rule with negative mean could pass on the short side of the same event; the sign convention is already per side
        out_rows.append({k: v for k, v in r.items() if k != "day_ex"} | {"bh_sig_is": isb, "gate_pass": bool(ok), "bar_bps": bar})
        if ok:
            passes.append(f"{r['rule']} {r['side']} {r['tf']}")
    out = {"rules": len(rows), "testable_is_ge40": len(testable), "spa_c_p_is_best": spa,
           "best_is_t": rows[best_i]["t_boot_is"], "best_rule": f"{rows[best_i]['rule']} {rows[best_i]['side']} {rows[best_i]['tf']}",
           "bh_significant": [f"{rows[i]['rule']} {rows[i]['side']} {rows[i]['tf']}" for k, i in enumerate(testable) if sigbh[k]],
           "gate": {"pass": bool(passes), "passed_rules": passes}, "table": out_rows}
    json.dump(out, open(P("results/hunt/round10_scout_zoo.json"), "w"), indent=1)
    top = sorted(out_rows, key=lambda r: -(r["t_boot_is"] or -9))[:10]
    print(json.dumps({k: v for k, v in out.items() if k != "table"}, indent=1))
    for r in top:
        print(r["rule"], r["side"], r["tf"], {p: (r[p]["n"], None if r[p]["mean"] is None else round(r[p]["mean"], 1)) for p in PERIODS}, "t", round(r["t_boot_is"] or 0, 2))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = {"shape": cmd_shape, "path": cmd_path, "jump": cmd_jump, "jump-opt": cmd_jump_opt, "zoo": cmd_zoo}.get(cmd)
    if fn is None:
        sys.exit(__doc__)
    fn(arg("--deb"))
