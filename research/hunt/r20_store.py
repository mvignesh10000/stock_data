#!/usr/bin/env python3
"""Round 20 part B: minute-level store of the rank-0 weekly NIFTY option quotes (open and close of every 1-minute bar, strikes within +-1000 of the 09:20 ATM)
and the index / VIX minute bars, read directly from the Kaggle files and the Upstox lake (same sources and rank-0 rule as r18_panel.load_quotes).
Usage: python3 research/hunt/r20_store.py build   -> data/hunt/r20/q1m.parquet, idx1m.parquet (git-ignored, rebuildable)
Library: load() -> dict day -> Day(exp, dte, base, O, C, spot_o, spot_c, vix_c)"""
import glob, os, sys
import numpy as np, polars as pl

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = f"{ROOT}/data"; OUT = f"{D}/hunt/r20"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def build():
    from r18_panel import load_spot
    os.makedirs(OUT, exist_ok=True)
    nm, vx = load_spot()
    nm.write_parquet(f"{OUT}/idx1m.parquet"); vx.write_parquet(f"{OUT}/vix1m.parquet")
    open0 = nm.filter(pl.col("m") == 5).select("d", pl.col("o").alias("s0"))
    parts, dmax = [], 0
    for f in sorted(glob.glob(f"{D}/_dl/nifty-dhan-weekly-1min-2021-2024/*.parquet")):
        x = pl.read_parquet(f, columns=["trade_date", "expiry_date", "expiry_rank", "minute_idx", "strike", "is_call", "open", "close"]).filter(pl.col("expiry_rank") == 0)
        dmax = max(dmax, x["trade_date"].max())
        parts.append(x.select(pl.col("trade_date").cast(pl.Int64).alias("d"), pl.col("minute_idx").cast(pl.Int32).alias("m"), pl.col("expiry_date").cast(pl.Int64).alias("exp"),
                              pl.col("strike").cast(pl.Int64), pl.col("is_call").cast(pl.Int8).alias("cp"), pl.col("open").cast(pl.Float32).alias("o"), pl.col("close").cast(pl.Float32).alias("c")))
    fs = sorted(glob.glob(f"{D}/_dl/upstox-nifty-sensex-1min/options__NIFTY__expiry_eq_*.parquet") + glob.glob(f"{D}/upstox/options/NIFTY/expiry=*.parquet"), key=lambda f: f[-18:-8])
    exps = [int(f[-18:-8].replace("-", "")) for f in fs]
    ups = []
    for f, e in zip(fs, exps):
        x = pl.read_parquet(f, columns=["ts", "open", "close", "strike", "opt"])
        x = x.with_columns(pl.col("ts").dt.strftime("%Y%m%d").cast(pl.Int64).alias("d"), (pl.col("ts").dt.hour().cast(pl.Int32) * 60 + pl.col("ts").dt.minute().cast(pl.Int32) - 555).alias("m"))
        x = x.filter(pl.col("m").is_between(0, 374) & (pl.col("d") > dmax) & (pl.col("d") <= e))
        ups.append(x.select("d", "m", pl.lit(e, dtype=pl.Int64).alias("exp"), pl.col("strike").cast(pl.Int64), (pl.col("opt") == "CE").cast(pl.Int8).alias("cp"), pl.col("open").cast(pl.Float32).alias("o"), pl.col("close").cast(pl.Float32).alias("c")))
    u = pl.concat(ups)
    ex = pl.DataFrame({"exp": sorted(set(exps))})
    r0 = u.select("d").unique().sort("d").join_asof(ex.sort("exp").with_columns(pl.col("exp").alias("e0")), left_on="d", right_on="exp", strategy="forward").select("d", "e0")
    u = u.join(r0, on="d").filter(pl.col("exp") == pl.col("e0")).drop("e0")
    q = pl.concat(parts + [u]).filter(pl.col("m").is_between(0, 374) & (pl.col("o") > 0)).unique(["d", "m", "exp", "strike", "cp"])
    q = q.join(open0, on="d").filter((pl.col("strike") - pl.col("s0")).abs() <= 1000).drop("s0")
    q.write_parquet(f"{OUT}/q1m.parquet")
    print(q.shape, q["d"].min(), q["d"].max(), q["d"].n_unique())


class Day:
    __slots__ = ("d", "exp", "dte", "base", "O", "C", "so", "sc", "vc", "Of", "Cf")


def load():
    """dict d -> Day. O, C: float32 [375, nstrike, 2] (cp 0 = put, 1 = call), NaN where there is no print; strike = base + 50 * i."""
    import datetime as dt
    q = pl.read_parquet(f"{OUT}/q1m.parquet")
    nm = pl.read_parquet(f"{OUT}/idx1m.parquet"); vx = pl.read_parquet(f"{OUT}/vix1m.parquet")
    days = {}
    sp = {d: (g.sort("m")) for d, g in nm.partition_by("d", as_dict=True, maintain_order=True).items()} if False else None
    nmp = {k[0] if isinstance(k, tuple) else k: g.sort("m") for k, g in nm.partition_by("d", as_dict=True).items()}
    vxp = {k[0] if isinstance(k, tuple) else k: g.sort("m") for k, g in vx.partition_by("d", as_dict=True).items()}
    for k, g in q.partition_by("d", as_dict=True).items():
        d = k[0] if isinstance(k, tuple) else k
        if d not in nmp or len(nmp[d]) < 370:
            continue
        lo, hi = int(g["strike"].min()), int(g["strike"].max()); ns = (hi - lo) // 50 + 1
        O = np.full((375, ns, 2), np.nan, np.float32); C = O.copy()
        mi = g["m"].to_numpy(); si = ((g["strike"].to_numpy() - lo) // 50).astype(int); ci = g["cp"].to_numpy().astype(int)
        O[mi, si, ci] = g["o"].to_numpy(); C[mi, si, ci] = g["c"].to_numpy()
        x = Day(); x.d = d; x.exp = int(g["exp"][0]); x.base = lo; x.O, x.C = O, C
        x.dte = (dt.datetime.strptime(str(x.exp), "%Y%m%d") - dt.datetime.strptime(str(d), "%Y%m%d")).days
        s = nmp[d]; so = np.full(375, np.nan); sc = so.copy(); so[s["m"].to_numpy()] = s["o"].to_numpy(); sc[s["m"].to_numpy()] = s["c"].to_numpy(); x.so, x.sc = so, sc
        vc = np.full(375, np.nan)
        if d in vxp:
            vc[vxp[d]["m"].to_numpy()] = vxp[d]["c"].to_numpy()
        x.vc = vc
        days[d] = x
    return days


if __name__ == "__main__":
    {"build": build}[sys.argv[1]]()
