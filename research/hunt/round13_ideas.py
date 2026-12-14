#!/usr/bin/env python3
"""Round 13 index-level gates (research/hunt/specs/round13_*.md). Targets: q = ln(realised 09:20-15:15 / VIX-implied), r_day, r_cc (bps).

  python3 research/hunt/round13_ideas.py corr|narrow --stocks DIR --deb DIR
  python3 research/hunt/round13_ideas.py wiki --deb DIR
  python3 research/hunt/round13_ideas.py monthly --deb DIR
  python3 research/hunt/round13_ideas.py opt wiki_attention      (option stage for a signal that passed; needs results/hunt/raw/round8_spill.json)
Writes results/hunt/round13_<name>.json. Helpers (q_rows, periods, diff, nw_ols) come from round12_quant / round8_quant.
"""
import datetime as dt, json, math, os, sys, time, urllib.request
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from round12_quant import q_rows, periods, vix_days, SPLIT, M0920, M1515, straddle  # noqa: E402
from round8_quant import nw_ols, diff, P  # noqa: E402


def save(name, out):
    json.dump(out, open(P(f"results/hunt/round13_{name}.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k in ("gate", "days", "n_tests")}, indent=1))


def tercile_block(rs):
    top, bot = [r for r in rs if r["top"]], [r for r in rs if r["bot"]]
    o = {"days": len(rs), "q": diff([r["q"] for r in top], [r["q"] for r in bot])}
    for k in ("r_day", "r_cc"):
        o[k + "_bps"] = diff([r[k] * 1e4 for r in top], [r[k] * 1e4 for r in bot])
    x = [r for r in rs if r["lrv_prev"] is not None]
    if len(x) > 60:
        b, t = nw_ols([r["q"] for r in x], [[r["sig"], r["lv"], r["lrv_prev"], r["agap"]] for r in x])
        o["q_nw"] = {"beta": round(float(b[1]), 4), "t_nw": round(float(t[1]), 2)}
    return o


def signal_gate(name, rows, extra=None):
    """rows carry sig; terciles from IS rows; gate on q (0.06 / t 2.5 / NW 2.5 / same sign both halves and OOS) and on r_day, r_cc (15 bps, t 2.5)."""
    lo = rows[0]["date"]
    is_sig = sorted(r["sig"] for r in rows if r["date"] < SPLIT)
    c1, c2 = is_sig[len(is_sig) // 3], is_sig[2 * len(is_sig) // 3]
    for r in rows:
        r["top"], r["bot"] = r["sig"] >= c2, r["sig"] <= c1
    res = periods(rows, tercile_block, lo_is=lo)
    gate = {}
    for tgt, th in (("q", 0.06), ("r_day_bps", 15), ("r_cc_bps", 15)):
        g = lambda p: res[p].get(tgt, {})  # noqa: E731
        s = 1 if (g("is").get("diff") or 0) > 0 else -1
        ok = s * (g("is").get("diff") or 0) >= th and s * (g("is").get("t") or 0) >= 2.5 and all(
            s * (g(p).get("diff") or 0) > 0 for p in ("is_first_half", "is_second_half", "oos"))
        if tgt == "q":
            ok = ok and s * (res["is"].get("q_nw", {}).get("t_nw") or 0) >= 2.5
        gate[tgt] = bool(ok)
    out = {"days": len(rows), "first": lo, "cuts": [c1, c2], "periods": res, "gate": gate | {"pass": any(gate.values())}} | (extra or {})
    save(name, out)
    if out["gate"]["pass"]:
        json.dump({"sign": 1 if (res["is"]["q"]["diff"] or 0) > 0 else -1, "dates": [r["date"] for r in rows if r["top"]]}, open(P(f"results/hunt/raw/round13_signals_{name}.json"), "w"))


def attach(rows, sig):
    out = [r | {"sig": sig[r["date"]]} for r in rows if r["date"] in sig and sig[r["date"]] is not None and np.isfinite(sig[r["date"]])]
    return out


# ------------------------------------------------------------------ stock matrices
def load_stocks(folder):
    """-> dates, A[stock, day, 75] of 5-minute closes (m = 5j + 4), NaN where missing."""
    import polars as pl
    per, alld = {}, set()
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith("_1min.csv"):
            continue
        x = pl.read_csv(os.path.join(folder, fn), infer_schema_length=10000, columns=["timestamp", "close"])
        t = x["timestamp"].cast(pl.Utf8)
        x = pl.DataFrame({"d": t.str.slice(0, 10).str.replace_all("-", "").cast(pl.Int64),
                          "m": t.str.slice(11, 2).cast(pl.Int32) * 60 + t.str.slice(14, 2).cast(pl.Int32) - 555,
                          "c": x["close"].cast(pl.Float64)})
        x = x.filter(pl.col("m").is_between(0, 374) & (pl.col("m") % 5 == 4))
        per[fn] = x
        alld |= set(x["d"].unique().to_list())
    dates = sorted(alld)
    di = {d: i for i, d in enumerate(dates)}
    A = np.full((len(per), len(dates), 75), np.nan)
    for s, x in enumerate(per.values()):
        for d, m, c in x.iter_rows():
            A[s, di[d], m // 5] = c
    return dates, A


def cmd_corr(folder, deb):
    dates, A = load_stocks(folder)
    r = np.diff(np.log(A), axis=2)                            # [S, D, 74]
    ok = np.sum(~np.isnan(r), axis=2) >= 70
    r = np.where(ok[:, :, None], r, np.nan)
    rho = np.full(len(dates), np.nan)
    for i in range(len(dates)):
        v = ok[:, i]
        if v.sum() < 40:
            continue
        x = np.nan_to_num(r[v, i, :])
        n = x.shape[0]
        s2 = (x ** 2).sum(axis=1)
        vp = (x.mean(axis=0) ** 2).sum()
        den = np.sqrt(s2).sum() ** 2 - s2.sum()
        rho[i] = (n * n * vp - s2.sum()) / den
    sig = {}
    for i in range(65, len(dates)):
        a, b = rho[i - 5:i], rho[i - 65:i - 5]
        if np.isnan(a).sum() <= 1 and np.isnan(b).sum() <= 10:
            sig[dates[i]] = (np.nanmean(a) - np.nanmean(b)) / (np.nanstd(b) + 1e-9)
    rows = attach(q_rows(deb), sig)
    signal_gate("realised_correlation", rows, {"mean_rho": round(float(np.nanmean(rho)), 3), "rho_days": int(np.sum(~np.isnan(rho)))})


def cmd_narrow(folder, deb):
    import polars as pl
    dates, A = load_stocks(folder)
    last = A[:, :, 74]
    r = np.diff(np.log(last), axis=1)                          # [S, D-1] close-to-close, return into day i+1
    r = np.where(np.abs(r) > 0.25, np.nan, r)
    ew = np.nanmean(r, axis=0)
    idx = pl.read_parquet(P("data/r13/idx_daily.parquet")).sort("d")
    ic = dict(zip(idx["d"].to_list(), idx["c"].to_list()))
    sig = {}
    for i in range(11, len(dates)):                            # sessions i-10 .. i-1 as returns ending on those closes
        seg = []
        for j in range(i - 10, i):                            # return into session j
            dj, dp = dates[j], dates[j - 1]
            if dj in ic and dp in ic and not np.isnan(ew[j - 1]):
                seg.append(ew[j - 1] - math.log(ic[dj] / ic[dp]))
        if len(seg) == 10:
            sig[dates[i]] = sum(seg)
    signal_gate("narrow_leadership", attach(q_rows(deb), sig))


# ------------------------------------------------------------------ wikipedia attention
def wiki_views(page, d0="20150801", d1="20261213"):
    cache = P(f"data/hunt/wiki_{page}.json")
    if os.path.exists(cache):
        return json.load(open(cache))
    url = f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{page}/daily/{d0}/{d1}"
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-script/1.0"})
            items = json.load(urllib.request.urlopen(req, timeout=60))["items"]
            out = {it["timestamp"][:8]: it["views"] for it in items}
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            json.dump(out, open(cache, "w"))
            time.sleep(3)
            return out
        except Exception as e:
            print("wiki retry", page, e)
            time.sleep(10 * (attempt + 1))
    raise SystemExit(f"could not fetch {page}")


def cmd_wiki(deb):
    pages = [wiki_views("NIFTY_50"), wiki_views("BSE_SENSEX")]
    rows = q_rows(deb)
    sig = {}
    for r in rows:
        d = dt.date(r["date"] // 10000, r["date"] // 100 % 100, r["date"] % 100)
        prev = d - dt.timedelta(days=1)
        ab = []
        for pv in pages:
            v = pv.get(prev.strftime("%Y%m%d"))
            base = [pv.get((prev - dt.timedelta(weeks=k)).strftime("%Y%m%d")) for k in range(1, 9)]
            base = [b for b in base if b]
            if v and len(base) >= 6:
                ab.append(math.log(v) - np.mean(np.log(base)))
        if len(ab) == len(pages):
            sig[r["date"]] = float(np.mean(ab))
    signal_gate("wiki_attention", attach(rows, sig), {"pages": ["NIFTY_50", "BSE_SENSEX"]})


# ------------------------------------------------------------------ monthly expiry
def cmd_monthly(deb):
    sys.path.insert(0, P("research/sim"))
    import store
    days = store.load()
    expiries = sorted({e for d in days.values() for e in d["chains"]})
    last_of_month = {}
    for e in expiries:
        last_of_month[e // 100] = max(last_of_month.get(e // 100, 0), e)
    q = {r["date"]: r for r in q_rows(deb)}
    rows = []
    for d in sorted(days):
        day = days[d]
        if d < 20211101 or min(day["chains"]) != d or d not in q:
            continue
        sp, ch = day["spot"], day["chains"][d]
        if np.isnan(sp[4, 3]):
            continue
        s = straddle(ch, int(round(float(sp[4, 3]) / 50) * 50))
        if s is None or np.isnan(s[359]):
            continue
        rows.append(q[d] | {"monthly": d == last_of_month.get(d // 100), "sell_bps": (s[M0920] - s[359]) / float(sp[4, 3]) * 1e4})
    halves = lambda lo, hi: [r for r in rows if lo <= r["date"] < hi]  # noqa: E731

    def blk(rs):
        a, b = [r for r in rs if r["monthly"]], [r for r in rs if not r["monthly"]]
        return {"days": len(rs), "monthly_days": len(a), "q": diff([r["q"] for r in a], [r["q"] for r in b]),
                "sell_straddle_bps": diff([r["sell_bps"] for r in a], [r["sell_bps"] for r in b]),
                "monthly_sell_bps_mean": round(float(np.mean([r["sell_bps"] for r in a])), 2) if a else None}
    res = {"is": blk(halves(0, SPLIT)), "is_first_half": blk(halves(0, 20230701)), "is_second_half": blk(halves(20230701, SPLIT)), "oos": blk(halves(SPLIT, 99999999))}
    gq = lambda p: res[p]["q"]  # noqa: E731
    gs = lambda p: res[p]["sell_straddle_bps"]  # noqa: E731
    sq = 1 if (gq("is").get("diff") or 0) > 0 else -1
    ss = 1 if (gs("is").get("diff") or 0) > 0 else -1
    gate = {"q": bool(sq * (gq("is").get("diff") or 0) >= 0.10 and sq * (gq("is").get("t") or 0) >= 2.5 and all(sq * (gq(p).get("diff") or 0) > 0 for p in ("is_first_half", "is_second_half", "oos"))),
            "straddle": bool(ss * (gs("is").get("diff") or 0) >= 4 and ss * (gs("is").get("t") or 0) >= 2 and all(ss * (gs(p).get("diff") or 0) > 0 for p in ("is_first_half", "is_second_half", "oos")))}
    save("monthly_expiry", {"days": len(rows), "periods": res, "gate": gate | {"pass": any(gate.values())}})


def cmd_opt(name):
    """Round-8 engine cells (09:20 -> 15:15) filtered to the top tercile days: long straddle if the signal raises q, iron fly sell if it lowers it."""
    from round7_quant import halves, spa_is
    from round8_quant import raw_daily
    sig = json.load(open(P(f"results/hunt/raw/round13_signals_{name}.json")))
    dset, series = set(sig["dates"]), {}
    for nm, base in raw_daily(P("results/hunt/raw/round8_spill.json")).items():
        if ("straddle" in nm) != (sig["sign"] > 0):
            continue
        for td, g in (("all", lambda t: True), ("tdte0", lambda t: t == 0), ("tdte1-4", lambda t: t != 0)):
            series[f"{nm} top-tercile {td}"] = [r[:3] if r[0] in dset and g(r[3]) else [r[0], 0.0, 0] for r in base]
        series[f"{nm} unconditional"] = [r[:3] for r in base]
    out = {"spa_is": spa_is({k: v for k, v in series.items() if "unconditional" not in k}), "cells": {k: halves(v) for k, v in series.items()}}
    json.dump(out, open(P(f"results/hunt/round13_{name}_options.json"), "w"), indent=1)
    print(json.dumps(out["spa_is"]))


if __name__ == "__main__":
    a = sys.argv
    arg = lambda k: a[a.index(k) + 1] if k in a else None  # noqa: E731
    cmd = a[1] if len(a) > 1 else ""
    if cmd == "corr":
        cmd_corr(arg("--stocks"), arg("--deb"))
    elif cmd == "narrow":
        cmd_narrow(arg("--stocks"), arg("--deb"))
    elif cmd == "wiki":
        cmd_wiki(arg("--deb"))
    elif cmd == "opt":
        cmd_opt(a[2])
    elif cmd == "monthly":
        cmd_monthly(arg("--deb"))
    else:
        sys.exit(__doc__)
