#!/usr/bin/env python3
"""Round 21 part 2 (spec: specs/round21_factors2.md + Amendment A): walk-forward models on 32 factors -> unhedged overnight sellers (naked straddle, strangle +-200), % of real margin.
Usage: python3 research/hunt/r21_models.py -> results/hunt/round21_models.json"""
import json, math, os, sys, warnings
import numpy as np, polars as pl
from sklearn.cluster import KMeans
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.mixture import GaussianMixture
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r19_models as m19, r20_overnight as ov
from r18_panel import load_quotes
from r18_scan import FACT as OLD
from r21_scan import NEW

ROOT, IS_END, LAKE_END, WARM, REFIT = ov.ROOT, 20241231, 20261109, 250, 63
F32 = OLD + NEW
STRUCTS = ["A1 naked straddle", "A strangle +-200"]


def frame():
    p = pl.read_parquet(f"{ROOT}/data/hunt/r21/panel21.parquet").filter((pl.col("tt") == 1) & (pl.col("dte") >= 1)).drop_nulls("ret").sort("d")
    return p


def eperc(v, i, q, minh=120):
    h = v[:i]; h = h[~np.isnan(h)]
    return np.percentile(h, q) if len(h) >= minh else np.nan


def ez(v, i):
    h = v[:i]; h = h[~np.isnan(h)]
    return (v[i] - h.mean()) / (h.std() + 1e-12) if len(h) > 60 and not np.isnan(v[i]) else np.nan


def signals(p, kind):
    n = p.height; y = p["ret"].to_numpy(); sig = np.zeros(n, bool)
    r5 = p["R5"].to_numpy().astype(float); f4 = p["F4"].to_numpy().astype(float)
    if kind == "M1":
        for i in range(n):
            c = eperc(r5, i, 100 / 3); sig[i] = (not np.isnan(c)) and r5[i] <= c
        return sig
    if kind == "M7":
        for i in range(n):
            a, b = eperc(r5, i, 100 / 3), eperc(f4, i, 200 / 3)
            sig[i] = (not np.isnan(a)) and (not np.isnan(b)) and r5[i] <= a and f4[i] >= b
        return sig
    if kind == "M7b":
        sc = np.array([ez(r5, i) - ez(f4, i) for i in range(n)])
        for i in range(n):
            c = eperc(sc, i, 100 / 3)
            sig[i] = (not np.isnan(c)) and (not np.isnan(sc[i])) and sc[i] <= c
        return sig
    X = np.column_stack([np.column_stack([p[f].to_numpy().astype(float) for f in F32]), m19.onehot(p)]); pred = np.full(n, np.nan); i0 = WARM
    cols = [F32.index(c) for c in ("R5", "R1", "V1", "G5", "V4")]; cols6 = [F32.index(c) for c in ("R5", "F1", "vix_now", "F4")] if "vix_now" in F32 else None
    while i0 < n:
        i1 = min(i0 + REFIT, n); tr = np.arange(0, i0)
        med = np.nanmedian(X[tr], axis=0); med = np.where(np.isnan(med), 0, med)
        Xt = np.where(np.isnan(X[tr]), med, X[tr]); mu = Xt.mean(0); sd = Xt.std(0) + 1e-9
        Z = (np.where(np.isnan(X), med, X) - mu) / sd
        if kind == "M3":
            pred[i0:i1] = Ridge(alpha=300.0).fit(Z[tr], y[tr]).predict(Z[i0:i1])
        elif kind == "M4":
            pred[i0:i1] = HistGradientBoostingRegressor(max_iter=150, learning_rate=0.05, max_depth=3, max_leaf_nodes=7, min_samples_leaf=40, l2_regularization=10.0, random_state=19).fit(Z[tr], y[tr]).predict(Z[i0:i1])
        elif kind == "M5":
            km = KMeans(n_clusters=3, n_init=10, random_state=19).fit(Z[tr][:, cols]); lab = km.labels_
            rich = int(np.argmin([y[tr][lab == k].mean() if (lab == k).any() else np.inf for k in range(3)]))
            pred[i0:i1] = np.where(km.predict(Z[i0:i1][:, cols]) == rich, -1.0, 1.0)
        elif kind == "M6":
            W = np.column_stack([p["R5"].to_numpy(), p["F1"].to_numpy(), np.log(p["vix_now"].to_numpy()), p["F4"].to_numpy()]).astype(float)
            wm = np.nanmedian(W[tr], axis=0); W = np.where(np.isnan(W), wm, W); wmu, wsd = W[tr].mean(0), W[tr].std(0) + 1e-9; W = (W - wmu) / wsd
            gm = GaussianMixture(n_components=3, covariance_type="full", random_state=21, n_init=3).fit(W[tr]); lab = gm.predict(W[tr])
            rich = int(np.argmin([y[tr][lab == k].mean() if (lab == k).sum() > 10 else np.inf for k in range(3)]))
            pred[i0:i1] = np.where(gm.predict(W[i0:i1]) == rich, -1.0, 1.0)
        i0 = i1
    for i in range(n):
        if np.isnan(pred[i]):
            continue
        if kind in ("M5", "M6"):
            sig[i] = pred[i] < 0
        else:
            h = pred[:i]; h = h[~np.isnan(h)]; sig[i] = len(h) >= 30 and pred[i] <= np.percentile(h, 100 / 3)
    return sig


def main():
    q_ = load_quotes(mins=(5, 365))
    quo = {(d, m, e, k, c): px for d, m, e, k, c, px in zip(q_["d"].to_list(), q_["m"].to_list(), q_["exp"].to_list(), q_["strike"].to_list(), q_["cp"].to_list(), q_["px"].to_list())}
    full = pl.read_parquet(f"{ROOT}/data/hunt/r18/panel.parquet"); sess = sorted(set(full["d"].to_list())); nxt = dict(zip(sess[:-1], sess[1:]))
    p = frame().filter(pl.col("d") < max(sess)); dl = p["d"].to_list(); first = dl[WARM]
    S = dict(zip(dl, p["S"].to_list())); EX = dict(zip(dl, p["exp"].to_list()))
    kinds = ["M1", "M3", "M4", "M5", "M6", "M7", "M7b"]
    sig = {k: signals(p, k) for k in kinds}
    for k in kinds:
        print(k, "signals", int(sig[k].sum()))
    all_days = [d for d in dl if d >= first]
    per = {"wf_is": (first, IS_END), "oos": (IS_END + 1, LAKE_END), "fresh": (LAKE_END + 1, 99999999)}
    res, series = {}, {}
    for sn in STRUCTS:
        mk, legs = ov.STRUCT[sn]; mg0 = ov.MG[mk]
        for kd in kinds:
            rows = []
            for d, s in zip(dl, sig[kd]):
                if not s or d < first:
                    continue
                K0 = int(round(S[d] / 50) * 50); v = ov.trade_pnl(quo, d, nxt[d], EX[d], K0, legs, 0.005, True)
                if v is not None:
                    rows.append((d, v, mg0 * S[d] / ov.SPOT_NOW))
            series[f"{sn}|{kd}"] = rows
            res[f"{sn}|{kd}"] = {pn: ov.stats(rows, lo, hi, all_days if pn != "fresh" else [d for d in dl if d >= lo]) for pn, (lo, hi) in per.items()}
    keys = list(series)
    axis = sorted(d for d in sess if IS_END < d <= LAKE_END); pos = {d: i for i, d in enumerate(axis)}
    M = np.zeros((len(axis), len(keys)))
    for j, k in enumerate(keys):
        for d, v, mg in series[k]:
            if d in pos:
                M[pos[d], j] += v / mg * 100
    pv, _ = m19.spa_c(M)
    # placebo vs every night, paired difference vs M1
    rng = np.random.default_rng(210)
    for sn in STRUCTS:
        mk, legs = ov.STRUCT[sn]; mg0 = ov.MG[mk]; pool = []
        for d in all_days:
            if IS_END < d <= LAKE_END:
                v = ov.trade_pnl(quo, d, nxt[d], EX[d], int(round(S[d] / 50) * 50), legs, 0.005, True)
                if v is not None:
                    pool.append(v / (mg0 * S[d] / ov.SPOT_NOW) * 100)
        pool = np.array(pool); j1 = keys.index(f"{sn}|M1")
        for kd in kinds:
            k = f"{sn}|{kd}"; j = keys.index(k); res[k]["spa_p"] = pv
            ov_ = [v / mg * 100 for d, v, mg in series[k] if IS_END < d <= LAKE_END]
            if len(ov_) >= 5 and len(pool) > len(ov_):
                obs = float(np.mean(ov_)); res[k]["placebo_p"] = float(sum(rng.choice(pool, len(ov_), replace=False).mean() >= obs for _ in range(1000)) / 1000)
            dlt = M[:, j] - M[:, j1]
            res[k]["paired_vs_M1_t"] = float(dlt.mean() / (dlt.std(ddof=1) / math.sqrt(len(dlt)))) if kd != "M1" and dlt.std() > 0 else None
            res[k]["paired_vs_M1_mean_pct_per_night"] = float(dlt.mean())
            o, a = res[k]["oos"], res[k]["wf_is"]
            if o.get("n") and a.get("n"):
                edge = a["spec"] if False else None
    for k in keys:
        a = {}
        for d, v, mg in series[k]:
            a.setdefault(d // 10000, []).append(v / mg * 100)
        res[k]["by_year_pct"] = {str(y): [len(x), float(sum(x))] for y, x in sorted(a.items())}
        o, a_ = res[k]["oos"], res[k]["wf_is"]
        if o.get("n") and a_.get("n"):
            edge = a_["net_pct_mo"] > 0 and o["net_pct_mo"] >= 1.0 and o["t"] >= 2.0 and res[k]["spa_p"] <= 0.10 and res[k].get("placebo_p", 1) <= 0.10 and o["months_profitable"] >= 0.60
            lim = o["worst_night_pct"] >= -3 and o["worst_week_pct"] >= -5
            res[k]["tier"] = 1 if (edge and lim and o["net_pct_mo"] >= 3.0) else (2 if edge else 3)
            res[k]["limits_ok"] = bool(lim)
            res[k]["limit_adjusted_pct_mo"] = float(o["net_pct_mo"] / max(1.0, -o["worst_night_pct"] / 3, -o["worst_week_pct"] / 5))
    json.dump(res, open(f"{ROOT}/results/hunt/round21_models.json", "w"), indent=1)
    for k in keys:
        if "tier" in res[k]:
            print("tier", k, res[k]["tier"], "limits_ok", res[k]["limits_ok"], "limit-adj %/mo", round(res[k]["limit_adjusted_pct_mo"], 2), "by year", {y: (v[0], round(v[1], 1)) for y, v in res[k]["by_year_pct"].items()})
    print(f"SPA_c over {len(keys)} series (OOS): p {pv:.3f}")
    print("series                    | WF-IS n %/mo (t) | OOS n  mean   %/mo    t  worstN% worstW% mProf | placebo vsM1_t | FRESH n mean")
    for k in keys:
        r = res[k]; a, o, f = r["wf_is"], r["oos"], r["fresh"]
        if not o.get("n"):
            print(f"{k:26s} OOS no trades"); continue
        print(f'{k:26s}| {a.get("n", 0):4d} {a.get("net_pct_mo", float("nan")):+6.2f} ({a.get("t", float("nan")):+5.2f}) | {o["n"]:4d} {o["mean_rs"]:+6.0f} {o["net_pct_mo"]:+6.2f} {o["t"]:+5.2f} {o["worst_night_pct"]:+7.2f} {o["worst_week_pct"]:+7.2f} {o["months_profitable"]:.2f} | {r.get("placebo_p", float("nan")):.2f} {r.get("paired_vs_M1_t") if r.get("paired_vs_M1_t") is None else round(r["paired_vs_M1_t"], 2)} | {f.get("n", 0)} {f.get("mean_rs", float("nan")):+.0f}')


if __name__ == "__main__":
    main()
