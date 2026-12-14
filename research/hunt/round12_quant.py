#!/usr/bin/env python3
"""Round 12 quant specs (research/hunt/specs/round12_straddle_vwap.md, round12_heavyweight_gap.md, round12_lunar_calendar.md).

Subcommands (repo root):
  vwap [--partb]                      straddle-chart average-line entries. Part A: gross points on mid closes vs a matched-minute
                                      control (needs data/sim from research/sim/store.py). Part B (sim engine with costs) runs when
                                      Part A passes, or with --partb -> results/hunt/round12_straddle_vwap.json
  hwgap --stocks DIR [--deb DIR]      heavyweight-stock residual gap at 09:20 -> realised over VIX-implied rest of day
                                      -> results/hunt/round12_heavyweight_gap.json
  lunar [--deb DIR]                   new-moon (Amavasya) and Ramadan sessions -> direction and realised/implied
                                      -> results/hunt/round12_lunar_calendar.json (needs `pip install hijridate`)
  opt hwgap|lunar                     option stage: filters the round 8 / round 10 engine cells by the saved signal dates
                                      (results/hunt/raw/round8_spill.json, round10_dir.json) -> results/hunt/round12_<name>_options.json
--deb: the clean debashis folder holding "INDIA VIX_minute.csv" (VIX 2015-2021); the Upstox VIX file covers 2022 on.
"""
import bisect, datetime as dt, json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.join(HERE, "..", "sim"), os.path.join(HERE, "..", "r13"), os.path.join(HERE, "..", "r15")):
    sys.path.insert(0, p)
from round8_quant import minutes, at, rv, nw_ols, diff, tt, P  # noqa: E402

SPLIT, HALF, M0920, M1515 = 20250101, 20210101, 4, 359
LOT = 65


def periods(rows, fn, lo_is=0):
    return {nm: fn([r for r in rows if lo <= r["date"] < hi]) for nm, lo, hi in
            (("is", lo_is, SPLIT), ("is_first_half", lo_is, HALF if lo_is < HALF else 20230101),
             ("is_second_half", HALF if lo_is < HALF else 20230101, SPLIT), ("oos", SPLIT, 99999999))}


def save(name, out, signals=None):
    os.makedirs(P("results/hunt/raw"), exist_ok=True)
    json.dump(out, open(P(f"results/hunt/round12_{name}.json"), "w"), indent=1)
    if signals is not None:
        json.dump(signals, open(P(f"results/hunt/raw/round12_signals_{name}.json"), "w"))
    print(json.dumps(out, indent=1)[:6000])


def vix_days(deb=None):
    vix = minutes(P("data/upstox/index/VIX_1min.parquet"))
    if deb:
        old = minutes(os.path.join(deb, "INDIA VIX_minute.csv"))
        vix = {d: v for d, v in old.items() if d < min(vix)} | vix
    return vix


def q_rows(deb=None):
    """Per session: r_gap, r_day (09:20->15:15), r_cc, q = ln(realised 09:20-15:15 / VIX-implied), ln VIX, ln yesterday's realised."""
    from round10_quant import sessions
    vix, out, prev_lrv = vix_days(deb), [], None
    for r in sessions():
        v0, rd = (at(vix[r["date"]], M0920) if r["date"] in vix else None), rv(r["bars"], M0920, M1515)
        if not v0 or not rd:
            prev_lrv = None
            continue
        implied = v0 / 100 * math.sqrt((M1515 - M0920) / (375 * 252))
        out.append({"date": r["date"], "r_gap": r["r_gap"], "r_day": r["r_day"], "r_cc": r["r_cc"], "q": math.log(rd / implied),
                    "lv": math.log(v0), "lrv_prev": prev_lrv, "agap": abs(r["r_gap"]) * 1e4, "wd": dt.date(r["date"] // 10000, r["date"] // 100 % 100, r["date"] % 100).weekday()})
        prev_lrv = math.log(rd)
    return out


def q_block(rs, flag):
    """Event minus other sessions for q and the returns; NW regression of q on the flag with level controls."""
    if len(rs) < 60:
        return {"days": len(rs)}
    a = [r for r in rs if r[flag]]
    b = [r for r in rs if not r[flag]]
    o = {"days": len(rs), "event_days": len(a), "q": diff([r["q"] for r in a], [r["q"] for r in b])}
    for k in ("r_day", "r_cc", "r_gap"):
        o[k + "_bps"] = diff([r[k] * 1e4 for r in a], [r[k] * 1e4 for r in b])
    x = [r for r in rs if r["lrv_prev"] is not None]
    if sum(r[flag] for r in x) >= 10:
        bq, tq = nw_ols([r["q"] for r in x], [[float(r[flag]), r["lv"], r["lrv_prev"], r["agap"]] for r in x])
        o["q_nw"] = {"beta": round(float(bq[1]), 4), "t_nw": round(float(tq[1]), 2)}
    return o


# ================================================================ 1. straddle-chart average line (premium-path entry)
def straddle(ch, k):
    """CE+PE close at strike k, forward filled; None if either leg never prints."""
    ks = ch["strikes"]
    i = np.searchsorted(ks, k)
    if i >= len(ks) or ks[i] != k:
        return None
    s = ch["c"][0, i].astype(float) + ch["c"][1, i].astype(float)
    for j in range(1, 375):
        if np.isnan(s[j]):
            s[j] = s[j - 1]
    return s if not np.isnan(s[M0920]) else None


def slip(p):
    return max(0.005 * p, 0.10)


def tdte_map(dates, d, e):
    return max(bisect.bisect_right(dates, e) - bisect.bisect_left(dates, d) - 1, 0)


def vwap_signals(day, dates, d, first=19, last=314, max_trades=3):
    """Trades on the 09:20-ATM straddle of the nearest expiry. Line = running mean of 1-min closes from 09:15 (TWAP).
    5-minute closes at m = 5j+4. Sell: first close below the line after a close at or above it; exit at a close above the line or
    15:15. Buy arm: mirror. Returns (K, expiry, series, [(arm, m_in, m_out)])."""
    es = sorted(e for e in day["chains"] if e >= d)
    if not es:
        return None
    e = es[0]
    sp = day["spot"][M0920, 3]
    if np.isnan(sp):
        return None
    k = int(round(float(sp) / 50) * 50)
    s = straddle(day["chains"][e], k)
    if s is None:
        return None
    line = np.cumsum(s) / np.arange(1, 376)
    out = []
    for arm in ("sell", "buy"):
        above_prev, open_m, n = None, None, 0
        for m in range(4, M1515 + 1, 5):
            above = s[m] >= line[m]
            if open_m is not None:
                if (arm == "sell" and above) or (arm == "buy" and not above) or m == M1515:
                    out.append((arm, open_m, m))
                    open_m = None
            elif above_prev is not None and first <= m <= last and n < max_trades:
                if (arm == "sell" and above_prev and not above) or (arm == "buy" and not above_prev and above):
                    open_m, n = m, n + 1
            above_prev = above
        if open_m is not None:
            out.append((arm, open_m, M1515))
    return k, e, s, out


def vwap_parta(days):
    dates = sorted(days)
    trades, cache = [], {}
    by_t = {}
    for d in dates:
        r = vwap_signals(days[d], dates, d)
        if r is None:
            continue
        k, e, s, tr = r
        t = min(tdte_map(dates, d, e), 4)
        cache[d] = (days[d], e, t)
        by_t.setdefault(t, []).append(d)
        for arm, mi, mo in tr:
            ce = days[d]["chains"][e]["c"][0, np.searchsorted(days[d]["chains"][e]["strikes"], k), mi]
            fr = 2 * (slip(float(ce)) + slip(float(s[mi] - ce))) + 4 * 20 / LOT if not np.isnan(ce) else 2 * 2 * slip(s[mi] / 2) + 80 / LOT
            g = (s[mi] - s[mo]) if arm == "sell" else (s[mo] - s[mi])
            trades.append({"date": d, "arm": arm, "m_in": mi, "m_out": mo, "tdte": t, "entry": round(float(s[mi]), 2), "gross": float(g), "fr": fr})
    # matched-minute control: the same arm on every other day with the same tdte bucket, ATM straddle at m_in held to m_out
    sc = {}

    def ctrl_path(d2, mi):
        key = (d2, mi)
        if key not in sc:
            day, e, _ = cache[d2]
            sp = day["spot"][mi, 3]
            sc[key] = None if np.isnan(sp) else straddle(day["chains"][e], int(round(float(sp) / 50) * 50))
        return sc[key]

    for tr in trades:
        vals = []
        for d2 in by_t[tr["tdte"]]:
            if d2 == tr["date"] or (d2 < SPLIT) != (tr["date"] < SPLIT):
                continue
            s2 = ctrl_path(d2, tr["m_in"])
            if s2 is not None:
                vals.append((s2[tr["m_in"]] - s2[tr["m_out"]]) * (1 if tr["arm"] == "sell" else -1))
        tr["control"] = float(np.mean(vals)) if vals else float("nan")
    return trades


def vwap_summary(trades):
    out = {}
    for arm in ("sell", "buy"):
        for td in ("all", "tdte0", "tdte1-4"):
            sel = [t for t in trades if t["arm"] == arm and (td == "all" or (td == "tdte0") == (t["tdte"] == 0))]
            cell = {}
            for nm, lo, hi in (("is", 0, SPLIT), ("is_2021_2022", 0, 20230101), ("is_2023_2024", 20230101, SPLIT), ("oos", SPLIT, 99999999)):
                x = [t for t in sel if lo <= t["date"] < hi and np.isfinite(t["control"])]
                cell[nm] = {"trades": len(x), "gross_pts": tt([t["gross"] for t in x]), "control_pts": tt([t["control"] for t in x]),
                            "excess_pts": tt([t["gross"] - t["control"] for t in x]), "net_pts": tt([t["gross"] - t["fr"] for t in x]),
                            "friction_pts": round(float(np.mean([t["fr"] for t in x])), 2) if x else None}
            out[f"{arm} {td}"] = cell
    return out


def vwap_gate(cell):
    i, o = cell["is"], cell["oos"]
    ok = lambda s, k: s[k]["mean"] is not None
    if not (ok(i, "excess_pts") and ok(o, "excess_pts") and ok(i, "net_pts") and ok(o, "net_pts")):
        return False
    halves = [cell[h]["excess_pts"]["mean"] or 0 for h in ("is_2021_2022", "is_2023_2024")]
    return bool(i["excess_pts"]["mean"] >= 2.0 and (i["excess_pts"]["t"] or 0) >= 2.5 and min(halves) > 0
                and o["excess_pts"]["mean"] >= 0.5 * i["excess_pts"]["mean"] and i["net_pts"]["mean"] > 0 and o["net_pts"]["mean"] > 0)


def vwap_partb(days, feats, arm, wing, sl):
    from engine import Strategy, run

    class VwapStrat(Strategy):
        name = f"R12 vwap {arm} w{wing} sl{sl}"

        def on_day(self, ctx):
            self.plan, self.stopped = None, False
            r = vwap_signals(ctx.day, sorted(days), ctx.date)
            if r:
                k, e, _, tr = r
                self.k, self.e = k, e
                self.ins = {mi for a, mi, _ in tr if a == arm}
                self.outs = {mo for a, _, mo in tr if a == arm}
                self.plan = True

        def on_minute(self, ctx, m):
            if not self.plan:
                return
            if ctx.legs:
                if ctx.open_pnl(m) <= -sl:
                    ctx.close_all(m, "SL")
                    self.stopped = True
                elif m in self.outs or m >= M1515:
                    ctx.close_all(m, "signal")
                return
            if self.stopped or m not in self.ins:
                return
            k, e = self.k, self.e
            legs = ([("CE", k, "B"), ("PE", k, "B")] if arm == "buy" else
                    [("CE", k + 50 * wing, "B"), ("PE", k - 50 * wing, "B"), ("CE", k, "S"), ("PE", k, "S")])
            for o, kk, sd in legs:
                if ctx.open(e, kk, o, sd, 1, m, "r12") is None:
                    ctx.close_all(m, "unfilled")
                    return

    s = VwapStrat()
    r = run(s, days, feats)
    return s.name, [[int(d), round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]


def cmd_vwap(force_b):
    import store, features
    days = store.load()
    trades = vwap_parta(days)
    summ = vwap_summary(trades)
    gates = {k: vwap_gate(v) for k, v in summ.items()}
    out = {"days": len(days), "cells": summ, "gate_a": gates, "gate": {"pass": any(gates.values())}}
    if force_b or any(gates.values()):
        from round7_quant import halves, spa_is
        feats = features.load()
        series = {}
        for arm in ("sell", "buy"):
            if not (force_b or any(v for k, v in gates.items() if k.startswith(arm))):
                continue
            for wing, sl in (((4, 1500), (4, 2000), (6, 1500), (6, 2000)) if arm == "sell" else ((0, 1000), (0, 1500))):
                nm, rows = vwap_partb(days, feats, arm, wing, sl)
                series[nm] = rows
                print(nm, halves(rows), flush=True)
        out["part_b"] = {"spa_is": spa_is(series), "cells": {k: halves(v) for k, v in series.items()}}
    json.dump([{k: v for k, v in t.items()} for t in trades], open(P("results/hunt/raw/round12_vwap_trades.json"), "w"))
    save("straddle_vwap", out)


# ================================================================ 2. heavyweight residual gap -> rest-of-day vol
HEAVY = ("HDFCBANK", "RELIANCE", "ICICIBANK", "INFY", "BHARTIARTL", "TCS", "LT", "ITC", "SBIN", "AXISBANK", "KOTAKBANK")


def stock_gaps(folder):
    """{d: {sym: ln(close at 09:20 / previous session's last close)}} for HEAVY; |gap| > 20 % dropped (splits, bonuses)."""
    import polars as pl
    out = {}
    for fn in sorted(os.listdir(folder)):
        sym = fn.split("-EQ")[0].split("_1min")[0]
        if not fn.endswith(".csv") or sym not in HEAVY:
            continue
        x = pl.read_csv(os.path.join(folder, fn), infer_schema_length=10000)
        cols = {c.lower(): c for c in x.columns}
        t = x[cols.get("timestamp") or cols.get("date") or cols.get("ts")].cast(pl.Utf8).str.slice(0, 16).str.replace("T", " ")
        x = pl.DataFrame({"t": t, "c": x[cols["close"]].cast(pl.Float64)}).with_columns(
            pl.col("t").str.slice(0, 10).str.replace_all("-", "").cast(pl.Int64).alias("d"),
            (pl.col("t").str.slice(11, 2).cast(pl.Int32) * 60 + pl.col("t").str.slice(14, 2).cast(pl.Int32) - 555).alias("m"))
        x = x.filter(pl.col("m").is_between(0, 374)).sort("t")
        g = x.group_by("d").agg(pl.col("c").filter(pl.col("m") <= M0920).last().alias("c9"), pl.col("c").last().alias("cl")).sort("d")
        prev = None
        for d, c9, cl in g.iter_rows():
            if prev and c9 and prev > 0:
                r = math.log(c9 / prev)
                if abs(r) < 0.20:
                    out.setdefault(int(d), {})[sym] = r
            prev = cl
    return out


def cmd_hwgap(folder, deb):
    from round10_quant import sessions
    gaps = stock_gaps(folder)
    idx9 = {r["date"]: r["r_gap"] + math.log(at(r["bars"], M0920) / r["o"]) for r in sessions()}   # ln(09:20 close / prev close)
    rows = [r for r in q_rows(deb) if r["date"] in gaps and len(gaps[r["date"]]) >= 8 and r["date"] in idx9]
    for r in rows:
        res = [abs(g - idx9[r["date"]]) for g in gaps[r["date"]].values()]
        r["s_max"] = max(res)
        for th in (0.025, 0.04):
            r[f"ev{int(th * 1000)}"] = r["s_max"] >= th
    out = {"days": len(rows), "first": rows[0]["date"] if rows else None, "last": rows[-1]["date"] if rows else None}
    for flag in ("ev25", "ev40"):
        out[flag] = periods(rows, lambda rs: q_block(rs, flag), lo_is=rows[0]["date"] if rows else 0)
    g = lambda f, p: out[f][p].get("q", {})
    gate = {}
    for f in ("ev25", "ev40"):
        s = 1 if (g(f, "is").get("diff") or 0) > 0 else -1
        gate[f] = bool(s * (g(f, "is").get("diff") or 0) >= 0.10 and s * (g(f, "is").get("t") or 0) >= 2.5
                       and s * (out[f]["is"].get("q_nw", {}).get("t_nw") or 0) >= 2.5
                       and all(s * (g(f, p).get("diff") or 0) > 0 for p in ("is_first_half", "is_second_half", "oos")))
    out["gate"] = gate | {"pass": any(gate.values())}
    best = max(("ev25", "ev40"), key=lambda f: abs(g(f, "is").get("t") or 0))
    sign = 1 if (g(best, "is").get("diff") or 0) > 0 else -1
    save("heavyweight_gap", out, {"kind": "vol", "sign": sign, "dates": [r["date"] for r in rows if r[best]], "flag": best})


# ================================================================ 3. new moon (Amavasya) and Ramadan
def new_moons_ist(y0, y1):
    """IST instants of astronomical new moons (Meeus, Astronomical Algorithms ch. 49, main terms). Checked against Drik Panchang's
    2025 Amavasya tithi end times: within 3 minutes for all 12."""
    out = []
    k0 = math.floor((y0 - 2000) * 12.3685) - 1
    for k in range(k0, k0 + int((y1 - y0 + 1) * 12.37) + 3):
        T = k / 1236.85
        jde = 2451550.09766 + 29.530588861 * k + 0.00015437 * T * T
        E = 1 - 0.002516 * T
        M = math.radians(2.5534 + 29.10535670 * k)
        Mp = math.radians(201.5643 + 385.81693528 * k + 0.0107582 * T * T)
        F = math.radians(160.7108 + 390.67050284 * k - 0.0016118 * T * T)
        Om = math.radians(124.7746 - 1.56375588 * k)
        jde += (-0.40720 * math.sin(Mp) + 0.17241 * E * math.sin(M) + 0.01608 * math.sin(2 * Mp) + 0.01039 * math.sin(2 * F)
                + 0.00739 * E * math.sin(Mp - M) - 0.00514 * E * math.sin(Mp + M) + 0.00208 * E * E * math.sin(2 * M)
                - 0.00111 * math.sin(Mp - 2 * F) - 0.00057 * math.sin(Mp + 2 * F) + 0.00056 * E * math.sin(2 * Mp + M)
                - 0.00042 * math.sin(3 * Mp) + 0.00042 * E * math.sin(M + 2 * F) + 0.00038 * E * math.sin(M - 2 * F)
                - 0.00024 * E * math.sin(2 * Mp - M) - 0.00017 * math.sin(Om))
        t = dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=jde - 2451545.0, hours=5.5)  # TT ~ UTC (delta-T ~70 s ignored)
        if y0 <= t.year <= y1:
            out.append(t)
    return out


def amavasya_sessions(dates, tithi_hours=23.6):
    """Session dates whose 09:15-15:30 overlaps the Amavasya tithi by >= 60 minutes. The tithi ends at the new moon; its start is
    approximated as the end minus the mean tithi length (23.6 h; real tithis run about 19-26 h)."""
    out = set()
    for end in new_moons_ist(2014, 2027):
        start = end - dt.timedelta(hours=tithi_hours)
        for day in {start.date(), end.date()}:
            o = max(start, dt.datetime.combine(day, dt.time(9, 15)))
            c = min(end, dt.datetime.combine(day, dt.time(15, 30)))
            if (c - o).total_seconds() >= 3600:
                out.add(int(day.strftime("%Y%m%d")))
    return out & set(dates)


def ramadan(d):
    from hijridate import Gregorian
    return Gregorian(d // 10000, d // 100 % 100, d % 100).to_hijri().month == 9


def cmd_lunar(deb):
    rows = q_rows(deb)
    nm = amavasya_sessions([r["date"] for r in rows])
    for r in rows:
        r["amavasya"] = r["date"] in nm
        r["amavasya_fri"] = r["amavasya"] and r["wd"] == 4
        r["ramadan"] = ramadan(r["date"])
        r["ramadan_first10"] = r["ramadan"] and not ramadan(int((dt.date(r["date"] // 10000, r["date"] // 100 % 100, r["date"] % 100) - dt.timedelta(days=10)).strftime("%Y%m%d")))
    out = {"days": len(rows), "new_moons_on_sessions": sum(r["amavasya"] for r in rows)}
    flags = ("amavasya", "amavasya_fri", "ramadan", "ramadan_first10")
    for f in flags:
        out[f] = periods(rows, lambda rs, f=f: q_block(rs, f))
    gate = {}
    for f in flags:
        b = out[f]
        for k, bar in (("r_day_bps", 15.0), ("r_cc_bps", 15.0)):
            s = 1 if (b["is"].get(k, {}).get("diff") or 0) > 0 else -1
            gate[f"{f} {k}"] = bool(s * (b["is"].get(k, {}).get("diff") or 0) >= bar and s * (b["is"].get(k, {}).get("t") or 0) >= 2.5
                                    and all(s * (b[p].get(k, {}).get("diff") or 0) > 0 for p in ("is_first_half", "is_second_half", "oos")))
        s = 1 if (b["is"].get("q", {}).get("diff") or 0) > 0 else -1
        gate[f"{f} q"] = bool(s * (b["is"].get("q", {}).get("diff") or 0) >= 0.10 and s * (b["is"].get("q", {}).get("t") or 0) >= 2.5
                              and s * (b["is"].get("q_nw", {}).get("t_nw") or 0) >= 2.5
                              and all(s * (b[p].get("q", {}).get("diff") or 0) > 0 for p in ("is_first_half", "is_second_half", "oos")))
    out["gate"] = gate | {"pass": any(gate.values())}
    sig = {}
    for key, ok in gate.items():
        if ok:
            f, k = key.split(" ")
            s = 1 if (out[f]["is"].get(k, {}).get("diff") or 0) > 0 else -1
            sig[key] = {"kind": "vol" if k == "q" else "dir", "sign": s, "dates": [r["date"] for r in rows if r[f]]}
    save("lunar_calendar", out, sig)


# ================================================================ option stage (engine cells filtered by signal dates)
def cmd_opt(name):
    from round7_quant import halves, spa_is
    from round8_quant import raw_daily
    fn = {"hwgap": "heavyweight_gap", "lunar": "lunar_calendar"}[name]
    sig = json.load(open(P(f"results/hunt/raw/round12_signals_{fn}.json")))
    sigs = [sig] if "kind" in sig else list(sig.values())
    if not sigs:
        sys.exit("no signal passed its gate; nothing to run")
    series = {}
    for s in sigs:
        dset, tag = set(s["dates"]), s.get("flag", "")
        if s["kind"] == "vol":   # +1 = more realised than implied -> long straddle cells; -1 -> short fly cells
            for nm, base in raw_daily(P("results/hunt/raw/round8_spill.json")).items():
                if ("straddle" in nm) != (s["sign"] > 0):
                    continue
                for td, g in (("all", lambda t: True), ("tdte0", lambda t: t == 0), ("tdte1-4", lambda t: t != 0)):
                    series[f"{nm} {tag} {td}"] = [r[:3] if r[0] in dset and g(r[3]) else [r[0], 0.0, 0] for r in base]
                series[f"{nm} unconditional"] = [r[:3] for r in base]
        else:                    # direction: bull twin if sign > 0 else bear twin
            want = "bull" if s["sign"] > 0 else "bear"
            for nm, base in raw_daily(P("results/hunt/raw/round10_dir.json")).items():
                if nm.startswith(f"R10 {want}"):
                    series[f"{nm} {tag}"] = [r[:3] if r[0] in dset else [r[0], 0.0, 0] for r in base]
    out = {"spa_is": spa_is({k: v for k, v in series.items() if "unconditional" not in k}), "cells": {k: halves(v) for k, v in series.items()}}
    json.dump(out, open(P(f"results/hunt/round12_{fn}_options.json"), "w"), indent=1)
    print(json.dumps(out["spa_is"]))


if __name__ == "__main__":
    a = sys.argv[1:]
    arg = lambda f: a[a.index(f) + 1] if f in a else None
    if not a:
        sys.exit(__doc__)
    if a[0] == "vwap":
        cmd_vwap("--partb" in a)
    elif a[0] == "hwgap":
        if not arg("--stocks"):
            sys.exit("pass --stocks DIR (Nifty 50 stock 1-min CSVs, <SYM>-EQ_1min.csv)")
        cmd_hwgap(arg("--stocks"), arg("--deb"))
    elif a[0] == "lunar":
        cmd_lunar(arg("--deb"))
    elif a[0] == "opt":
        cmd_opt(a[1])
    else:
        sys.exit(__doc__)
