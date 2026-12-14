#!/usr/bin/env python3
"""Round 12 risk studies (research/hunt/specs/round12_vol_of_vol.md, round12_tail_price.md, round12_recentred_straddle.md).
NIFTY only, every trade intraday (09:20 -> 15:15).

vov:    India VIX's own volatility (sd of the last 20 daily log changes of VIX, residual on ln VIX) -> today's ratio of
        realised Nifty vol to the VIX-implied move (10 years, index only), then the gross short ATM straddle (chains).
tail:   price of the OTM wings (strikes ATM +/- one straddle price) over their price at the ATM straddle's own vol (a flat
        smile) at 09:20, against its own median of the last 20 sessions with the same days to expiry -> gross long strangle.
recent: long ATM straddle re-centred whenever spot is k points from its strike (a discrete gamma scalp), on the days
        after a US VIX rise (round8_us_vol_spill top quintile, cut frozen from round 8) and on all days.

  python3 research/hunt/round12_risk_study.py --vix-csv "<dir>/INDIA VIX_minute.csv"    Step 1 gates (vov, tail)
        -> results/hunt/round12_risk_study.json
  python3 research/hunt/round12_risk_study.py --vix-csv ... --step2 vov|tail              only for a passing family
  python3 research/hunt/round12_risk_study.py --recent                                   needs data/hunt/vixcls.csv
        (python3 research/hunt/round8_quant.py fetch-vix)  -> results/hunt/round12_risk_sim.json
Data: data/r13/idx_min.parquet, data/upstox/index/VIX_1min.parquet (+ the debashis CSV for 2015-21), data/sim store.
"""
import json, math, os, sys
import datetime as dt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
import lib  # noqa: E402
from lib import run, IDX, Strategy, LOT  # noqa: E402
from round10_risk_study import load_index, load_vix, arg  # noqa: E402
from round8_quant import read_fred  # noqa: E402

ROOT = os.path.join(HERE, "..", "..")
P = lambda *a: os.path.join(ROOT, *a)
SPLIT, H1_END, IS_MID = 20250101, 20210101, 20230701
M920, M1515 = IDX("09:20"), IDX("15:15")
CAP = 100000.0
U_CUT_Q5 = 0.0486  # round8_us_vol_spill IS q80 of the US VIX log change (frozen, results/hunt/round8_us_vol_spill.json)


# ---------------------------------------------------------------- small stats
def tt(x):
    x = np.asarray([v for v in x if v is not None and v == v], float)
    if len(x) < 5:
        return {"n": int(len(x)), "mean": None, "t": None}
    sd = x.std(ddof=1)
    return {"n": int(len(x)), "mean": round(float(x.mean()), 5), "t": round(float(x.mean() / sd * math.sqrt(len(x))), 2) if sd else None}


def welch(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 5 or len(b) < 5:
        return {"diff": None, "t": None}
    d = a.mean() - b.mean()
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return {"diff": round(float(d), 5), "t": round(float(d / se), 2) if se else None}


def terciles(rows, sig, lo=0, hi=SPLIT):
    v = sorted(r[sig] for r in rows if lo <= r["date"] < hi and r[sig] is not None)
    return [float(np.quantile(v, 1 / 3)), float(np.quantile(v, 2 / 3))] if len(v) > 30 else None


def split_cmp(rows, sig, tgt, cuts, lo, hi):
    sel = [r for r in rows if lo <= r["date"] < hi and r[sig] is not None and r[tgt] is not None]
    top = [r[tgt] for r in sel if r[sig] >= cuts[1]]
    bot = [r[tgt] for r in sel if r[sig] <= cuts[0]]
    return {"top": tt(top), "bottom": tt(bot), "all": tt([r[tgt] for r in sel]), "top_minus_bottom": welch(top, bot)}


PERIODS = (("is", 0, SPLIT), ("is_a", 0, H1_END), ("is_b", H1_END, SPLIT), ("oos", SPLIT, 99999999))
CHAIN_PERIODS = (("is", 0, SPLIT), ("is_a", 0, IS_MID), ("is_b", IS_MID, SPLIT), ("oos", SPLIT, 99999999))


# ---------------------------------------------------------------- chain helpers
def px(day, e, k, opt, m):
    ch = day["chains"].get(e)
    if ch is None:
        return None
    i = np.searchsorted(ch["strikes"], k)
    if i >= len(ch["strikes"]) or ch["strikes"][i] != k:
        return None
    v = float(ch["c"][0 if opt == "CE" else 1, i, m])
    return None if v != v or v <= 0 else v


def spot(day, m):
    v = float(day["spot"][m, 3])
    return None if v != v else v


def near(day, d, dates):
    es = [e for e in day["chains"] if e >= d]
    if not es:
        return None, None
    e = min(es)
    td = int(np.searchsorted(dates, e, side="right") - np.searchsorted(dates, d) - 1)
    return e, max(td, 0)


def bs(S, K, v, call):
    """Black-Scholes with r = 0 in total-vol form (v = sigma x sqrt(tau)); only sigma x sqrt(tau) matters, so tau needs no guess."""
    d1 = (math.log(S / K) + v * v / 2) / v
    n = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
    return S * n(d1) - K * n(d1 - v) if call else K * n(v - d1) - S * n(-d1)


def flat_wings(S, k, w, pi):
    """price of the K+w call and K-w put if every strike had the ATM straddle's own vol (bisection on total vol)."""
    lo, hi = 1e-4, 1.0
    for _ in range(60):
        v = (lo + hi) / 2
        lo, hi = (v, hi) if bs(S, k, v, True) + bs(S, k, v, False) < pi else (lo, v)
    v = (lo + hi) / 2
    return bs(S, k + w, v, True) + bs(S, k - w, v, False)


def straddle_at(day, e, k, m):
    c, p = px(day, e, k, "CE", m), px(day, e, k, "PE", m)
    return None if c is None or p is None else c + p


# ---------------------------------------------------------------- family 1: vol of vol
def vov_rows(idx, vix):
    days = sorted(d for d in idx if d in vix)
    closes = {d: vix[d][M1515] for d in days}
    rows = []
    for i, d in enumerate(days):
        if i < 21:
            continue
        ch = [math.log(closes[days[j]] / closes[days[j - 1]]) for j in range(i - 20, i)
              if closes[days[j]] == closes[days[j]] and closes[days[j - 1]] == closes[days[j - 1]] and closes[days[j - 1]] > 0]
        v0, c = vix[d][M920], idx[d]
        seg = c[M920:M1515 + 1]
        if len(ch) < 15 or v0 != v0 or v0 <= 0 or np.isnan(seg).sum() > 0.2 * len(seg):
            continue
        seg = seg[~np.isnan(seg)]
        r_day = float(np.sqrt(np.sum(np.diff(np.log(seg)) ** 2)))
        implied = v0 / 100 * math.sqrt((M1515 - M920) / (375 * 252))
        if r_day <= 0:
            continue
        rows.append({"date": d, "lvov": math.log(float(np.std(ch, ddof=1)) + 1e-9), "lv": math.log(v0), "q": math.log(r_day / implied)})
    ins = [r for r in rows if r["date"] < SPLIT]
    b = np.polyfit([r["lv"] for r in ins], [r["lvov"] for r in ins], 1)  # residual on the VIX level, fitted on IS only
    for r in rows:
        r["z"] = r["lvov"] - (b[0] * r["lv"] + b[1])
    return rows, [round(float(x), 4) for x in b]


def short_straddle_rows(store, dates, which):
    """gross short ATM straddle 09:20 -> 15:15 on the nearest expiry, bps of spot; tdte >= 1 (margin) unless which == 'all'."""
    out = {}
    for d in dates:
        day = store[d]
        e, td = near(day, d, dates)
        s0, s1 = spot(day, M920), spot(day, M1515)
        if e is None or s0 is None or s1 is None or (which == "tdte1-4" and td == 0):
            continue
        k = int(round(s0 / 50) * 50)
        a, b = straddle_at(day, e, k, M920), straddle_at(day, e, k, M1515)
        if a is not None and b is not None:
            out[d] = {"short_bps": (a - b) / s0 * 1e4, "tdte": td}
    return out


def vov_gate(rows, store):
    cuts = terciles(rows, "z")
    g1 = {nm: split_cmp(rows, "z", "q", cuts, lo, hi) for nm, lo, hi in PERIODS}
    d_is = g1["is"]["top_minus_bottom"]
    signs = [g1[k]["top_minus_bottom"]["diff"] for k in ("is", "is_a", "is_b", "oos")]
    pass1 = (d_is["diff"] is not None and abs(d_is["diff"]) >= 0.06 and abs(d_is["t"] or 0) >= 2.5
             and all(s is not None and np.sign(s) == np.sign(signs[0]) for s in signs))
    out = {"cuts_z": [round(c, 4) for c in cuts], "gate1_q": g1, "gate1_pass": bool(pass1)}
    if store is None:
        out["gate2"] = "NOT RUN: no chain store"
        return out
    # direction from IS: top tercile with lower q -> sell on top; higher q -> buy on top
    side = "sell_top" if (d_is["diff"] or 0) < 0 else "buy_top"
    ss = short_straddle_rows(store, np.array(sorted(store), dtype=np.int64), "tdte1-4")
    zr = {r["date"]: r["z"] for r in rows}
    sel = [{"date": d, "z": zr[d], "y": (v["short_bps"] if side == "sell_top" else -v["short_bps"])} for d, v in ss.items() if d in zr]
    g2 = {nm: split_cmp(sel, "z", "y", cuts, lo, hi) for nm, lo, hi in CHAIN_PERIODS}
    top_is, dif = g2["is"]["top"], g2["is"]["top_minus_bottom"]
    pass2 = (top_is["mean"] is not None and top_is["mean"] >= 4 and dif["diff"] is not None and dif["diff"] >= 4 and (dif["t"] or 0) >= 2
             and (g2["oos"]["top_minus_bottom"]["diff"] or -1) > 0 and (g2["is_a"]["top_minus_bottom"]["diff"] or -1) > 0
             and (g2["is_b"]["top_minus_bottom"]["diff"] or -1) > 0)
    out.update({"side": side, "gate2_gross_bps": g2, "gate2_pass": bool(pass2), "passed": bool(pass1 and pass2)})
    return out


# ---------------------------------------------------------------- family 2: tail price (wings vs body)
def tail_rows(store):
    dates = np.array(sorted(store), dtype=np.int64)
    rows, hist = [], {}
    for d in dates:
        d = int(d)
        day = store[d]
        e, td = near(day, d, dates)
        s0 = spot(day, M920)
        if e is None or s0 is None:
            continue
        k = int(round(s0 / 50) * 50)
        pi = straddle_at(day, e, k, M920)
        if pi is None or pi <= 0:
            continue
        w = max(50, int(round(pi / 50) * 50))
        c0, p0 = px(day, e, k + w, "CE", M920), px(day, e, k - w, "PE", M920)
        c1, p1 = px(day, e, k + w, "CE", M1515), px(day, e, k - w, "PE", M1515)
        if None in (c0, p0, c1, p1):
            continue
        flat = flat_wings(s0, k, w, pi)
        if flat <= 0.5:
            continue
        W, b = (c0 + p0) / flat, min(td, 4)  # market wings over flat-smile wings: > 1 = fat tails priced in
        h = hist.setdefault(b, [])
        z = W / float(np.median(h[-20:])) - 1 if len(h) >= 10 else None
        h.append(W)
        rows.append({"date": d, "tdte": td, "W": round(W, 4), "z": z, "w": w, "prem": c0 + p0,
                     "R": (c1 + p1 - c0 - p0) / (c0 + p0), "R_bps": (c1 + p1 - c0 - p0) / s0 * 1e4})
    return rows


def tail_gate(rows):
    cuts = terciles(rows, "z")
    g = {nm: split_cmp(rows, "z", "R", cuts, lo, hi) for nm, lo, hi in CHAIN_PERIODS}
    by_td = {}
    for td in range(5):
        sub = [r for r in rows if min(r["tdte"], 4) == td]
        if len(sub) > 40:
            by_td[td] = split_cmp(sub, "z", "R", cuts, 0, SPLIT)
    i = g["is"]
    cheap, rich, allm = i["bottom"]["mean"], i["top"]["mean"], i["all"]["mean"]
    d = i["top_minus_bottom"]  # rich minus cheap
    halves = [g[k]["top_minus_bottom"]["diff"] for k in ("is_a", "is_b", "oos")]
    buy = (cheap is not None and cheap >= 0.10 and d["diff"] is not None and -d["diff"] >= 0.10 and -(d["t"] or 0) >= 2.5
           and all(h is not None and h < 0 for h in halves) and (g["oos"]["bottom"]["mean"] or -1) > 0)
    rich_td = [r for r in rows if r["date"] < SPLIT and r["tdte"] >= 1 and r["z"] is not None]
    sell = (rich is not None and allm is not None and rich <= allm - 0.05 and d["diff"] is not None and d["diff"] <= -0.10
            and (d["t"] or 0) <= -2.5 and all(h is not None and h < 0 for h in halves) and len(rich_td) > 100)
    return {"cuts_z": [round(c, 4) for c in cuts], "R_long_strangle": g, "by_tdte_is": by_td,
            "buy_cheap_pass": bool(buy), "sell_rich_pass": bool(sell), "passed": bool(buy or sell)}


# ---------------------------------------------------------------- option books (engine)
class Book(Strategy):
    """kind: straddle_buy | fly_sell(w) | strangle_buy | condor_sell(w) | recentre(k); plan: set of dates (None = all days)."""

    def __init__(self, kind, plan, sl, w=0, k=0, min_tdte=0):
        self.kind, self.plan, self.sl, self.w, self.k, self.min_tdte = kind, plan, sl, w, k, min_tdte

    def on_day(self, ctx):
        self.live, self.done, self.strike = False, False, None
        self.e = ctx.expiries[0] if ctx.expiries else None
        self.go = self.e is not None and (self.plan is None or ctx.date in self.plan) and ctx.tdte(self.e) >= self.min_tdte

    def _straddle(self, ctx, m):
        k = ctx.atm(m)
        a = ctx.open(self.e, k, "CE", "B", 1, m)
        b = ctx.open(self.e, k, "PE", "B", 1, m)
        if a is None or b is None:
            ctx.close_all(m, "no price")
            return False
        self.strike = k
        return True

    def _enter(self, ctx, m):
        k = ctx.atm(m)
        if self.kind in ("straddle_buy", "recentre"):
            return self._straddle(ctx, m)
        pi = (ctx.px(self.e, k, "CE", m) or 0) + (ctx.px(self.e, k, "PE", m) or 0)
        d = max(50, int(round(pi / 50) * 50))
        if self.kind == "strangle_buy":
            legs = [(k + d, "CE", "B"), (k - d, "PE", "B")]
        elif self.kind == "fly_sell":
            legs = [(k, "CE", "S"), (k, "PE", "S"), (k + self.w, "CE", "B"), (k - self.w, "PE", "B")]
        else:  # condor_sell: short at +/- one straddle price, wings w beyond
            legs = [(k + d, "CE", "S"), (k - d, "PE", "S"), (k + d + self.w, "CE", "B"), (k - d - self.w, "PE", "B")]
        for kk, opt, side in sorted(legs, key=lambda x: x[2]):  # buys first
            if ctx.open(self.e, kk, opt, side, 1, m) is None:
                ctx.close_all(m, "no price")
                return False
        return True

    def on_minute(self, ctx, m):
        if not self.go or self.done:
            return
        if m == M920 and not self.live:
            self.live = self._enter(ctx, m)
            self.done = not self.live
            return
        if not self.live:
            return
        if m >= M1515 or ctx.mtm(m) <= -self.sl:
            ctx.close_all(m, "exit" if m >= M1515 else "overall SL")
            self.live, self.done = False, True
            return
        if self.kind == "recentre":
            s = ctx.spot(m)
            if s is not None and abs(s - self.strike) >= self.k:
                ctx.close_all(m, "recentre")
                self.live = self._straddle(ctx, m)
                self.done = not self.live


def summary(daily):
    def part(lo, hi):
        x = [(d, p, mg) for d, p, mg, _ in daily if lo <= d < hi]
        if not x:
            return {}
        months = {d // 100 for d, _, _ in x}
        tr = [p for _, p, _ in x if p != 0]
        wk = {}
        for d, p, _ in x:
            y, w, _ = dt.date(d // 10000, d // 100 % 100, d % 100).isocalendar()
            wk[(y, w)] = wk.get((y, w), 0) + p
        t = tt(tr)
        return {"pct_mo": round(sum(tr) / len(months) / CAP * 100, 2), "trades": len(tr), "t": t["t"],
                "worst_day_pct": round(min(tr) / CAP * 100, 2) if tr else None,
                "worst_week_pct": round(min(wk.values()) / CAP * 100, 2) if wk else None,
                "max_margin": round(max(mg for _, _, mg in x))}
    return {"is": part(0, SPLIT), "oos": part(SPLIT, 99999999)}


def ok_is(s):
    i = s["is"]
    return bool(i and i["max_margin"] <= CAP and (i["worst_day_pct"] or 0) >= -3 and (i["worst_week_pct"] or 0) >= -5 and i["trades"] >= 30)


def books(cells, name):
    store, f = lib.load()
    out = {}
    for nm, args in cells:
        r = run(Book(*args[:3], **args[3]), store, f)
        s = summary(r["daily"])
        s["is_ok"] = ok_is(s)
        out[nm] = s
        print(nm, json.dumps(s), flush=True)
    picks = [n for n in out if out[n]["is_ok"] and not n.endswith("all-days")]
    if picks:
        p = max(picks, key=lambda n: out[n]["is"]["pct_mo"])
        o = out[p]["oos"]
        out["_pick"] = {"cell": p, "oos": o, "pass_bar": bool(o and o["pct_mo"] >= 1 and (o["t"] or 0) >= 2 and o["worst_day_pct"] >= -3
                                                               and o["worst_week_pct"] >= -5 and o["max_margin"] <= CAP)}
    else:
        out["_pick"] = {"cell": None, "why": "no cell meets the IS limits (margin, day, week, 30 trades)"}
    path = P("results/hunt/round12_risk_sim.json")
    old = json.load(open(path)) if os.path.exists(path) else {}
    old[name] = out
    json.dump(old, open(path, "w"), indent=1)


def step2(which, study, rows):
    g = study[which]
    if not g.get("passed"):
        print(which, "gate not passed: no option stage")
        return
    cells = []
    if which == "vov":
        lo, hi = g["cuts_z"]
        top = {r["date"] for r in rows if r["z"] >= hi}
        if g["side"] == "sell_top":
            for w in (200, 300):
                for sl in (1500, 2000):
                    cells += [(f"vov fly w{w} sl{sl} top", ("fly_sell", top, sl, {"w": w, "min_tdte": 1})),
                              (f"vov fly w{w} sl{sl} all-days", ("fly_sell", None, sl, {"w": w, "min_tdte": 1}))]
        else:
            for sl in (1000, 1500):
                cells += [(f"vov straddle sl{sl} top", ("straddle_buy", top, sl, {})),
                          (f"vov straddle sl{sl} all-days", ("straddle_buy", None, sl, {}))]
    else:
        lo, hi = g["cuts_z"]
        if g["buy_cheap_pass"]:
            cheap = {r["date"] for r in rows if r["z"] is not None and r["z"] <= lo}
            for sl in (1000, 1500):
                cells += [(f"tail strangle sl{sl} cheap", ("strangle_buy", cheap, sl, {})),
                          (f"tail strangle sl{sl} all-days", ("strangle_buy", None, sl, {}))]
        if g["sell_rich_pass"]:
            rich = {r["date"] for r in rows if r["z"] is not None and r["z"] >= hi}
            for w in (100, 200):
                for sl in (1500, 2000):
                    cells += [(f"tail condor w{w} sl{sl} rich", ("condor_sell", rich, sl, {"w": w, "min_tdte": 1})),
                              (f"tail condor w{w} sl{sl} all-days", ("condor_sell", None, sl, {"w": w, "min_tdte": 1}))]
    books(cells, which)


def us_q5_days(store_dates):
    us = read_fred(P("data/hunt/vixcls.csv"))
    ud = sorted(us)
    q5 = set()
    for d in store_dates:
        j = int(np.searchsorted(ud, d))  # US closes strictly before d
        if j < 2:
            continue
        a, b = ud[j - 1], ud[j - 2]
        gap = (dt.date(d // 10000, d // 100 % 100, d % 100) - dt.date(a // 10000, a // 100 % 100, a % 100)).days
        if gap <= 4 and math.log(us[a] / us[b]) >= U_CUT_Q5:
            q5.add(d)
    return q5


def recent():
    store, _ = lib.load()
    q5 = us_q5_days(sorted(store))
    print("Q5 days:", len(q5), "IS", sum(d < SPLIT for d in q5))
    cells = []
    for sl in (1000, 1500):
        cells.append((f"recent hold sl{sl} q5", ("straddle_buy", q5, sl, {})))
        for k in (50, 100, 150):
            cells += [(f"recent k{k} sl{sl} q5", ("recentre", q5, sl, {"k": k})),
                      (f"recent k{k} sl{sl} all-days", ("recentre", None, sl, {"k": k}))]
    books(cells, "recent")


def main():
    if "--recent" in sys.argv:
        recent()
        return
    idx, vix = load_index(), load_vix(arg("--vix-csv"))
    vrows, vfit = vov_rows(idx, vix) if vix else ([], None)
    store = lib.load()[0] if os.path.isdir(P("data/sim")) else None
    trows = tail_rows(store) if store else []
    sp = P("results/hunt/round12_risk_study.json")
    if "--step2" in sys.argv:
        which = arg("--step2")
        step2(which, json.load(open(sp)), vrows if which == "vov" else trows)
        return
    study = {"vov": vov_gate(vrows, store) if vrows else {"passed": False, "note": "NOT RUN: VIX data missing"},
             "tail": tail_gate(trows) if trows else {"passed": False, "note": "NOT RUN: chain store missing"}}
    if vrows:
        study["vov"].update({"days": len(vrows), "first": vrows[0]["date"], "fit_lvov_on_lv": vfit})
    if trows:
        study["tail"].update({"days": len(trows), "first": trows[0]["date"]})
    for k, g in study.items():
        print(k, "PASS" if g.get("passed") else "fail", json.dumps({x: g.get(x) for x in ("gate1_pass", "gate2_pass", "buy_cheap_pass",
                                                                                      "sell_rich_pass", "note")}))
    os.makedirs(os.path.dirname(sp), exist_ok=True)
    json.dump(study, open(sp, "w"), indent=1)


if __name__ == "__main__":
    main()
