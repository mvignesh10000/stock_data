#!/usr/bin/env python3
"""Round 21 (spec: specs/round21_factors2.md): the 14 new factors added to the round 18 panel -> data/hunt/r21/panel21.parquet.
Needs data/hunt/r18/panel.parquet, data/hunt/r20/idx1m.parquet (r20_store.py build), data/hunt/yahoo/*.csv, the Dhan / Upstox option files (OI).
Usage: python3 research/hunt/r21_panel.py"""
import glob, math, os, sys
import numpy as np, polars as pl
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from r18_panel import yahoo

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = f"{ROOT}/data"; OUT = f"{D}/hunt/r21"


def daily():
    x = pl.read_parquet(f"{D}/hunt/r20/idx1m.parquet").sort("d", "m")
    x = x.with_columns(pl.col("c").log().diff().over("d").alias("r")).with_columns(pl.col("r").abs().alias("ar")).with_columns((pl.col("ar") * pl.col("ar").shift(1).over("d")).alias("bv1"))
    g = x.group_by("d").agg(pl.col("o").first().alias("o"), pl.col("c").last().alias("c"), (pl.col("r") ** 2).sum().alias("rv"), (pl.col("bv1").sum() * math.pi / 2).alias("bv"),
                            ((pl.col("r") ** 2) * (pl.col("r") > 0)).sum().alias("rsp"), ((pl.col("r") ** 2) * (pl.col("r") < 0)).sum().alias("rsn"), pl.len().alias("n")).filter(pl.col("n") > 300).sort("d")
    g = g.with_columns((pl.col("o") / pl.col("c").shift(1)).log().alias("gap"), pl.col("c").shift(1).alias("pc"))
    # strictly-before-d rolling statistics: shift(1) after rolling
    s = lambda e: e.shift(1)
    g = g.with_columns(
        s((pl.col("rv").rolling_mean(5) / pl.col("rv").rolling_mean(20)).log()).alias("F1"),
        s((pl.col("rv").rolling_sum(10) / pl.col("bv").rolling_sum(10)).log()).alias("F2"),
        s((pl.col("rsp").rolling_sum(10) - pl.col("rsn").rolling_sum(10)) / pl.col("rv").rolling_sum(10)).alias("F3"),
        s((pl.col("gap") ** 2).rolling_sum(20) / ((pl.col("gap") ** 2).rolling_sum(20) + pl.col("rv").rolling_sum(20))).alias("F4"),
        s(pl.col("gap").abs().rolling_mean(20)).alias("mabsgap20"),
        s((pl.col("c") / pl.col("c").shift(20)).log()).alias("F6"),
        s((pl.col("c") - pl.col("c").rolling_mean(50))).alias("ma50_dist"),
        s((pl.col("c") < pl.col("c").shift(1))).alias("down1"))
    g = g.with_columns(pl.col("F6").abs().alias("F7"))
    # consecutive down closes ending t-1 (cap 5)
    dn = g["down1"].fill_null(False).to_numpy(); k = 0; out = []
    for v in dn:
        k = k + 1 if v else 0; out.append(min(k, 5))
    # down1 is already shifted: it flags "close t-1 < close t-2"; the run of such flags ending at t is the streak ending t-1
    g = g.with_columns(pl.Series("F9", out, dtype=pl.Float64))
    return g.drop("down1")


def oi_block(days_exp):
    """put OI / call OI within +-500 of K0 at minutes 5 and 365: (d, tt) -> F14. days_exp: polars (d, tt, exp, K0)."""
    parts = []
    for f in sorted(glob.glob(f"{D}/_dl/nifty-dhan-weekly-1min-2021-2024/*.parquet")):
        x = pl.read_parquet(f, columns=["trade_date", "expiry_date", "expiry_rank", "minute_idx", "strike", "is_call", "oi"]).filter((pl.col("expiry_rank") == 0) & pl.col("minute_idx").is_in([5, 365]))
        parts.append(x.select(pl.col("trade_date").cast(pl.Int64).alias("d"), pl.col("minute_idx").cast(pl.Int32).alias("m"), pl.col("expiry_date").cast(pl.Int64).alias("exp"), pl.col("strike").cast(pl.Int64), pl.col("is_call").cast(pl.Int8).alias("cp"), pl.col("oi").cast(pl.Float64)))
    dmax = max(p["d"].max() for p in parts)
    fs = sorted(glob.glob(f"{D}/_dl/upstox-nifty-sensex-1min/options__NIFTY__expiry_eq_*.parquet") + glob.glob(f"{D}/upstox/options/NIFTY/expiry=*.parquet"), key=lambda f: f[-18:-8])
    for f in fs:
        e = int(f[-18:-8].replace("-", ""))
        x = pl.read_parquet(f, columns=["ts", "oi", "strike", "opt"]).with_columns(pl.col("ts").dt.strftime("%Y%m%d").cast(pl.Int64).alias("d"), (pl.col("ts").dt.hour().cast(pl.Int32) * 60 + pl.col("ts").dt.minute().cast(pl.Int32) - 555).alias("m"))
        x = x.filter(pl.col("m").is_in([5, 365]) & (pl.col("d") > dmax) & (pl.col("d") <= e))
        parts.append(x.select("d", "m", pl.lit(e, dtype=pl.Int64).alias("exp"), pl.col("strike").cast(pl.Int64), (pl.col("opt") == "CE").cast(pl.Int8).alias("cp"), pl.col("oi").cast(pl.Float64)))
    q = pl.concat(parts).unique(["d", "m", "exp", "strike", "cp"])
    j = days_exp.with_columns(pl.when(pl.col("tt") == 0).then(5).otherwise(365).cast(pl.Int32).alias("m")).join(q, on=["d", "m", "exp"], how="inner").filter((pl.col("strike") - pl.col("K0")).abs() <= 500)
    a = j.group_by(["d", "tt"]).agg((pl.col("oi") * (pl.col("cp") == 0)).sum().alias("poi"), (pl.col("oi") * (pl.col("cp") == 1)).sum().alias("coi"), pl.len().alias("nq"))
    return a.filter((pl.col("nq") >= 12) & (pl.col("poi") > 0) & (pl.col("coi") > 0)).select("d", "tt", (pl.col("poi") / pl.col("coi")).log().alias("F14"))


def main():
    os.makedirs(OUT, exist_ok=True)
    p = pl.read_parquet(f"{D}/hunt/r18/panel.parquet")
    g = daily()
    p = p.join(g.select("d", "F1", "F2", "F3", "F4", "mabsgap20", "F6", "F7", "ma50_dist", "F9"), on="d", how="left")
    p = p.with_columns((pl.col("ma50_dist") / pl.col("atr14")).alias("F8"))
    # F5: recent mean absolute overnight gap against the implied overnight move (iv is annualised ATM implied vol, ngap calendar days)
    p = p.with_columns(((pl.col("mabsgap20")) / (0.8 * pl.col("iv") * (pl.col("ngap").fill_null(1).clip(1, 4) / 365.0).sqrt())).log().alias("F5"))
    # F10: last weekly expiry of its calendar month; F11: turn of month
    exps = sorted(set(p["exp"].drop_nulls().to_list()))
    last_of_month = {}
    for e in exps:
        last_of_month[e // 100] = max(last_of_month.get(e // 100, 0), e)
    p = p.with_columns(pl.Series("F10", [float(e is not None and last_of_month.get(e // 100) == e) for e in p["exp"].to_list()]))
    sess = sorted(set(g["d"].to_list())); bym = {}
    for d in sess:
        bym.setdefault(d // 100, []).append(d)
    tom = {}
    for ds in bym.values():
        for i, d in enumerate(ds):
            tom[d] = float(i < 3 or i >= len(ds) - 2)
    p = p.with_columns(pl.Series("F11", [tom.get(d, np.nan) for d in p["d"].to_list()]))
    # F12, F13 from Yahoo, lagged one US session
    def lagged(k, expr, name):
        y = yahoo(k).with_columns(expr.alias(name)).select("d", name).drop_nulls().with_columns(pl.col("d").dt.strftime("%Y%m%d").cast(pl.Int64).alias("di")).sort("di")
        base = p.select("d").unique().sort("d").with_columns((pl.col("d") - 1).alias("dm1"))
        return base.join_asof(y.rename({"di": "dg"}), left_on="dm1", right_on="dg", strategy="backward").select("d", name)
    p = p.join(lagged("USVIX", (pl.col("close") / pl.col("close").shift(1) - 1).abs(), "F12"), on="d", how="left")
    r = pl.col("close").pct_change()
    p = p.join(lagged("SPX", (r.rolling_std(5) / r.rolling_std(20)).log(), "F13"), on="d", how="left")
    # F14 from OI
    de = p.with_columns(((pl.col("S") / 50).round() * 50).cast(pl.Int64).alias("K0")).select("d", "tt", "exp", "K0").drop_nulls().with_columns(pl.col("tt").cast(pl.Int32))
    oi = oi_block(de)
    p = p.with_columns(pl.col("tt").cast(pl.Int32)).join(oi, on=["d", "tt"], how="left")
    p.write_parquet(f"{OUT}/panel21.parquet")
    new = ["F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "F13", "F14"]
    print(p.shape); print(p.group_by("tt").agg([pl.col(c).drop_nulls().len().alias(c) for c in new]))


if __name__ == "__main__":
    main()
