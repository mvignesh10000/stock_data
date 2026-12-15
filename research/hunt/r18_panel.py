#!/usr/bin/env python3
"""Round 18: build the factor panel and the frictionless straddle targets (spec: specs/round18_factor_map.md).

Usage: python3 research/hunt/r18_panel.py fetch   # Yahoo daily series -> data/hunt/yahoo/*.csv
       python3 research/hunt/r18_panel.py build   # -> data/hunt/r18/panel.parquet (one row per day x evaluation time)
Times: tt = 0 evaluates at 09:20 (minute 5), tt = 1 at 15:20 (minute 365); every bar used for a factor has minute < the evaluation minute.
"""
import datetime as dt, glob, json, math, os, sys, urllib.parse, urllib.request
import numpy as np, polars as pl
from scipy.stats import norm

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = f"{ROOT}/data"
OUT = f"{D}/hunt/r18"
YAHOO = {"N225": "^N225", "HSI": "^HSI", "KS11": "^KS11", "SPX": "^GSPC", "USDINR": "USDINR=X", "WTI": "CL=F", "BRENT": "BZ=F",
         "US10Y": "^TNX", "DXY": "DX-Y.NYB", "USVIX": "^VIX"}
MT = {0: 5, 1: 365}  # evaluation minute


def fetch():
    os.makedirs(f"{D}/hunt/yahoo", exist_ok=True)
    for k, s in YAHOO.items():
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?range=10y&interval=1d"
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60)
        j = json.load(r)["chart"]["result"][0]
        q = j["indicators"]["quote"][0]
        off = j["meta"].get("gmtoffset", 0)
        rows = [(dt.datetime.utcfromtimestamp(t + off).date(), o, h, l, c) for t, o, h, l, c in zip(j["timestamp"], q["open"], q["high"], q["low"], q["close"])]
        pl.DataFrame(rows, schema=["d", "open", "high", "low", "close"], orient="row").write_csv(f"{D}/hunt/yahoo/{k}.csv")
        print(k, len(rows), rows[-1][0])


def load_spot():
    """minute table: d (int yyyymmdd), m (0..374), o, h, l, c for NIFTY and VIX."""
    out = {}
    for nm, deb, upx in (("nifty", "NIFTY 50_minute.csv", "index__NIFTY_1min.parquet"), ("vix", "INDIA VIX_minute.csv", "index__VIX_1min.parquet")):
        a = pl.read_csv(f"{D}/idxsrc/{deb}").with_columns(pl.col("date").str.to_datetime("%Y-%m-%d %H:%M:%S").cast(pl.Datetime("us")).alias("ts")).select("ts", "open", "high", "low", "close")
        b = pl.read_parquet(f"{D}/_dl/upstox-nifty-sensex-1min/{upx}").select("ts", "open", "high", "low", "close")
        nl = f"{D}/upstox/index/{upx.split('__')[1]}"  # newer lake from etl/upstox_backfill.py (optional)
        if os.path.exists(nl):
            b = pl.concat([b, pl.read_parquet(nl).select("ts", "open", "high", "low", "close")]).unique("ts").sort("ts")
        x = pl.concat([a.filter(pl.col("ts") < b["ts"].min()), b]).unique("ts").sort("ts")
        x = x.with_columns(pl.col("ts").dt.strftime("%Y%m%d").cast(pl.Int64).alias("d"),
                           (pl.col("ts").dt.hour().cast(pl.Int32) * 60 + pl.col("ts").dt.minute().cast(pl.Int32) - 555).alias("m"))
        out[nm] = x.filter(pl.col("m").is_between(0, 374)).select("d", "m", pl.col("open").alias("o"), pl.col("high").alias("h"), pl.col("low").alias("l"), pl.col("close").alias("c"))
    return out["nifty"], out["vix"]


def load_quotes(mins=(5, 10, 365, 370)):
    """long table of ATM-region option opens at minutes 5 and 365: d, m, exp (int), strike, cp (1 call), px. Rank-0 expiry only."""
    parts = []
    dh = sorted(glob.glob(f"{D}/_dl/nifty-dhan-weekly-1min-2021-2024/*.parquet"))
    dmax = 0
    for f in dh:
        x = pl.read_parquet(f, columns=["trade_date", "expiry_date", "expiry_rank", "minute_idx", "strike", "is_call", "open"]).filter(
            (pl.col("expiry_rank") == 0) & pl.col("minute_idx").is_in(list(mins)))
        dmax = max(dmax, x["trade_date"].max())
        parts.append(x.select(pl.col("trade_date").cast(pl.Int64).alias("d"), pl.col("minute_idx").cast(pl.Int32).alias("m"), pl.col("expiry_date").cast(pl.Int64).alias("exp"),
                              pl.col("strike").cast(pl.Int64), pl.col("is_call").cast(pl.Int8).alias("cp"), pl.col("open").cast(pl.Float64).alias("px")))
    fs = sorted(glob.glob(f"{D}/_dl/upstox-nifty-sensex-1min/options__NIFTY__expiry_eq_*.parquet") + glob.glob(f"{D}/upstox/options/NIFTY/expiry=*.parquet"), key=lambda f: f[-18:-8])
    exps = [int(f[-18:-8].replace("-", "")) for f in fs]
    ups = []
    for f, e in zip(fs, exps):
        x = pl.read_parquet(f, columns=["ts", "open", "strike", "opt"])
        x = x.with_columns(pl.col("ts").dt.strftime("%Y%m%d").cast(pl.Int64).alias("d"), (pl.col("ts").dt.hour().cast(pl.Int32) * 60 + pl.col("ts").dt.minute().cast(pl.Int32) - 555).alias("m"))
        x = x.filter(pl.col("m").is_in(list(mins)) & (pl.col("d") > dmax) & (pl.col("d") <= e))
        ups.append(x.select("d", "m", pl.lit(e, dtype=pl.Int64).alias("exp"), pl.col("strike").cast(pl.Int64), (pl.col("opt") == "CE").cast(pl.Int8).alias("cp"), pl.col("open").cast(pl.Float64).alias("px")))
    u = pl.concat(ups)
    # rank-0 expiry of day d = smallest lake expiry >= d; keep only those rows
    ex = pl.DataFrame({"exp": sorted(set(exps))})
    r0 = u.select("d").unique().sort("d").join_asof(ex.sort("exp").with_columns(pl.col("exp").alias("e0")), left_on="d", right_on="exp", strategy="forward").select("d", "e0")
    u = u.join(r0, on="d").filter(pl.col("exp") == pl.col("e0")).drop("e0")
    q = pl.concat(parts + [u]).filter(pl.col("px") > 0).unique(["d", "m", "exp", "strike", "cp"])
    return q


def bs76(F, K, T, sig, cp):
    sd = sig * np.sqrt(T)
    d1 = (np.log(F / K) + 0.5 * sd * sd) / sd
    d2 = d1 - sd
    c = F * norm.cdf(d1) - K * norm.cdf(d2)
    return np.where(cp == 1, c, c - F + K)


def iv76(p, F, K, T, cp):
    lo, hi = np.full(p.shape, 0.01), np.full(p.shape, 3.0)
    for _ in range(45):
        mid = 0.5 * (lo + hi)
        v = bs76(F, K, T, mid, cp)
        up = v < p
        lo = np.where(up, mid, lo)
        hi = np.where(up, hi, mid)
    r = 0.5 * (lo + hi)
    intr = np.where(cp == 1, np.maximum(F - K, 0), np.maximum(K - F, 0))
    return np.where((p > intr + 0.5) & (T > 0), r, np.nan)


def tyears(d, m, exp):
    now = np.array([dt.datetime.strptime(str(a), "%Y%m%d") + dt.timedelta(minutes=555 + int(b)) for a, b in zip(d, m)])
    ex = np.array([dt.datetime.strptime(str(a), "%Y%m%d") + dt.timedelta(hours=15, minutes=30) for a in exp])
    return np.array([(e - n).total_seconds() for e, n in zip(ex, now)]) / (365.0 * 86400.0)


def option_block(spot_at, q):
    """For each (d, m) in spot_at (cols d, m, S): rank-0 expiry, K0, straddle, iv, skew. Returns polars."""
    # expiry of the rank-0 contract on that day
    e = q.group_by("d").agg(pl.col("exp").first())
    s = spot_at.join(e, on="d", how="inner").with_columns(((pl.col("S") / 50).round() * 50).cast(pl.Int64).alias("K0"))
    qq = q.filter(pl.col("m").is_in([5, 365])).rename({"px": "p"})
    c0 = qq.filter(pl.col("cp") == 1).select("d", "m", "exp", pl.col("strike").alias("K0"), pl.col("p").alias("C0"))
    p0 = qq.filter(pl.col("cp") == 0).select("d", "m", "exp", pl.col("strike").alias("K0"), pl.col("p").alias("P0"))
    s = s.join(c0, on=["d", "m", "exp", "K0"], how="inner").join(p0, on=["d", "m", "exp", "K0"], how="inner")
    T = tyears(s["d"].to_numpy(), s["m"].to_numpy(), s["exp"].to_numpy())
    S = s["S"].to_numpy(); C0 = s["C0"].to_numpy(); P0 = s["P0"].to_numpy(); K0 = s["K0"].to_numpy().astype(float)
    F = K0 + C0 - P0
    strad = C0 + P0
    iv = strad / (0.8 * S * np.sqrt(np.maximum(T, 1e-6)))
    k = np.clip(0.75 * iv * np.sqrt(np.maximum(T, 1e-6)) * F, 100, 450)
    Kp = (np.round((F - k) / 50) * 50).astype(np.int64); Kc = (np.round((F + k) / 50) * 50).astype(np.int64)
    s = s.with_columns(pl.Series("T", T), pl.Series("F", F), pl.Series("strad", strad), pl.Series("iv", iv), pl.Series("Kp", Kp), pl.Series("Kc", Kc))
    pp = qq.filter(pl.col("cp") == 0).select("d", "m", "exp", pl.col("strike").alias("Kp"), pl.col("p").alias("Pp"))
    cc = qq.filter(pl.col("cp") == 1).select("d", "m", "exp", pl.col("strike").alias("Kc"), pl.col("p").alias("Cc"))
    s = s.join(pp, on=["d", "m", "exp", "Kp"], how="left").join(cc, on=["d", "m", "exp", "Kc"], how="left")
    F = s["F"].to_numpy(); T = s["T"].to_numpy()
    ivp = iv76(s["Pp"].fill_null(np.nan).to_numpy(), F, s["Kp"].to_numpy().astype(float), T, np.zeros(len(s)))
    ivc = iv76(s["Cc"].fill_null(np.nan).to_numpy(), F, s["Kc"].to_numpy().astype(float), T, np.ones(len(s)))
    return s.with_columns(pl.Series("skew", ivp - ivc)).select("d", "m", "S", "exp", "K0", "C0", "P0", "T", "strad", "iv", "skew")


def yahoo(k):
    return pl.read_csv(f"{D}/hunt/yahoo/{k}.csv", try_parse_dates=True).drop_nulls(["close"]).sort("d")


def stock_breadth(days):
    """per (d, tt): B1 = |share up - 0.5|, B2 = cross-sectional sd of returns vs previous close, using bars with minute < evaluation minute."""
    rows = []
    frames = []
    for f in sorted(glob.glob(f"{D}/_dl/stocks/*-EQ_1min.csv")):
        x = pl.read_csv(f, columns=["timestamp", "close"]).with_columns(pl.col("timestamp").str.slice(0, 19).str.to_datetime("%Y-%m-%d %H:%M:%S").alias("ts"))
        x = x.with_columns(pl.col("ts").dt.strftime("%Y%m%d").cast(pl.Int64).alias("d"), (pl.col("ts").dt.hour().cast(pl.Int32) * 60 + pl.col("ts").dt.minute().cast(pl.Int32) - 555).alias("m")).filter(pl.col("m").is_between(0, 374))
        pc = x.group_by("d").agg(pl.col("close").sort_by("m").last().alias("pc")).sort("d").with_columns(pl.col("pc").shift(1).alias("pc_prev"))
        for tt, m in MT.items():
            at = x.filter(pl.col("m") == m - 1).select("d", pl.col("close").alias("cm"))
            r = at.join(pc.select("d", "pc_prev"), on="d").with_columns((pl.col("cm") / pl.col("pc_prev") - 1).alias("r"), pl.lit(tt).alias("tt")).select("d", "tt", "r", pl.lit(os.path.basename(f)).alias("s"))
            frames.append(r.drop_nulls())
    a = pl.concat(frames)
    return a.group_by(["d", "tt"]).agg(((pl.col("r") > 0).mean() - 0.5).abs().alias("B1"), pl.col("r").std().alias("B2"), pl.len().alias("nstk")).filter(pl.col("nstk") >= 30)


def build():
    os.makedirs(OUT, exist_ok=True)
    nm, vx = load_spot()
    # daily table
    dd = nm.group_by("d").agg(pl.col("o").sort_by("m").first().alias("o"), pl.col("h").max().alias("h"), pl.col("l").min().alias("l"), pl.col("c").sort_by("m").last().alias("c"), pl.len().alias("n")).filter(pl.col("n") > 300).sort("d")
    dd = dd.with_columns(pl.col("c").shift(1).alias("pc"))
    dd = dd.with_columns(pl.max_horizontal(pl.col("h") - pl.col("l"), (pl.col("h") - pl.col("pc")).abs(), (pl.col("l") - pl.col("pc")).abs()).alias("tr"),
                         (pl.col("h") / pl.col("l")).log().pow(2).alias("pk"))
    # ATR and realised vol through the previous session
    dd = dd.with_columns(pl.col("tr").rolling_mean(14).shift(1).alias("atr14"), pl.col("tr").rolling_mean(5).shift(1).alias("atr5"), pl.col("tr").rolling_mean(20).shift(1).alias("atr20"),
                         ((pl.col("pk").rolling_mean(10).shift(1) * 252 / (4 * math.log(2))).sqrt()).alias("rv10"),
                         (pl.col("h").shift(1) - pl.col("l").shift(1)).alias("rng_prev"))
    vd = vx.group_by("d").agg(pl.col("c").sort_by("m").last().alias("vclose")).sort("d").with_columns(pl.col("vclose").shift(1).alias("vprev"))
    days = dd["d"].to_list()
    # minute lookups
    nopen = {(d, m): o for d, m, o in zip(nm["d"].to_list(), nm["m"].to_list(), nm["o"].to_list())}
    q = load_quotes()
    recs = []
    # spot at evaluation minute
    for tt, m in MT.items():
        sp = pl.DataFrame({"d": days, "m": [m] * len(days), "S": [nopen.get((d, m), np.nan) for d in days]}).drop_nulls("S")
        ob = option_block(sp, q).with_columns(pl.lit(tt).alias("tt"))
        recs.append(ob)
    ob = pl.concat(recs)
    # previous-evaluation IVs: yesterday 15:20 (same expiry) for tt = 0; today 09:20 for tt = 1
    o0 = ob.filter(pl.col("tt") == 0).select("d", pl.col("exp").alias("e0"), pl.col("iv").alias("iv0920"), pl.col("skew").alias("sk0920"))
    o1 = ob.filter(pl.col("tt") == 1).select("d", pl.col("exp").alias("e1"), pl.col("iv").alias("iv1520"), pl.col("skew").alias("sk1520"))
    nd = pl.DataFrame({"d": days[1:], "dprev": days[:-1]})
    prev = nd.join(o1.rename({"d": "dprev"}), on="dprev", how="left").select("d", "e1", pl.col("iv1520").alias("iv_prev1520"), pl.col("sk1520").alias("sk_prev1520"))
    ob = ob.join(prev, on="d", how="left").join(o0, on="d", how="left")
    # next-day 09:20 quote for the same contract (Y2) and same-day 15:20 quote (Y1)
    qq = q.rename({"px": "p"})
    K0 = ob.filter(pl.col("tt") == 1).select("d", "exp", "K0", "S", "C0", "P0")
    nxt = pl.DataFrame({"d": days[:-1], "dn": days[1:]})
    y2 = K0.join(nxt, on="d", how="inner")
    c = qq.filter((pl.col("cp") == 1) & (pl.col("m") == 5)).select(pl.col("d").alias("dn"), "exp", "strike", pl.col("p").alias("Cn"))
    p = qq.filter((pl.col("cp") == 0) & (pl.col("m") == 5)).select(pl.col("d").alias("dn"), "exp", "strike", pl.col("p").alias("Pn"))
    y2 = y2.join(c, left_on=["dn", "exp", "K0"], right_on=["dn", "exp", "strike"], how="inner").join(p, left_on=["dn", "exp", "K0"], right_on=["dn", "exp", "strike"], how="inner")
    y2 = y2.select("d", pl.lit(1).alias("tt"), (pl.col("Cn") + pl.col("Pn")).alias("exit_strad"), (pl.col("Cn") - pl.col("Pn")).alias("exit_fwd"), pl.col("dn"))
    x0 = ob.filter(pl.col("tt") == 0).select("d", "exp", "K0")
    ce = qq.filter((pl.col("cp") == 1) & (pl.col("m") == 365)).select("d", "exp", pl.col("strike").alias("K0"), pl.col("p").alias("Cx"))
    pe = qq.filter((pl.col("cp") == 0) & (pl.col("m") == 365)).select("d", "exp", pl.col("strike").alias("K0"), pl.col("p").alias("Px"))
    y1 = x0.join(ce, on=["d", "exp", "K0"], how="inner").join(pe, on=["d", "exp", "K0"], how="inner").select("d", pl.lit(0).alias("tt"), (pl.col("Cx") + pl.col("Px")).alias("exit_strad"), (pl.col("Cx") - pl.col("Px")).alias("exit_fwd"), pl.col("d").alias("dn"))
    ex = pl.concat([y1, y2])
    ob = ob.join(ex, on=["d", "tt"], how="left")
    qd = q.rename({"px": "p"})
    dm = pl.when(pl.col("tt") == 0).then(10).otherwise(370).cast(pl.Int32)
    ob = ob.with_columns(dm.alias("md"))
    cd = qd.filter(pl.col("cp") == 1).select(pl.col("d"), pl.col("m").alias("md"), "exp", pl.col("strike").alias("K0"), pl.col("p").alias("Cd"))
    pd_ = qd.filter(pl.col("cp") == 0).select(pl.col("d"), pl.col("m").alias("md"), "exp", pl.col("strike").alias("K0"), pl.col("p").alias("Pd"))
    ob = ob.join(cd, on=["d", "md", "exp", "K0"], how="left").join(pd_, on=["d", "md", "exp", "K0"], how="left").with_columns((pl.col("Cd") + pl.col("Pd")).alias("strad_d"))
    ob = ob.with_columns((pl.col("exit_strad") / pl.col("strad_d") - 1).alias("ret_d"), ((pl.col("exit_strad") - pl.col("strad_d")) * 65).alias("rs_d"))
    ob = ob.with_columns((pl.col("exit_strad") / pl.col("strad") - 1).alias("ret"), ((pl.col("exit_strad") - pl.col("strad")) * 65).alias("rs"),
                         (((pl.col("exit_fwd") - (pl.col("C0") - pl.col("P0"))) / pl.col("S")) * 1e4).alias("fwd_bps"))
    # overnight day-count: calendar days between d and dn
    ob = ob.with_columns(((pl.col("dn").cast(pl.Utf8).str.to_date("%Y%m%d") - pl.col("d").cast(pl.Utf8).str.to_date("%Y%m%d")).dt.total_days()).alias("ngap"),
                         ((pl.col("exp").cast(pl.Utf8).str.to_date("%Y%m%d") - pl.col("d").cast(pl.Utf8).str.to_date("%Y%m%d")).dt.total_days()).alias("dte"))
    # daily features
    f = dd.join(vd, on="d", how="left")
    gap = {d: nopen.get((d, 0), np.nan) for d in days}
    f = f.with_columns(pl.Series("o0915", [gap.get(d, np.nan) for d in f["d"].to_list()])).with_columns((pl.col("o0915") - pl.col("pc")).abs().alias("absgap"), (pl.col("o0915") - pl.col("pc")).alias("gap"))
    # spot at evaluation minute, range of first 5 minutes, last 60 minutes, VIX before the evaluation minute
    nm_ = nm.sort("d", "m")
    first5 = nm_.filter(pl.col("m") < 5).group_by("d").agg((pl.col("h").max() - pl.col("l").min()).alias("or5"))
    full = nm_.filter(pl.col("m") < 365).group_by("d").agg((pl.col("h").max() - pl.col("l").min()).alias("rng_sofar"))
    late = nm_.filter(pl.col("m").is_between(305, 364)).group_by("d").agg((pl.col("h").max() - pl.col("l").min()).alias("late60"))
    vv = {tt: vx.filter(pl.col("m") == m - 1).select("d", pl.col("c").alias(f"vix{tt}")) for tt, m in MT.items()}
    f = f.join(first5, on="d", how="left").join(full, on="d", how="left").join(late, on="d", how="left").join(vv[0], on="d", how="left").join(vv[1], on="d", how="left")
    # percentile of VIX within the trailing 250 previous closes (computed in numpy, causal)
    # global daily series, strictly lagged: use last row dated < d (or open gap on d for Asia)
    gl = {k: yahoo(k) for k in YAHOO}
    def lagged(k, col_fn, name):
        g = gl[k].with_columns(col_fn.alias(name)).select("d", name).drop_nulls().with_columns(pl.col("d").dt.strftime("%Y%m%d").cast(pl.Int64).alias("di")).sort("di")
        base = f.select("d").sort("d").with_columns((pl.col("d") - 1).alias("dm1"))
        # last observation strictly before d (yyyymmdd integers sort chronologically)
        return base.join_asof(g.rename({"di": "dg"}), left_on="dm1", right_on="dg", strategy="backward").select("d", name)
    cols = []
    cols.append(lagged("SPX", (pl.col("close") / pl.col("close").shift(1) - 1).abs(), "G4"))
    cols.append(lagged("SPX", (pl.col("close") / pl.col("close").shift(1) - 1), "spx_r"))
    for k in ("USDINR", "WTI", "BRENT", "DXY", "US10Y"):
        ch = (pl.col("close").diff() if k == "US10Y" else pl.col("close").pct_change())
        z = (ch.abs() / ch.rolling_std(250).shift(1)).alias(f"z_{k}")
        cols.append(lagged(k, z, f"z_{k}"))
    for c in cols:
        f = f.join(c, on="d", how="left")
    f = f.with_columns(pl.mean_horizontal([f"z_{k}" for k in ("USDINR", "WTI", "BRENT", "DXY", "US10Y")]).alias("G5"))
    # Asia open gap on day d (same date row) and same-day close-to-close
    for k in ("N225", "HSI", "KS11"):
        g = gl[k].with_columns((pl.col("open") / pl.col("close").shift(1) - 1).alias(f"og_{k}"), (pl.col("close") / pl.col("close").shift(1) - 1).alias(f"cc_{k}"),
                               pl.col("d").dt.strftime("%Y%m%d").cast(pl.Int64).alias("di")).select("di", f"og_{k}", f"cc_{k}")
        f = f.join(g.rename({"di": "d"}), on="d", how="left")
    og = [f"og_{k}" for k in ("N225", "HSI", "KS11")]; cc = [f"cc_{k}" for k in ("N225", "HSI", "KS11")]
    f = f.with_columns(pl.mean_horizontal([pl.col(c).abs() for c in og]).alias("G2_0"), pl.mean_horizontal(og).alias("G3"), pl.mean_horizontal([pl.col(c).abs() for c in cc]).alias("G2_1"))
    try:
        br = stock_breadth(days)
    except Exception as e:  # stock set unreadable: B tests drop out (spec section 4)
        print("breadth failed", e); br = pl.DataFrame({"d": [], "tt": [], "B1": [], "B2": []}, schema={"d": pl.Int64, "tt": pl.Int32, "B1": pl.Float64, "B2": pl.Float64})
    br = br.with_columns(pl.col("tt").cast(pl.Int32))
    ob = ob.with_columns(pl.col("tt").cast(pl.Int32)).join(f, on="d", how="left").join(br.select("d", "tt", "B1", "B2"), on=["d", "tt"], how="left")
    # factors
    t0 = pl.col("tt") == 0
    vix_now = pl.when(t0).then(pl.col("vix0")).otherwise(pl.col("vix1"))
    ivd = pl.col("iv") / math.sqrt(252) * pl.col("S")
    ob = ob.with_columns(
        vix_now.alias("vix_now"),
        (vix_now / pl.col("vprev")).log().alias("V2"),
        (pl.col("iv") / (vix_now / 100)).log().alias("V3"),
        (pl.col("iv") / pl.col("rv10")).log().alias("V4"),
        pl.col("skew").alias("V5"),
        pl.when(t0).then(pl.col("skew") - pl.col("sk_prev1520")).otherwise(pl.col("skew") - pl.col("sk0920")).alias("V6"),
        pl.when(t0).then(pl.when(pl.col("exp") == pl.col("e1")).then((pl.col("iv") / pl.col("iv_prev1520")).log()).otherwise(None)).otherwise(pl.when(pl.col("exp") == pl.col("e0")).then((pl.col("iv") / pl.col("iv0920")).log()).otherwise(None)).alias("V7"),
        (ivd / pl.col("atr14")).log().alias("R1"),
        pl.when(t0).then(pl.col("rng_prev") / pl.col("atr14")).otherwise(pl.col("rng_sofar") / pl.col("atr14")).alias("R2"),
        (pl.col("absgap") / pl.col("atr14")).alias("R3"),
        pl.when(t0).then(pl.col("or5") / pl.col("atr14")).otherwise(pl.col("late60") / pl.col("atr14")).alias("R4"),
        (pl.col("atr5") / pl.col("atr20")).log().alias("R5"),
        (pl.col("absgap") / ivd).alias("G1"),
        pl.when(t0).then(pl.col("G2_0")).otherwise(pl.col("G2_1")).alias("G2"),
    )
    keep = ["d", "tt", "exp", "dte", "ngap", "S", "strad", "iv", "ret", "rs", "ret_d", "rs_d", "strad_d", "fwd_bps", "vix_now", "V2", "V3", "V4", "V5", "V6", "V7", "R1", "R2", "R3", "R4", "R5", "G1", "G2", "G3", "G4", "G5", "B1", "B2", "gap", "absgap", "atr14", "rv10", "spx_r", "pc"]
    ob = ob.select(keep).sort("d", "tt")
    # V1: percentile of VIX (entry-time value) within the previous 250 session closes
    v = vd.sort("d"); vc = v["vclose"].to_numpy(); vdl = v["d"].to_list(); pct = {}
    for i, d in enumerate(vdl):
        if i >= 120:
            w = vc[max(0, i - 250):i]; pct[d] = w
    ob = ob.with_columns(pl.Series("V1", [float((pct[d] < vn).mean()) if d in pct and not np.isnan(vn) else np.nan for d, vn in zip(ob["d"].to_list(), ob["vix_now"].to_list())]))
    ob.write_parquet(f"{OUT}/panel.parquet")
    print(ob.shape); print(ob.group_by("tt").agg(pl.len(), pl.col("ret").drop_nulls().len().alias("n_ret"), pl.col("V5").drop_nulls().len().alias("n_skew"), pl.col("B1").drop_nulls().len().alias("n_B1"), pl.col("G3").drop_nulls().len().alias("n_G3"), pl.col("G5").drop_nulls().len().alias("n_G5")))


if __name__ == "__main__":
    {"fetch": fetch, "build": build}[sys.argv[1]]()
