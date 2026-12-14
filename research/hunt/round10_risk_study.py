#!/usr/bin/env python3
"""Round 10 risk studies (research/hunt/specs/round10_volume_reversal.md, round10_vix_surprise.md, round10_realized_skew.md).
NIFTY only. Every arm trades intraday (no overnight hold).

volume: aggregate rupee turnover of the Nifty 50 stocks (1-min close x volume, Kaggle shreyashautomation/nifty50-1min-data),
        abnormal vs its own last 20 sessions, as a condition on the index move (Campbell-Grossman-Wang reversal).
vixsur: India VIX change not explained by the Nifty move (rolling 60-session beta), as a fear-surprise signal.
skew:   realised skewness and signed semivariance of 1-min Nifty returns, morning and full day.

  python3 research/hunt/round10_risk_study.py --vix-csv "<dir>/INDIA VIX_minute.csv" --stocks <dir with *-EQ_1min.csv>
      Step 1 gates -> results/hunt/round10_risk_study.json (a family whose data is missing is reported NOT RUN)
  python3 research/hunt/round10_risk_study.py --vix-csv ... --stocks ... --step2 volume|vixsur|skew
      only for a family with a passing gate -> results/hunt/round10_risk_sim.json
Index: data/r13/idx_min.parquet (research/r13/idx.py). VIX: the debashis CSV joined with data/upstox/index/VIX_1min.parquet.
"""
import glob, json, math, os, sys
import numpy as np
import polars as pl

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
import lib  # noqa: E402
from lib import run, line, IDX  # noqa: E402
from round6_risk_study import SPLIT, stats, quintile_gate, SignalBuy  # noqa: E402

ROOT = os.path.join(HERE, "..", "..")
M920, M1230, M1515 = IDX("09:20"), IDX("12:30"), IDX("15:15")
N_ABN, N_BETA = 20, 60
MOVE_MIN = 30  # bps: smallest index move the volume arms act on


def arg(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else None


def minute_frame(x):
    """polars frame with ts (naive local time) -> {date: float64[375] closes} plus extra columns summed per minute."""
    x = x.with_columns(pl.col("ts").dt.strftime("%Y%m%d").cast(pl.Int64).alias("d"),
                       (pl.col("ts").dt.hour().cast(pl.Int32) * 60 + pl.col("ts").dt.minute().cast(pl.Int32) - 555).alias("m"))
    return x.filter(pl.col("m").is_between(0, 374))


def to_days(x, col):
    out = {}
    for d, m, v in x.select("d", "m", col).sort("d", "m").iter_rows():
        out.setdefault(d, np.full(375, np.nan))[m] = v
    return out


def load_index():
    return to_days(minute_frame(pl.read_parquet(os.path.join(ROOT, "data/r13/idx_min.parquet"))), "close")


def load_vix(csv_path):
    parts = []
    if csv_path and os.path.exists(csv_path):
        parts.append(pl.read_csv(csv_path).select(pl.col("date").str.slice(0, 19).str.to_datetime("%Y-%m-%d %H:%M:%S").alias("ts"), "close"))
    up = os.path.join(ROOT, "data/upstox/index/VIX_1min.parquet")
    if os.path.exists(up):
        b = pl.read_parquet(up).select(pl.col("ts").dt.replace_time_zone(None).cast(pl.Datetime("us")), "close")
        if parts:
            parts[0] = parts[0].with_columns(pl.col("ts").cast(pl.Datetime("us"))).filter(pl.col("ts") < b["ts"].min())
        parts.append(b)
    if not parts:
        return {}
    return to_days(minute_frame(pl.concat(parts).unique("ts").sort("ts")), "close")


def load_turnover(folder):
    """Sum over all stock files of close x volume per minute (Rs). Timestamps like 2021-06-21 09:15:00[+05:30]."""
    fs = sorted(glob.glob(os.path.join(folder or "", "*_1min.csv")))
    if not fs:
        return {}
    acc = None
    for f in fs:
        x = pl.read_csv(f, columns=["timestamp", "close", "volume"], schema_overrides={"timestamp": pl.Utf8})
        x = x.select(pl.col("timestamp").str.replace("T", " ").str.slice(0, 16).str.to_datetime("%Y-%m-%d %H:%M").alias("ts"),
                     (pl.col("close").cast(pl.Float64) * pl.col("volume").cast(pl.Float64)).alias("tv"))
        acc = x if acc is None else pl.concat([acc, x])
        acc = acc.group_by("ts").agg(pl.col("tv").sum())
    return to_days(minute_frame(acc), "tv")


def bp(a, b):
    return None if a is None or b is None or a != a or b != b or a <= 0 else (b / a - 1) * 1e4


def nxt_map(dates):
    return {d: dates[i + 1] for i, d in enumerate(dates[:-1])}


def base_rows(idx):
    """One row per day: r_am 09:20 -> 12:30, r_pm 12:31 -> 15:15, r_day previous 15:15 -> 15:15, r_next_sess next 09:20 -> 15:15."""
    dates = sorted(idx)
    nx = nxt_map(dates)
    rows = []
    for i, d in enumerate(dates):
        c = idx[d]
        prev = idx[dates[i - 1]][M1515] if i else None
        n = idx.get(nx.get(d))
        rows.append({"date": d, "r_am": bp(c[M920], c[M1230]), "r_pm": bp(c[M1230 + 1], c[M1515]),
                     "r_day": bp(prev, c[M1515]), "r_open": bp(c[0], c[M1515]),
                     "r_next_sess": bp(n[M920], n[M1515]) if n is not None else None})
    return rows


# ---------------------------------------------------------------- family 1: volume-conditioned reversal
def volume_rows(rows, tv):
    hist_am, hist_day = [], []
    out = []
    for r in rows:
        t = tv.get(r["date"])
        if t is None or np.isnan(t[:M1515]).mean() > 0.1:
            continue
        am, day = float(np.nansum(t[:M1230])), float(np.nansum(t[:M1515]))
        if am <= 0 or day <= 0:
            continue
        la, ld = math.log(am), math.log(day)
        v_am = la - sum(hist_am[-N_ABN:]) / N_ABN if len(hist_am) >= N_ABN else None
        v_day = ld - sum(hist_day[-N_ABN:]) / N_ABN if len(hist_day) >= N_ABN else None
        hist_am.append(la)
        hist_day.append(ld)
        out.append(dict(r, v_am=v_am, v_day=v_day))
    return out


def volume_gate(rows, v, move, tgt, bar):
    """Tercile cuts of abnormal volume (in-sample). Arm rev_hi: high-volume days, trade against `move`;
    arm cont_lo: low-volume days, trade with `move`. Only days with |move| >= MOVE_MIN. The other-volume twin of each arm
    is reported as the control (a pass needs the arm to beat it too, else it is plain reversal or momentum)."""
    ins = sorted(r[v] for r in rows if r["date"] < SPLIT and r[v] is not None)
    if len(ins) < 150:
        return {"n_is": len(ins), "rev_hi": {"passed": False}, "cont_lo": {"passed": False}}
    lo, hi = ins[len(ins) // 3], ins[2 * len(ins) // 3]
    out = {"cuts": [lo, hi]}
    for arm, sel, sgn in (("rev_hi", lambda x: x >= hi, -1), ("cont_lo", lambda x: x <= lo, 1)):
        res = {}
        for half, hs in (("is", lambda d: d < SPLIT), ("oos", lambda d: d >= SPLIT)):
            ok = [r for r in rows if hs(r["date"]) and r[v] is not None and r[move] is not None and r[tgt] is not None
                  and abs(r[move]) >= MOVE_MIN]
            a = [sgn * math.copysign(1, r[move]) * r[tgt] for r in ok if sel(r[v])]
            ctl = [sgn * math.copysign(1, r[move]) * r[tgt] for r in ok if not sel(r[v])]
            res[half] = dict(arm=stats(a), control=stats(ctl))
        i, o = res["is"]["arm"], res["oos"]["arm"]
        ci = res["is"]["control"]
        res["passed"] = bool(i["mean"] is not None and o["mean"] is not None and i["mean"] >= bar and (i["t"] or 0) >= 2.5
                             and o["mean"] >= i["mean"] / 2 and ci["mean"] is not None and i["mean"] - ci["mean"] >= bar / 2)
        out[arm] = res
    return out


VOLUME_TESTS = [("v_am", "r_am", "r_pm", 8), ("v_day", "r_day", "r_next_sess", 25)]


# ---------------------------------------------------------------- family 2: VIX surprise
def vix_rows(rows, idx, vix):
    """s = VIX change minus beta x Nifty move, beta from the previous N_BETA sessions' full-window pairs; z by their residual SD."""
    out, pairs = [], []
    for r in rows:
        d = r["date"]
        v, c = vix.get(d), idx[d]
        if v is None:
            continue
        dv_am, dv_day = v[M1230] - v[M920], v[M1515] - v[M920]
        dn_am, dn_day = bp(c[M920], c[M1230]), bp(c[M920], c[M1515])
        row = dict(r, z_am=None, z_day=None, upup=None)
        if len(pairs) >= N_BETA and None not in (dn_am, dn_day) and not (dv_am != dv_am or dv_day != dv_day):
            xs, ys = np.array([p[0] for p in pairs[-N_BETA:]]), np.array([p[1] for p in pairs[-N_BETA:]])
            b = float(np.polyfit(xs, ys, 1)[0])
            sd = float(np.std(ys - b * xs, ddof=1))
            if sd > 0:
                row["z_am"] = (dv_am - b * dn_am) / sd
                row["z_day"] = (dv_day - b * dn_day) / sd
                row["upup"] = 1.0 if dn_day >= MOVE_MIN and dv_day > 0 else 0.0
        if dn_day is not None and dv_day == dv_day:
            pairs.append((dn_day, dv_day))
        out.append(row)
    return out


VIX_TESTS = [("z_am", "r_pm", 8), ("z_day", "r_next_sess", 25)]


def flag_gate(rows, flag, tgt, bar):
    """Mean target on flagged days vs unflagged days (direction picked in-sample)."""
    res = {}
    for half, hs in (("is", lambda d: d < SPLIT), ("oos", lambda d: d >= SPLIT)):
        a = [r[tgt] for r in rows if hs(r["date"]) and r[flag] == 1.0 and r[tgt] is not None]
        b = [r[tgt] for r in rows if hs(r["date"]) and r[flag] == 0.0 and r[tgt] is not None]
        res[half] = dict(flag=stats(a), rest=stats(b))
    i, o = res["is"]["flag"], res["oos"]["flag"]
    res["passed"] = bool(i["mean"] is not None and o["mean"] is not None and abs(i["mean"]) >= bar and abs(i["t"] or 0) >= 2.5
                         and i["mean"] * o["mean"] > 0 and abs(o["mean"]) >= abs(i["mean"]) / 2)
    return res


# ---------------------------------------------------------------- family 3: realised skewness
def moments(c, a, b):
    r = np.diff(np.log(c[a:b + 1]))
    r = r[~np.isnan(r)]
    if len(r) < 0.8 * (b - a):
        return None, None
    rv = float(np.sum(r ** 2))
    if rv <= 0:
        return None, None
    rsk = math.sqrt(len(r)) * float(np.sum(r ** 3)) / rv ** 1.5
    rsj = (float(np.sum(r[r > 0] ** 2)) - float(np.sum(r[r < 0] ** 2))) / rv
    return rsk, rsj


def skew_rows(rows, idx):
    out = []
    for r in rows:
        c = idx[r["date"]]
        sk_am, sj_am = moments(c, M920, M1230)
        sk_day, sj_day = moments(c, M920, M1515)
        out.append(dict(r, rsk_am=sk_am, rsj_am=sj_am, rsk_day=sk_day, rsj_day=sj_day))
    # Skewness moves with the window's own return, so each signal is also tested net of it: x_<sig> = sig - b * move,
    # b fitted on in-sample days only (fixed, no look-ahead). A pass on the raw signal alone is plain momentum/reversal.
    for sig, move in (("rsk_am", "r_am"), ("rsj_am", "r_am"), ("rsk_day", "r_open"), ("rsj_day", "r_open")):
        pts = [(q[move], q[sig]) for q in out if q["date"] < SPLIT and q[sig] is not None and q[move] is not None]
        b = float(np.polyfit([a for a, _ in pts], [y for _, y in pts], 1)[0]) if len(pts) > 50 else 0.0
        for q in out:
            q["x_" + sig] = q[sig] - b * q[move] if q[sig] is not None and q[move] is not None else None
    return out


SKEW_TESTS = [(p + s, t, b) for p in ("", "x_") for s, t, b in
              (("rsk_am", "r_pm", 8), ("rsj_am", "r_pm", 8), ("rsk_day", "r_next_sess", 25), ("rsj_day", "r_next_sess", 25))]


# ---------------------------------------------------------------- step 2: 1 lot ATM long option, intraday only
def plan_from(rows, which, study):
    """-> {name: {entry date: (dir, exit date)}, ...} with the entry/exit clock per name."""
    plans = {}
    for name, g in study[which].items():
        if which == "volume":
            v, move, tgt = name.split(" ")[0], name.split(" ")[1], name.split(" -> ")[1]
            lo, hi = g.get("cuts", [None, None])
            for arm in ("rev_hi", "cont_lo"):
                if not g.get(arm, {}).get("passed"):
                    continue
                p = {}
                for r in rows:
                    if r[v] is None or r[move] is None or abs(r[move]) < MOVE_MIN:
                        continue
                    if (arm == "rev_hi" and r[v] >= hi) or (arm == "cont_lo" and r[v] <= lo):
                        p[r["date"]] = (-1 if arm == "rev_hi" else 1) * math.copysign(1, r[move])
                plans[f"{name} {arm}"] = (p, tgt)
        elif g.get("passed") and not (which == "skew" and not name.startswith("x_")):  # raw skew pass = momentum, no trade
            sig, tgt = name.split(" -> ")
            p = {}
            if "cuts" in g:  # quintile signal; direction from the in-sample sign
                lo, hi = g["cuts"]
                sign = 1 if g["is"]["spread_bps"] > 0 else -1
                for r in rows:
                    if r[sig] is not None and (r[sig] >= hi or r[sig] <= lo):
                        p[r["date"]] = sign * (1 if r[sig] >= hi else -1)
            else:  # flag
                sign = 1 if g["is"]["flag"]["mean"] > 0 else -1
                p = {r["date"]: sign for r in rows if r[sig] == 1.0}
            plans[name] = (p, tgt)
    return plans


def step2(which, rows, study):
    days, f = lib.load()
    nx = nxt_map(sorted(days))
    out = {}
    for name, (p, tgt) in plan_from(rows, which, study).items():
        if tgt == "r_pm":
            plan, times = {d: (dr, d) for d, dr in p.items()}, ("12:31", "15:15")
        else:  # r_next_sess: signal at 15:15, trade the next session 09:20 -> 15:15
            plan, times = {nx[d]: (dr, nx[d]) for d, dr in p.items() if d in nx}, ("09:20", "15:15")
        for sl in (1000, 1500):
            nm = f"R10 {which} {name} sl{sl}"
            r = run(SignalBuy(plan, *times, sl), days, f)
            print(line(nm, r), flush=True)
            out[nm] = [[d, round(pnl, 1), round(mg)] for d, pnl, mg, _ in r["daily"]]
    p = os.path.join(ROOT, "results/hunt/round10_risk_sim.json")
    old = json.load(open(p)) if os.path.exists(p) else {}
    old.update(out)
    json.dump(old, open(p, "w"))


def main():
    idx = load_index()
    rows = base_rows(idx)
    tv, vix = load_turnover(arg("--stocks")), load_vix(arg("--vix-csv"))
    fam = {"volume": volume_rows(rows, tv) if tv else None, "vixsur": vix_rows(rows, idx, vix) if vix else None,
           "skew": skew_rows(rows, idx)}
    sp = os.path.join(ROOT, "results/hunt/round10_risk_study.json")
    if "--step2" in sys.argv:
        which = arg("--step2")
        step2(which, fam[which], json.load(open(sp)))
        return
    study = {}
    if fam["volume"]:
        study["volume"] = {f"{v} {m} -> {t}": volume_gate(fam["volume"], v, m, t, b) for v, m, t, b in VOLUME_TESTS}
    if fam["vixsur"]:
        study["vixsur"] = {f"{s} -> {t}": quintile_gate(fam["vixsur"], s, t, b) for s, t, b in VIX_TESTS}
        study["vixsur"]["upup -> r_next_sess"] = flag_gate(fam["vixsur"], "upup", "r_next_sess", 25)
    study["skew"] = {f"{s} -> {t}": quintile_gate(fam["skew"], s, t, b) for s, t, b in SKEW_TESTS}
    for k in ("volume", "vixsur", "skew"):
        if k not in study:
            print(k, "NOT RUN: data missing")
            study[k] = {}
            continue
        study[f"{k}_days"] = len(fam[k])
        for name, g in study[k].items():
            if k == "volume":
                for arm in ("rev_hi", "cont_lo"):
                    a = g[arm]
                    print(k, name, arm, "PASS" if a.get("passed") else "fail", {h: a.get(h) for h in ("is", "oos")})
            else:
                print(k, name, "PASS" if g.get("passed") else "fail", {h: g.get(h) for h in ("is", "oos")})
    os.makedirs(os.path.dirname(sp), exist_ok=True)
    json.dump(study, open(sp, "w"), indent=1)


if __name__ == "__main__":
    main()
