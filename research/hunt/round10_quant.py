#!/usr/bin/env python3
"""Round 10 quant specs (NIFTY). Two signals no round 1-9 spec used:

cricket   : round10_cricket_mood.md. India men's international ODI / T20I losses (cricsheet.org) -> next NSE session
            (Edmans, Garcia & Norli JF 2007; Srinivasan 2004; Smyth & Mishra). Mood, not price data.
usholiday : round10_us_holiday_gap.md. Indian sessions with no US session the night before (US market holiday): less news
            arrives (French & Roll 1986), so is the 09:20 option price too high for the day that follows?

Subcommands (repo root):
  fetch-cricket   cricsheet odis_male_json.zip + t20s_male_json.zip -> data/hunt/cricket/ (public, no key)
  configs         write configs/hunt/round10_dir_nifty.jsonl (already committed)
  cricket         pre-check -> results/hunt/round10_cricket_mood.json (+ round10_cricket_events.json)
  usholiday       pre-check -> results/hunt/round10_us_holiday_gap.json  [--deb DIR with "INDIA VIX_minute.csv"]
                  (US trading days = dates in data/hunt/vixcls.csv from `round8_quant.py fetch-vix`)
  opt NAME        option stage, NAME = cricket (engine run of round10_dir_nifty.jsonl -> raw/round10_dir.json) or
                  usholiday (engine run of round8_spill_nifty.jsonl -> raw/round8_spill.json) -> results/hunt/round10_<NAME>_options.json
Session returns use the 1-min Nifty table data/r13/idx_min.parquet (2015 on): r_gap = ln(09:15 bar close / prev 15:29),
r_day = ln(15:15 / 09:20) (the part an option bought at 09:20 can earn), r_cc = ln(close / prev close).
"""
import io, json, math, os, sys, urllib.request, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.join(HERE, "..", "r13"), os.path.join(HERE, "..", "r15")):
    sys.path.insert(0, p)
from round8_quant import minutes, at, nw_ols, diff, cfg, P   # noqa: E402
SPLIT, HALF, M0920, M1515 = 20250101, 20210101, 4, 359


# ------------------------------------------------------------------ session table
def sessions():
    x = minutes(P("data/r13/idx_min.parquet"))
    days, rows = sorted(x), []
    for i, d in enumerate(days):
        b = x[d]
        if len(b) < 300 or i == 0:
            continue
        pc = at(x[days[i - 1]], 374)
        o, c9, c15, c = b.get(0) or at(b, 0), at(b, M0920), at(b, M1515), at(b, 374)
        if None in (pc, o, c9, c15, c):
            continue
        rows.append({"date": d, "prev": days[i - 1], "r_gap": math.log(o / pc), "r_day": math.log(c15 / c9), "r_cc": math.log(c / pc),
                     "h": max(b.values()), "l": min(b.values()), "c": c, "o": o, "bars": b})
    return rows


def excess(rows, sel, key):
    """mean of key on selected days minus mean on all other days, in bps (Welch t)."""
    a = [r[key] * 1e4 for r in rows if r["date"] in sel]
    b = [r[key] * 1e4 for r in rows if r["date"] not in sel]
    return diff(a, b)


def periods(rows, fn):
    return {nm: fn([r for r in rows if lo <= r["date"] < hi]) for nm, lo, hi in
            (("is", 0, SPLIT), ("is_2015_2020", 0, HALF), ("is_2021_2024", HALF, SPLIT), ("oos", SPLIT, 99999999))}


def save(name, out, signals):
    json.dump(out, open(P(f"results/hunt/round10_{name}.json"), "w"), indent=1)
    json.dump(signals, open(P(f"results/hunt/raw/round10_signals_{name}.json"), "w"))
    print(json.dumps(out, indent=1))


# ------------------------------------------------------------------ cricket
IMPORTANT = ("world cup", "champions trophy", "asia cup", "world twenty20", "t20 world cup", "world t20")


def fetch_cricket():
    os.makedirs(P("data/hunt/cricket"), exist_ok=True)
    for fn in ("odis_male_json.zip", "t20s_male_json.zip"):
        with urllib.request.urlopen("https://cricsheet.org/downloads/" + fn, timeout=300) as r:
            open(P("data/hunt/cricket", fn), "wb").write(r.read())
        print("wrote", fn)


def cricket_events():
    ev = []
    for fn in ("odis_male_json.zip", "t20s_male_json.zip"):
        z = zipfile.ZipFile(P("data/hunt/cricket", fn))
        for n in z.namelist():
            if not n.endswith(".json"):
                continue
            info = json.load(io.TextIOWrapper(z.open(n), encoding="utf-8")).get("info", {})
            teams = info.get("teams", [])
            if "India" not in teams or info.get("team_type", "international") != "international" or info.get("gender", "male") != "male":
                continue
            out = info.get("outcome", {})
            res = "W" if out.get("winner") == "India" else "L" if out.get("winner") else "N"
            ename = str((info.get("event") or {}).get("name", "")).lower()
            ev.append({"end": int(str(info["dates"][-1]).replace("-", "")), "type": info.get("match_type"), "res": res,
                       "opp": [t for t in teams if t != "India"][0] if len(teams) == 2 else "", "important": any(k in ename for k in IMPORTANT),
                       "event": ename[:60]})
    return sorted(ev, key=lambda e: e["end"])


def next_session(days, d):
    import bisect
    i = bisect.bisect_right(days, d)
    return days[i] if i < len(days) else None


def cricket():
    rows = sessions()
    days = [r["date"] for r in rows]
    ev = cricket_events()
    json.dump(ev, open(P("results/hunt/round10_cricket_events.json"), "w"))
    tag = {}
    for e in ev:
        s = next_session(days, e["end"])
        if s is None or (dt_gap(e["end"], s) > 4):
            continue
        t = tag.setdefault(s, {"L": 0, "W": 0, "imp_L": 0})
        if e["res"] in ("L", "W"):
            t[e["res"]] += 1
            t["imp_L"] += e["res"] == "L" and e["important"]
    loss = {d for d, t in tag.items() if t["L"] > 0 and t["W"] == 0}
    win = {d for d, t in tag.items() if t["W"] > 0 and t["L"] == 0}
    imp = {d for d, t in tag.items() if t["imp_L"] > 0 and t["W"] == 0}

    def block(rs):
        return {f"{nm} {k}": excess(rs, s, k) for nm, s in (("loss", loss), ("win", win), ("important_loss", imp))
                for k in ("r_gap", "r_day", "r_cc")}
    out = {"events": len(ev), "first": ev[0]["end"] if ev else None, "last": ev[-1]["end"] if ev else None,
           "sessions": {"loss": len(loss), "win": len(win), "important_loss": len(imp)}} | periods(rows, block)
    li, lo = out["is"]["loss r_day"], out["oos"]["loss r_day"]
    wi = out["is"]["win r_day"]
    out["gate"] = {"loss_r_day": bool(li["diff"] is not None and li["diff"] <= -15 and li["t"] <= -2.0 and (lo["diff"] or 0) < 0
                                      and all((out[h]["loss r_day"]["diff"] or 0) < 0 for h in ("is_2015_2020", "is_2021_2024"))),
                   "win_placebo_flat": bool(wi["diff"] is not None and abs(wi["diff"]) <= abs(li["diff"] or 0) / 2)}
    out["gate"]["pass"] = out["gate"]["loss_r_day"] and out["gate"]["win_placebo_flat"]
    save("cricket_mood", out, {str(d): -1 for d in loss} | {"important": sorted(imp)})


def dt_gap(a, b):
    import datetime as dt
    f = lambda x: dt.datetime.strptime(str(x), "%Y%m%d")
    return (f(b) - f(a)).days


# ------------------------------------------------------------------ US market holidays (no overnight US session)
def usholiday(deb=None):
    import datetime as dt
    from round8_quant import read_fred, rv
    rows = sessions()
    us = read_fred(P("data/hunt/vixcls.csv"))
    lo_us, hi_us = min(us), max(us)
    vix = minutes(P("data/upstox/index/VIX_1min.parquet"))
    if deb:
        old = minutes(os.path.join(deb, "INDIA VIX_minute.csv"))
        vix = {d: v for d, v in old.items() if d < min(vix)} | vix
    f = lambda x: dt.datetime.strptime(str(x), "%Y%m%d").date()
    tab = []
    for r in rows:
        d = f(r["date"])
        k = d - dt.timedelta(days=1)
        while k.weekday() >= 5:
            k -= dt.timedelta(days=1)
        ki = int(k.strftime("%Y%m%d"))
        if not (lo_us < ki < hi_us) or r["date"] not in vix:
            continue
        v0, rd = at(vix[r["date"]], M0920), rv(r["bars"], M0920, M1515)
        if not v0 or not rd:
            continue
        implied = v0 / 100 * math.sqrt((M1515 - M0920) / (375 * 252))
        tab.append({"date": r["date"], "nocue": ki not in us, "us_shut_today": r["date"] not in us and d.weekday() < 5,
                    "q": math.log(rd / implied), "agap": abs(r["r_gap"]) * 1e4, "lrv": math.log(rd), "lv": math.log(v0), "wd": d.weekday()})

    def block(rs):
        if len(rs) < 60:
            return {"days": len(rs)}
        o = {"days": len(rs), "nocue_days": sum(r["nocue"] for r in rs), "us_shut_today_days": sum(r["us_shut_today"] for r in rs)}
        for k in ("q", "agap", "lrv"):
            o[f"nocue_minus_other {k}"] = diff([r[k] for r in rs if r["nocue"]], [r[k] for r in rs if not r["nocue"]])
        o["us_shut_today_minus_other q"] = diff([r["q"] for r in rs if r["us_shut_today"]], [r["q"] for r in rs if not r["us_shut_today"] and not r["nocue"]])
        b, t = nw_ols([r["q"] for r in rs], [[float(r["nocue"]), r["lv"]] + [float(r["wd"] == w) for w in range(4)] for r in rs])
        o["q_on_nocue_nw"] = {"beta": b[1], "t_nw": t[1]}
        return o
    out = {"days": len(tab)} | periods(tab, block)
    g = lambda p: out[p].get("nocue_minus_other q", {})
    out["gate"] = {"pass": bool((g("is").get("diff") or 0) <= -0.10 and (g("is").get("t") or 0) <= -2.5
                                and (out["is"].get("q_on_nocue_nw", {}).get("t_nw") or 0) <= -2.5
                                and all((g(p).get("diff") or 0) < 0 for p in ("is_2015_2020", "is_2021_2024", "oos")))}
    save("us_holiday_gap", out, {str(r["date"]): -1 for r in tab if r["nocue"]})


# ------------------------------------------------------------------ configs and option stage
BUY = lambda o: [{"side": "buy", "opt": o, "strike": {"mode": "itm", "n": 1}}]
CREDIT = lambda o: [{"side": "sell", "opt": o, "strike": {"mode": "atm"}}, {"side": "buy", "opt": o, "strike": {"mode": "otm", "n": 4}}]


def configs():
    rows = []
    for o, side in (("CE", "bull"), ("PE", "bear")):
        rows += [cfg(f"R10 {side} buy{o} itm1 sl{sl}", "09:20", "15:15", [0, 1, 2, 3, 4], BUY(o), sl) for sl in (1000, 1500)]
    for o, side in (("PE", "bull"), ("CE", "bear")):
        rows += [cfg(f"R10 {side} credit{o} w4 sl{sl}", "09:20", "15:15", [0, 1, 2, 3, 4], CREDIT(o), sl) for sl in (1500, 2000)]
    with open(P("configs/hunt/round10_dir_nifty.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print("round10_dir_nifty.jsonl", len(rows))


def opt(name):
    from round7_quant import halves, spa_is
    from round8_quant import raw_daily
    fn = {"cricket": "cricket_mood", "usholiday": "us_holiday_gap"}[name]
    sig = json.load(open(P(f"results/hunt/raw/round10_signals_{fn}.json")))
    series = {}
    if name == "usholiday":                               # premium selling (flies) on no-US-cue sessions; straddles as control
        s = {int(k) for k in sig}
        for nm, base in raw_daily(P("results/hunt/raw/round8_spill.json")).items():
            for td, g in (("all", lambda t: True), ("tdte0", lambda t: t == 0), ("tdte1-4", lambda t: t != 0)):
                series[f"{nm} {td}"] = [r[:3] if r[0] in s and g(r[3]) else [r[0], 0.0, 0] for r in base]
            series[f"{nm} unconditional"] = [r[:3] for r in base]
    else:
        imp = set(sig.pop("important", []))
        s = {int(k): v for k, v in sig.items()}
        raw = raw_daily(P("results/hunt/raw/round10_dir.json"))
        for kind in ("buy", "credit"):
            for sl in (("1000", "1500") if kind == "buy" else ("1500", "2000")):
                bull = next(v for k, v in raw.items() if k.startswith(f"R10 bull {kind}") and k.endswith(f"sl{sl}"))
                bear = {r[0]: r for r in next(v for k, v in raw.items() if k.startswith(f"R10 bear {kind}") and k.endswith(f"sl{sl}"))}
                for sub, keep in (("all", lambda d: True), ("important", lambda d: d in imp)):
                    rows = []
                    for r in bull:
                        d, z = r[0], s.get(r[0], 0)
                        src = r if z > 0 else bear.get(d) if z < 0 else None
                        rows.append(src[:3] if src is not None and keep(d) else [d, 0.0, 0])
                    series[f"R10 {name} {kind} sl{sl} {sub}"] = rows
    out = {"spa_is": spa_is({k: v for k, v in series.items() if "unconditional" not in k}), "cells": {k: halves(v) for k, v in series.items()}}
    json.dump(out, open(P(f"results/hunt/round10_{name}_options.json"), "w"), indent=1)
    print(json.dumps(out["spa_is"]))


if __name__ == "__main__":
    a = sys.argv[1:]
    os.makedirs(P("results/hunt/raw"), exist_ok=True)
    if a[0] == "opt":
        opt(a[1])
    else:
        {"fetch-cricket": fetch_cricket, "configs": configs, "cricket": cricket,
         "usholiday": lambda: usholiday(a[a.index("--deb") + 1] if "--deb" in a else None)}[a[0]]()
