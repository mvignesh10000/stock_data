#!/usr/bin/env python3
"""Round 21 part 1 (spec: specs/round21_factors2.md): 60 tests of factors against the option's own frictionless ATM straddle P&L (Y1 intraday, Y2 overnight, Y4 expiry-day intraday).
Gate S: IS-only BH q < 0.10, same sign in both IS halves, then one OOS read (same sign, one-sided p < 0.05). Gate F: seller-side tercile frictionless mean >= round-trip cost in IS and OOS, Welch t >= 2 in IS.
Usage: python3 research/hunt/r21_scan.py -> results/hunt/round21_scan.json"""
import json, math, os, sys
import numpy as np, polars as pl
from scipy.stats import rankdata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from r18_scan import FACT as OLD, cost, bh, rho_p

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IS_END, HALF, LAKE_END, SEED = 20241231, 20230701, 20261109, 21
NEW = ["F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "F13", "F14"]


def resid(df, y, keys):
    if not keys:
        m = df.filter(pl.col("d") <= IS_END)[y].mean()
        return df.with_columns((pl.col(y) - m).alias(y + "_r"))
    ism = df.filter(pl.col("d") <= IS_END).group_by(keys).agg(pl.col(y).mean().alias("_m"))
    return df.join(ism, on=keys, how="left").with_columns((pl.col(y) - pl.col("_m").fill_null(0)).alias(y + "_r")).drop("_m")


def sides(x, ref):
    lo, hi = np.nanpercentile(ref, [100 / 3, 200 / 3])
    if lo == hi:
        return (x <= lo), (x > lo)
    return (x <= lo), (x >= hi)


def welch(a, b):
    return float((a.mean() - b.mean()) / math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))) if len(a) > 5 and len(b) > 5 else float("nan")


def main():
    p = pl.read_parquet(f"{ROOT}/data/hunt/r21/panel21.parquet").filter(pl.col("d") <= LAKE_END).with_columns(pl.col("dte").clip(0, 5).alias("dtec"))
    y1 = resid(resid(p.filter(pl.col("tt") == 0).drop_nulls("ret"), "ret", ["dtec"]), "rs", ["dtec"])
    y2 = resid(resid(p.filter((pl.col("tt") == 1) & (pl.col("dte") >= 1)).drop_nulls("ret"), "ret", ["dtec", "ngap"]), "rs", ["dtec", "ngap"])
    y4 = resid(resid(p.filter((pl.col("tt") == 0) & (pl.col("dte") == 0)).drop_nulls("ret"), "ret", []), "rs", [])
    tg = {"Y1": y1, "Y2": y2, "Y4": y4}
    tests = [(f, t) for f in NEW for t in ("Y1", "Y2", "Y4")] + [(f, "Y4") for f in OLD]
    rows = []
    for f, t in tests:
        df = tg[t].drop_nulls(f)
        if df.height < 100:
            print("skip", f, t, df.height); continue
        d = df["d"].to_numpy(); x = df[f].to_numpy().astype(float); y = df["ret_r"].to_numpy(); rs = df["rs"].to_numpy()
        isr, oos = d <= IS_END, d > IS_END
        r_is, p_is, n_is = rho_p(x[isr], y[isr]); r_oo, p_oo, n_oo = rho_p(x[oos], y[oos])
        h1 = isr & (d < HALF); h2 = isr & (d >= HALF)
        r1 = rho_p(x[h1], y[h1])[0]; r2 = rho_p(x[h2], y[h2])[0]
        one = (p_oo / 2) if np.sign(r_oo) == np.sign(r_is) else 1 - p_oo / 2
        # seller side: long-straddle return rises with the factor when rho > 0, so the seller sells the low side (and the reverse)
        bot, top = sides(x, x[isr])
        sell = bot if r_is > 0 else top; other = top if r_is > 0 else bot
        c_is = float(np.nanmean(cost(df["strad"].to_numpy()[isr], df["strad"].to_numpy()[isr] * (1 + df["ret"].to_numpy()[isr]))))
        m = lambda msk: float(np.mean(-rs[msk])) if msk.sum() else float("nan")
        row = dict(factor=f, target=t, n_is=n_is, n_oos=n_oo, rho_is=r_is, p_is=p_is, rho_h1=r1, rho_h2=r2, rho_oos=r_oo, p_oos_one_sided=float(one), cost=c_is,
                   sell_is=m(sell & isr), sell_oos=m(sell & oos), other_is=m(other & isr), other_oos=m(other & oos), n_sell_is=int((sell & isr).sum()), n_sell_oos=int((sell & oos).sum()),
                   welch_is=welch(-rs[sell & isr], -rs[other & isr]), welch_oos=welch(-rs[sell & oos], -rs[other & oos]))
        rows.append(row)
    q = bh([r["p_is"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = float(qq); s = np.sign(r["rho_is"])
        r["is_pass"] = bool(qq < 0.10 and np.sign(r["rho_h1"]) == s and np.sign(r["rho_h2"]) == s)
    k = sum(r["is_pass"] for r in rows)
    for r in rows:
        r["gate_S"] = bool(r["is_pass"] and np.sign(r["rho_oos"]) == np.sign(r["rho_is"]) and r["p_oos_one_sided"] < 0.05)
        r["p_oos_bonf"] = min(1.0, r["p_oos_one_sided"] * max(k, 1))
        r["gate_F"] = bool(r["sell_is"] >= r["cost"] and r["sell_oos"] >= r["cost"] and r["welch_is"] >= 2.0 and r["welch_oos"] > 0)
    # family-wise circular shift on IS
    rng = np.random.default_rng(SEED); B = 1000; cache = []
    for f, t in tests:
        df = tg[t].drop_nulls(f).filter(pl.col("d") <= IS_END)
        if df.height >= 100:
            cache.append((rankdata(df[f].to_numpy().astype(float)), df["ret_r"].to_numpy()))
    mx = np.zeros(B)
    for b in range(B):
        best = 0
        for xr, y in cache:
            s = rng.integers(20, len(y) - 20); best = max(best, abs(np.corrcoef(xr, rankdata(np.roll(y, s)))[0, 1]))
        mx[b] = best
    obs = max(abs(r["rho_is"]) for r in rows)
    out = dict(n_tests=len(rows), n_is_pass=k, max_abs_rho_is=obs, null_q95=float(np.quantile(mx, 0.95)), family_wise_p=float((mx >= obs).mean()), rows=rows)
    json.dump(out, open(f"{ROOT}/results/hunt/round21_scan.json", "w"), indent=1)
    print(f"tests {len(rows)}; IS passers (q<0.10, halves) {k}; max|rho| {obs:.3f} vs null 95% {np.quantile(mx, .95):.3f} (p {out['family_wise_p']:.3f})")
    print("fac tg  n_is  rho_is  p_is    q   h1     h2    rho_oos p1oos | sellIS sellOOS cost  welchIS | ISpass S F")
    for r in sorted(rows, key=lambda r: r["p_is"])[:24]:
        print(f'{r["factor"]:3s} {r["target"]} {r["n_is"]:5d} {r["rho_is"]:+.3f} {r["p_is"]:.4f} {r["q"]:.3f} {r["rho_h1"]:+.3f} {r["rho_h2"]:+.3f} {r["rho_oos"]:+.3f} {r["p_oos_one_sided"]:.3f} | {r["sell_is"]:+6.0f} {r["sell_oos"]:+6.0f} {r["cost"]:5.0f} {r["welch_is"]:+5.2f} | {int(r["is_pass"])} {int(r["gate_S"])} {int(r["gate_F"])}')
    print("Gate S passers:", [f'{r["factor"]}-{r["target"]}' for r in rows if r["gate_S"]], "| S and F:", [f'{r["factor"]}-{r["target"]}' for r in rows if r["gate_S"] and r["gate_F"]])


if __name__ == "__main__":
    main()
