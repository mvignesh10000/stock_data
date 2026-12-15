#!/usr/bin/env python3
"""Round 18 scan (spec: specs/round18_factor_map.md). Reads data/hunt/r18/panel.parquet, writes results/hunt/round18_factor_map.json and prints the table.
Targets: Y1 intraday long ATM straddle (tt 0), Y2 overnight long ATM straddle (tt 1, dte >= 1), Y3 synthetic-forward bps (G3 only).
"""
import json, os, sys
import numpy as np, polars as pl
from scipy.stats import spearmanr, rankdata, t as tdist

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IS_END, HALF, SEED, LAKE_END = 20241231, 20230701, 18, 20261109
FACT = ["V1", "V2", "V3", "V4", "V5", "V6", "V7", "R1", "R2", "R3", "R4", "R5", "G1", "G2", "G4", "G5", "B1", "B2"]


def cost(strad_in, strad_out):
    """round-trip cost in Rs per lot (65) of a long ATM straddle: 4 orders, statutory, slippage max(0.5 %, Rs 0.10) per fill on legs of half the straddle."""
    q = 65.0
    brok = 80.0
    stt = 0.0015 * strad_out * q
    exch = 0.000353 * (strad_in + strad_out) * q
    gst = 0.18 * (brok + exch)
    slip = 2 * q * (np.maximum(0.005 * strad_in / 2, 0.10) * 2 + np.maximum(0.005 * strad_out / 2, 0.10) * 2) / 2
    return brok + stt + exch + gst + slip


def demean(df, y, key_cols):
    """residual of y on the IS cell mean of key_cols (IS rows only define the means)."""
    ism = df.filter(pl.col("d") <= IS_END).group_by(key_cols).agg(pl.col(y).mean().alias("_m"))
    return df.join(ism, on=key_cols, how="left").with_columns((pl.col(y) - pl.col("_m").fill_null(0)).alias(y + "_r")).drop("_m")


def bh(p):
    p = np.asarray(p); n = len(p); o = np.argsort(p); q = np.empty(n)
    c = np.minimum.accumulate((p[o] * n / (np.arange(n) + 1))[::-1])[::-1]
    q[o] = np.minimum(c, 1)
    return q


def rho_p(x, y):
    m = ~(np.isnan(x) | np.isnan(y))
    if m.sum() < 30:
        return np.nan, np.nan, int(m.sum())
    r = spearmanr(x[m], y[m])[0]
    n = m.sum(); tt = r * np.sqrt((n - 2) / max(1e-12, 1 - r * r))
    return float(r), float(2 * tdist.sf(abs(tt), n - 2)), int(n)


def main():
    p = pl.read_parquet(f"{ROOT}/data/hunt/r18/panel.parquet").filter(pl.col("d") <= LAKE_END)  # FRESH days after LAKE_END are reported separately
    p = p.with_columns(pl.col("dte").clip(0, 5).alias("dtec"))
    y1 = p.filter(pl.col("tt") == 0).drop_nulls("ret")
    y2 = p.filter((pl.col("tt") == 1) & (pl.col("dte") >= 1)).drop_nulls("ret")
    y1 = demean(demean(y1, "ret", ["dtec"]), "rs", ["dtec"]).with_columns(pl.col("fwd_bps").alias("fwd"))
    y2 = demean(demean(y2, "ret", ["dtec", "ngap"]), "rs", ["dtec", "ngap"])
    y3 = demean(p.filter(pl.col("tt") == 0).drop_nulls("fwd_bps"), "fwd_bps", ["dtec"])
    tests = [(f, "Y1", y1, "ret_r", "rs_r") for f in FACT] + [(f, "Y2", y2, "ret_r", "rs_r") for f in FACT] + [("G3", "Y3", y3, "fwd_bps_r", "fwd_bps_r")]
    rows = []
    for f, tg, df, yc, rc in tests:
        df = df.drop_nulls(f)
        if df.height < 100:
            continue
        d = df["d"].to_numpy(); x = df[f].to_numpy().astype(float); y = df[yc].to_numpy(); rs = df[rc].to_numpy(); raw = df["rs" if tg != "Y3" else "fwd_bps"].to_numpy()
        isr, oos = d <= IS_END, d > IS_END
        r_is, p_is, n_is = rho_p(x[isr], y[isr]); r_oo, p_oo, n_oo = rho_p(x[oos], y[oos])
        h1 = isr & (d < HALF); h2 = isr & (d >= HALF)
        r_h1 = rho_p(x[h1], y[h1])[0]; r_h2 = rho_p(x[h2], y[h2])[0]
        lo, hi = np.nanpercentile(x[isr], [100 / 3, 200 / 3])
        def spread(mask):
            top, bot = mask & (x >= hi), mask & (x <= lo)
            return float(np.nanmean(rs[top]) - np.nanmean(rs[bot])), float(np.nanmean(raw[top])), float(np.nanmean(raw[bot])), int(top.sum()), int(bot.sum())
        s_is, s_oos = spread(isr), spread(oos)
        c = float(np.nanmean(cost(df["strad"].to_numpy()[isr], df["strad"].to_numpy()[isr] * (1 + df["ret"].to_numpy()[isr])))) if tg != "Y3" else float("nan")
        one_sided = (p_oo / 2) if (np.sign(r_oo) == np.sign(r_is)) else 1 - p_oo / 2
        rows.append(dict(factor=f, target=tg, n_is=n_is, n_oos=n_oo, rho_is=r_is, p_is=p_is, rho_h1=r_h1, rho_h2=r_h2, rho_oos=r_oo, p_oos_one_sided=float(one_sided),
                         spread_is=s_is[0], top_is=s_is[1], bot_is=s_is[2], spread_oos=s_oos[0], top_oos=s_oos[1], bot_oos=s_oos[2], n_top_is=s_is[3], n_bot_is=s_is[4], n_top_oos=s_oos[3], n_bot_oos=s_oos[4], cost=c))
    q = bh([r["p_is"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = float(qq)
        sgn = np.sign(r["rho_is"])
        same = (np.sign(r["rho_h1"]) == sgn) and (np.sign(r["rho_h2"]) == sgn) and (np.sign(r["rho_oos"]) == sgn)
        r["gate_S"] = bool(r["q"] < 0.10 and same and r["p_oos_one_sided"] < 0.05)
        if r["target"] == "Y3":
            r["gate_E"] = bool(abs(r["spread_is"]) >= 15 and abs(r["spread_oos"]) >= 15 and np.sign(r["spread_is"]) == np.sign(r["spread_oos"]))
        else:
            r["gate_E"] = bool(abs(r["spread_is"]) >= r["cost"] and abs(r["spread_oos"]) >= r["cost"] and np.sign(r["spread_is"]) == np.sign(r["spread_oos"]) == sgn)
    # family-wise: random circular shifts of the target against the factors (common day axis per target)
    rng = np.random.default_rng(SEED); B = 1000; mx = np.zeros(B)
    obs = max(abs(r["rho_is"]) for r in rows)
    cache = []
    for f, tg, df, yc, rc in tests:
        df = df.drop_nulls(f); df = df.filter(pl.col("d") <= IS_END)
        if df.height >= 100:
            cache.append((df[f].to_numpy().astype(float), df[yc].to_numpy()))
    for b in range(B):
        best = 0
        for x, y in cache:
            s = rng.integers(20, len(y) - 20)
            ys = np.roll(y, s)
            rr = np.corrcoef(rankdata(x), rankdata(ys))[0, 1]
            best = max(best, abs(rr))
        mx[b] = best
    fw_p = float((mx >= obs).mean())
    out = dict(n_tests=len(rows), max_abs_rho_is=obs, family_wise_p=fw_p, null_max_rho_q95=float(np.quantile(mx, 0.95)), rows=rows)
    json.dump(out, open(f"{ROOT}/results/hunt/round18_factor_map.json", "w"), indent=1)
    base = {}
    for nm, df in (("Y1", y1), ("Y2", y2)):
        for per, m in (("IS", df["d"] <= IS_END), ("OOS", df["d"] > IS_END)):
            s = df.filter(m); base[f"{nm}_{per}"] = dict(n=s.height, mean_rs=float(s["rs"].mean()), mean_ret=float(s["ret"].mean()))
    out["baseline"] = base
    json.dump(out, open(f"{ROOT}/results/hunt/round18_factor_map.json", "w"), indent=1)
    print("baseline", json.dumps(base))
    print(f"tests {len(rows)}; max |rho| IS {obs:.3f}; family-wise p {fw_p:.3f}; null 95% {np.quantile(mx, .95):.3f}")
    print("fac tg   n_is  rho_is  p_is    q   h1     h2    rho_oos p1oos | spr_IS  spr_OOS  cost  S E")
    for r in sorted(rows, key=lambda r: r["p_is"]):
        print(f'{r["factor"]:3s} {r["target"]} {r["n_is"]:5d} {r["rho_is"]:+.3f} {r["p_is"]:.4f} {r["q"]:.3f} {r["rho_h1"]:+.3f} {r["rho_h2"]:+.3f} {r["rho_oos"]:+.3f} {r["p_oos_one_sided"]:.3f} | {r["spread_is"]:+7.0f} {r["spread_oos"]:+7.0f} {r["cost"]:5.0f} {int(r["gate_S"])} {int(r["gate_E"])}')


if __name__ == "__main__":
    main()
