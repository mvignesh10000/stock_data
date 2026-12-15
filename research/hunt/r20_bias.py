#!/usr/bin/env python3
"""Round 20 A-bias (spec section 1): how much does choosing R5 with OOS in view weaken it? Diagnostics only.
(i) Bonferroni among the factors that pass the IS-only part of Gate S; (ii) re-selection with data to a cutoff only and what the selected factors do afterwards.
Usage: python3 research/hunt/r20_bias.py -> results/hunt/round20_bias.json"""
import json, os, sys
import numpy as np, polars as pl
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from r18_scan import FACT, bh, rho_p
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LAKE_END = 20261109


def mk_targets(p):
    p = p.filter(pl.col("d") <= LAKE_END).with_columns(pl.col("dte").clip(0, 5).alias("dtec"))
    y1 = p.filter(pl.col("tt") == 0).drop_nulls("ret")
    y2 = p.filter((pl.col("tt") == 1) & (pl.col("dte") >= 1)).drop_nulls("ret")
    y3 = p.filter(pl.col("tt") == 0).drop_nulls("fwd_bps")
    return y1, y2, y3


def resid(df, y, keys, cut):
    m = df.filter(pl.col("d") <= cut).group_by(keys).agg(pl.col(y).mean().alias("_m"))
    return df.join(m, on=keys, how="left").with_columns((pl.col(y) - pl.col("_m").fill_null(0)).alias("_y")).drop("_m")


def tests(y1, y2, y3, cut):
    out = []
    for f in FACT:
        out.append((f, "Y1", resid(y1, "ret", ["dtec"], cut), f))
        out.append((f, "Y2", resid(y2, "ret", ["dtec", "ngap"], cut), f))
    out.append(("G3", "Y3", resid(y3, "fwd_bps", ["dtec"], cut), "G3"))
    return out


def select(T, cut, start, fwd):
    """T: list of (factor, target, df with _y, col). Returns the selected rows with the forward-window rho."""
    rows = []
    for f, tg, df, col in T:
        df = df.drop_nulls(col)
        d = df["d"].to_numpy(); x = df[col].to_numpy().astype(float); y = df["_y"].to_numpy()
        w = (d >= start) & (d <= cut)
        if w.sum() < 150:
            continue
        mid = np.median(d[w]); h1 = w & (d < mid); h2 = w & (d >= mid)
        r, p, n = rho_p(x[w], y[w]); r1 = rho_p(x[h1], y[h1])[0]; r2 = rho_p(x[h2], y[h2])[0]
        row = dict(factor=f, target=tg, n=n, rho=r, p=p, rho_h1=r1, rho_h2=r2)
        for nm, (lo, hi) in fwd.items():
            m = (d > lo) & (d <= hi)
            rf, pf, nf = rho_p(x[m], y[m]); row[nm] = dict(rho=rf, n=nf, p_one_sided=(pf / 2 if np.sign(rf) == np.sign(r) else 1 - pf / 2))
        rows.append(row)
    q = bh([r["p"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = float(qq); s = np.sign(r["rho"])
        r["selected"] = bool(qq < 0.10 and np.sign(r["rho_h1"]) == s and np.sign(r["rho_h2"]) == s)
    return rows


def main():
    p = pl.read_parquet(f"{ROOT}/data/hunt/r18/panel.parquet")
    y1, y2, y3 = mk_targets(p)
    res = {}
    # (i) from the committed round 18 table
    fm = json.load(open(f"{ROOT}/results/hunt/round18_factor_map.json"))["rows"]
    cand = [r for r in fm if r["q"] < 0.10 and np.sign(r["rho_h1"]) == np.sign(r["rho_h2"]) == np.sign(r["rho_is"])]
    k = len(cand); r5 = [r for r in fm if r["factor"] == "R5" and r["target"] == "Y2"][0]
    res["i"] = dict(k_candidates=k, candidates=[f'{r["factor"]}-{r["target"]}' for r in cand], r5_p_oos_one_sided=r5["p_oos_one_sided"], r5_p_bonferroni=min(1.0, r5["p_oos_one_sided"] * k),
                    oos_confirmed=[f'{r["factor"]}-{r["target"]}' for r in cand if r["p_oos_one_sided"] < 0.05 and np.sign(r["rho_oos"]) == np.sign(r["rho_is"])])
    print("(i) IS-only candidates:", k, res["i"]["candidates"]); print("    R5 OOS one-sided p", round(r5["p_oos_one_sided"], 4), "x k =", round(res["i"]["r5_p_bonferroni"], 4), "; confirmed OOS:", res["i"]["oos_confirmed"])
    # (ii) re-selection experiments
    res["ii"] = {}
    for cut, fwd in ((20231231, {"next_year_2024": (20231231, 20241231), "to_lake_end": (20231231, LAKE_END)}), (20241231, {"oos_2025_to_lake_end": (20241231, LAKE_END)})):
        rows = select(tests(y1, y2, y3, cut), cut, 0, fwd)
        sel = [r for r in rows if r["selected"]]
        res["ii"][str(cut)] = dict(n_tests=len(rows), selected=sel)
        print(f"(ii) cutoff {cut}: {len(rows)} tests, selected {len(sel)}")
        for r in sorted(sel, key=lambda r: r["p"]):
            fw = "  ".join(f'{nm} rho {v["rho"]:+.3f} (p1 {v["p_one_sided"]:.3f}, n {v["n"]})' for nm, v in ((n, r[n]) for n in fwd))
            print(f'     {r["factor"]:3s} {r["target"]} rho {r["rho"]:+.3f} q {r["q"]:.3f} halves {r["rho_h1"]:+.2f}/{r["rho_h2"]:+.2f} -> {fw}')
    json.dump(res, open(f"{ROOT}/results/hunt/round20_bias.json", "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
