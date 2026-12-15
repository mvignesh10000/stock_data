#!/usr/bin/env python3
"""Round 19 (spec: specs/round19_models.md): walk-forward models on the round 18 factors -> iron-fly trades with real quotes, costs, Rs 1 lakh sizing.
Usage: python3 research/hunt/r19_models.py  -> results/hunt/round19_models.json and the printed table."""
import json, os, sys, math, warnings
import numpy as np, polars as pl
from sklearn.cluster import KMeans
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from r18_panel import load_quotes
from r18_scan import FACT

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IS_END, WARM, REFIT, LOT = 20241231, 250, 63, 65
MARGIN = {100: 66546.0, 200: 68301.0, 400: 73684.0, 800: 91493.0}
WINGS = (100, 200, 400, 800)  # real Upstox margins, results/r13/margins.json
CAP = 100000.0
LAKE_END = 20261109


SLIP_PCT, STATUTORY = 0.005, True  # sensitivity runs (r19_sens.py) change these; the spec values are the defaults


def slip(p):
    return np.maximum(SLIP_PCT * p, 0.10) if SLIP_PCT > 0 else 0.0 * p


def fly_pnl(q, d, m, exp, K0, dx, mx, w):
    """net Rs (and gross) of selling the ATM fly with wings K0 +- w at (d, m), closing at (dx, mx); None if any quote is missing."""
    g = lambda dd, mm, k, cp: q.get((dd, mm, exp, k, cp))
    ent = [g(d, m, K0, 1), g(d, m, K0, 0), g(d, m, K0 + w, 1), g(d, m, K0 - w, 0)]
    ext = [g(dx, mx, K0, 1), g(dx, mx, K0, 0), g(dx, mx, K0 + w, 1), g(dx, mx, K0 - w, 0)]
    if any(v is None or v <= 0 for v in ent + ext):
        return None
    sce, spe, bce, bpe = ent; scx, spx, bcx, bpx = ext
    # fills: shorts sold at entry below price, wings bought above; at exit shorts bought above, wings sold below
    credit = (sce - slip(sce)) + (spe - slip(spe)) - (bce + slip(bce)) - (bpe + slip(bpe))
    debit = (scx + slip(scx)) + (spx + slip(spx)) - (bcx - slip(bcx)) - (bpx - slip(bpx))
    gross_pts = credit - debit
    sold = (sce + spe + bcx + bpx) * LOT; bought = (bce + bpe + scx + spx) * LOT
    turn = sold + bought
    brok = 8 * 20.0
    exch = 0.000353 * turn
    stt = 0.0015 * sold
    gst = 0.18 * (brok + exch)
    stamp = 0.00003 * bought
    return gross_pts * LOT - ((brok + exch + stt + gst + stamp) if STATUTORY else 0.0), gross_pts * LOT


def build_trades(p, q):
    """p: panel rows (one timing); returns dict d -> {w: (net, gross)}"""
    days = sorted(set(p["d"].to_list()))
    nxt = {a: b for a, b in zip(days[:-1], days[1:])}
    out = {}
    for r in p.iter_rows(named=True):
        d = r["d"]; tt = r["tt"]
        if r["dte"] < 1:
            continue
        K0 = int(round(r["S"] / 50) * 50)
        if tt == 1:
            if d not in nxt:
                continue
            dx, mx, m = nxt[d], 5, 365
        else:
            dx, mx, m = d, 365, 5
        res = {}
        for w in WINGS:
            x = fly_pnl(q, d, m, r["exp"], K0, dx, mx, w)
            if x is not None:
                res[w] = x
        if 100 in res:
            out[d] = res
    return out


def feature_frame(tt):
    p = pl.read_parquet(f"{ROOT}/data/hunt/r18/panel.parquet").filter(pl.col("tt") == tt).sort("d")
    p = p.filter(pl.col("dte") >= 1).drop_nulls("ret")
    return p


def onehot(p):
    cols = []
    dc = np.clip(p["dte"].to_numpy(), 0, 5); ng = np.clip(p["ngap"].fill_null(0).to_numpy(), 0, 4)
    for v in range(1, 6):
        cols.append((dc == v).astype(float))
    for v in range(1, 5):
        cols.append((ng == v).astype(float))
    return np.column_stack(cols)


def prep(X, med, mu, sd):
    X = np.where(np.isnan(X), med, X)
    return (X - mu) / sd


def sell_signals(p, kind):
    """boolean array: sell on this row, causal"""
    n = p.height; y = p["ret"].to_numpy()
    F = np.column_stack([p[f].to_numpy().astype(float) for f in FACT]); H = onehot(p)
    sig = np.zeros(n, bool)
    if kind in ("M1", "M2"):
        r5 = p["R5"].to_numpy().astype(float); g4 = p["G4"].to_numpy().astype(float)
        def ez(v, i):
            h = v[:i]; h = h[~np.isnan(h)]
            return (v[i] - h.mean()) / (h.std() + 1e-12) if len(h) > 60 and not np.isnan(v[i]) else np.nan
        score = np.array([ez(r5, i) - (ez(g4, i) if kind == "M2" else 0.0) for i in range(n)])
        for i in range(n):
            h = score[:i]; h = h[~np.isnan(h)]
            if len(h) >= 120 and not np.isnan(score[i]):
                sig[i] = score[i] <= np.percentile(h, 100 / 3)
        return sig
    X = np.column_stack([F, H]); pred = np.full(n, np.nan)
    start = WARM
    i0 = start
    while i0 < n:
        i1 = min(i0 + REFIT, n)
        tr = np.arange(0, i0)
        med = np.nanmedian(X[tr], axis=0); med = np.where(np.isnan(med), 0, med)
        Xt = np.where(np.isnan(X[tr]), med, X[tr]); mu = Xt.mean(0); sd = Xt.std(0) + 1e-9
        Z = (np.where(np.isnan(X), med, X) - mu) / sd
        if kind == "M3":
            mdl = Ridge(alpha=300.0).fit(Z[tr], y[tr]); pred[i0:i1] = mdl.predict(Z[i0:i1])
        elif kind == "M4":
            mdl = HistGradientBoostingRegressor(max_iter=150, learning_rate=0.05, max_depth=3, max_leaf_nodes=7, min_samples_leaf=40, l2_regularization=10.0, random_state=19).fit(Z[tr], y[tr])
            pred[i0:i1] = mdl.predict(Z[i0:i1])
        elif kind == "M5":
            cols = [FACT.index(c) for c in ("R5", "R1", "V1", "G5", "V4")]
            km = KMeans(n_clusters=3, n_init=10, random_state=19).fit(Z[tr][:, cols])
            lab = km.labels_; means = [y[tr][lab == k].mean() if (lab == k).any() else np.inf for k in range(3)]
            rich = int(np.argmin(means)); pl_ = km.predict(Z[i0:i1][:, cols])
            pred[i0:i1] = np.where(pl_ == rich, -1.0, 1.0)
        i0 = i1
    for i in range(n):
        if np.isnan(pred[i]):
            continue
        if kind == "M5":
            sig[i] = pred[i] < 0
        else:
            h = pred[:i]; h = h[~np.isnan(h)]
            sig[i] = len(h) >= 30 and pred[i] <= np.percentile(h, 100 / 3)
    return sig


def months(d0, d1):
    import datetime as dt
    a = dt.datetime.strptime(str(d0), "%Y%m%d"); b = dt.datetime.strptime(str(d1), "%Y%m%d")
    return max(1.0, (b - a).days / 30.4375)


def stats(days, pnl, all_days, w, lo, hi):
    """days: traded days (sorted), pnl net Rs; all_days: all eligible days in [lo,hi] for the monthly figure"""
    sel = [(d, v) for d, v in zip(days, pnl) if lo <= d <= hi]
    if not sel:
        return dict(n=0)
    d = np.array([a for a, _ in sel]); v = np.array([b for _, b in sel])
    import datetime as dt
    wk = {}
    for a, b in sel:
        k = dt.datetime.strptime(str(a), "%Y%m%d").isocalendar()[:2]; wk[k] = wk.get(k, 0) + b
    per_days = [x for x in all_days if lo <= x <= hi]
    if not per_days:
        return dict(n=0)
    mo = months(min(per_days), max(per_days))
    t = v.mean() / (v.std(ddof=1) / math.sqrt(len(v))) if len(v) > 2 and v.std() > 0 else float("nan")
    return dict(n=int(len(v)), mean=float(v.mean()), win=float((v > 0).mean()), net_pct_mo=float(v.sum() / mo / CAP * 100), t=float(t), worst_day=float(v.min()), worst_week=float(min(wk.values())),
                worst_day_pct=float(v.min() / CAP * 100), worst_week_pct=float(min(wk.values()) / CAP * 100), margin=MARGIN[w], months=float(mo))


def spa_c(M, B=2000, block=10, seed=19):
    """M: (n, K) daily P&L (0 on no-trade days). Hansen SPA_c p-value for H0: no series has positive mean."""
    rng = np.random.default_rng(seed); n, K = M.shape
    mu = M.mean(0); sd = M.std(0, ddof=1) + 1e-9
    T = max(0.0, float((math.sqrt(n) * mu / sd).max()))
    A = np.sqrt(2 * math.log(math.log(n)) / n) * sd
    muc = np.where(mu < -A, mu, 0.0)
    stat = np.zeros(B)
    for b in range(B):
        idx = np.empty(n, int); i = 0
        while i < n:
            s = rng.integers(0, n); L = min(rng.geometric(1 / block), n - i)
            idx[i:i + L] = (s + np.arange(L)) % n; i += L
        mb = M[idx].mean(0)
        stat[b] = max(0.0, float((math.sqrt(n) * (mb - mu + muc) / sd).max()))
    return float((stat >= T).mean()), T


def main():
    q_ = load_quotes(mins=(5, 365))
    q = {(d, m, e, k, c): px for d, m, e, k, c, px in zip(q_["d"].to_list(), q_["m"].to_list(), q_["exp"].to_list(), q_["strike"].to_list(), q_["cp"].to_list(), q_["px"].to_list())}
    results = {}; series = {}
    for tt, nm in ((1, "ON"), (0, "ID")):
        p = feature_frame(tt)
        trades = build_trades(p, q)
        p = p.filter(pl.col("d").is_in(list(trades))).sort("d")
        print(nm, "eligible days with all 8 quotes:", p.height)
        kinds = ["M0", "M1", "M2", "M3", "M4", "M5"] if tt == 1 else ["M0", "M3", "M4", "M5"]
        dl = p["d"].to_list()
        first_pred = dl[WARM] if len(dl) > WARM else 99999999
        for kd in kinds:
            sig = np.ones(p.height, bool) if kd == "M0" else sell_signals(p, kd)
            for w in WINGS:
                days = [d for d, s in zip(dl, sig) if s and (kd == "M0" or d >= first_pred) and w in trades[d]]
                if kd == "M0":
                    days = [d for d in dl if d >= first_pred and w in trades[d]]
                pnl = [trades[d][w][0] for d in days]; gross = [trades[d][w][1] for d in days]
                dlw = [d for d in dl if w in trades[d]]
                key = f"{nm}_{kd}_w{w}"
                series[key] = (days, pnl)
                r = dict(timing=nm, model=kd, wing=w)
                r["wf_is"] = stats(days, pnl, dlw, w, first_pred, IS_END)
                r["oos"] = stats(days, pnl, dlw, w, IS_END + 1, LAKE_END)
                r["fresh"] = stats(days, pnl, dlw, w, LAKE_END + 1, 99999999)
                for per, (lo, hi) in (("wf_is", (first_pred, IS_END)), ("oos", (IS_END + 1, LAKE_END))):
                    g = [x for dd, x in zip(days, gross) if lo <= dd <= hi]
                    r[per]["gross_mean"] = float(np.mean(g)) if g else None
                results[key] = r
    # SPA_c over the 16 model series together on one common OOS day axis (no-trade days count as 0)
    keys = [k for k in results if "_M0_" not in k]
    pa = pl.read_parquet(f"{ROOT}/data/hunt/r18/panel.parquet").filter(pl.col("tt") == 0)
    axis = sorted(d for d in pa["d"].to_list() if IS_END < d <= LAKE_END); pos = {d: i for i, d in enumerate(axis)}
    M = np.zeros((len(axis), len(keys)))
    for j, k in enumerate(keys):
        for d, x in zip(*series[k]):
            if d in pos:
                M[pos[d], j] += x
    pv, T = spa_c(M)
    print(f"SPA_c over {len(keys)} model series on {len(axis)} OOS days: p {pv:.3f} (T {T:.2f})")
    rng = np.random.default_rng(190)
    for k in keys:
        results[k]["spa_p"] = pv
        nm, w = k.split("_")[0], int(k.split("w")[-1])
        bd, bv = series[f"{nm}_M0_w{w}"]
        pool = np.array([x for d, x in zip(bd, bv) if IS_END < d <= LAKE_END])
        ov = [x for d, x in zip(*series[k]) if IS_END < d <= LAKE_END]
        if len(ov) >= 5 and len(pool) > len(ov):
            obs = float(np.mean(ov))
            results[k]["placebo_p"] = float(sum(rng.choice(pool, len(ov), replace=False).mean() >= obs for _ in range(1000)) / 1000)
    json.dump(results, open(f"{ROOT}/results/hunt/round19_models.json", "w"), indent=1)
    print("series                n_is  netIS%/mo | n_oos mean  win  net%/mo   t   worstDay worstWk | spa  plc | fresh n / mean")
    for k, r in sorted(results.items(), key=lambda kv: -(kv[1]["oos"].get("net_pct_mo") or -99)):
        a, o, f = r["wf_is"], r["oos"], r["fresh"]
        if o.get("n", 0) == 0:
            continue
        print(f'{k:14s} {a.get("n",0):4d} {a.get("net_pct_mo",float("nan")):+6.2f} | {o["n"]:4d} {o["mean"]:+6.0f} {o["win"]:.2f} {o["net_pct_mo"]:+6.2f} {o["t"]:+5.2f} {o["worst_day"]:+7.0f} {o["worst_week"]:+7.0f} | {r.get("spa_p",float("nan")):.2f} {r.get("placebo_p",float("nan")):.2f} | {f.get("n",0)} {f.get("mean",float("nan")):+.0f}')


if __name__ == "__main__":
    main()
