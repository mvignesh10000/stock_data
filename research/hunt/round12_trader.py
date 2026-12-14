#!/usr/bin/env python3
"""Round 12 trader specs (research/hunt/specs/round12_lottery_wings.md, round12_tail_ratio.md).
Two signals that time option SELLING from the option chain itself, not from the index path:
  lottery: share of first-hour option volume traded in far out-of-the-money strikes (retail "lottery ticket" demand)
           -> are the far wings sold at 10:16 worth more to the seller on high-demand days, beyond what prices show?
  tail:    price of the wings one expected move away (calls + puts) against the ATM straddle, versus what a flat-vol
           Black-Scholes smile would charge -> does a rich (or cheap) tail tell us whether to sell wings or the body?

Input (read-only): data/parquet/{NIFTY_UPX,NIFTY_OHLC,NIFTY_DHAN}/*/*.parquet (1-min NIFTY options with volume; same
precedence per trade date as research/sim/store.py). Only the nearest expiry, strikes on the 50-point grid within
ATM +/- 10 steps (so the Dhan years, which carry ATM +/- 10, are measured the same way).

Part A (no engine; gross mid prices with the round 11 friction model) writes results/hunt/round12_<name>_index.json
and the signal days to results/hunt/raw/round12_<name>_signals.json:
  python3 research/hunt/round12_trader.py lottery|tail
Part B (only for a spec whose gate passed) writes configs/hunt/round12_<name>.jsonl for opt_engine batch-sweep, then
scores results/hunt/raw/round12_<name>.json into results/hunt/round12_<name>.json:
  python3 research/hunt/round12_trader.py grid  lottery|tail
  python3 research/hunt/round12_trader.py score lottery|tail
"""
import json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from round10_trader import P, mean_t, diff_t, ols_t, leg  # noqa: E402

SPLIT, IS_LO, LOT = 20250101, 20211101, 65
NAMES = {"lottery": "lottery_wings", "tail": "tail_ratio"}
SRC = ["NIFTY_UPX", "NIFTY_OHLC", "NIFTY_DHAN"]
STEPS, FAR = 10, 0.015
M0920, M1015, M1515 = 4, 59, 359  # bar m closes at 09:15 + m + 1 minutes: 09:20, 10:15, 15:15


# ---------------------------------------------------------------- data
def load_days(root=None):
    """{date: {"spot": f[375], "exp": e, "ks": int[n], "c": f[2,n,375], "v": f[2,n,375]}} for the nearest expiry."""
    import polars as pl
    root = root or P("data/parquet")
    owner = {}
    srcs = [s for s in SRC if os.path.isdir(f"{root}/{s}")]
    for src in srcs:
        for d in pl.scan_parquet(f"{root}/{src}/*/*.parquet").select("trade_date").unique().collect()["trade_date"].to_list():
            owner.setdefault(int(d), src)
    days = {}
    for src in srcs:
        mine = [d for d, s in owner.items() if s == src]
        if not mine:
            continue
        x = (pl.scan_parquet(f"{root}/{src}/*/*.parquet")
             .filter(pl.col("trade_date").is_in(mine) & (pl.col("strike") % 50 == 0) & (pl.col("expiry_date") >= pl.col("trade_date")))
             .filter(pl.col("expiry_date") == pl.col("expiry_date").min().over("trade_date"))
             .select("trade_date", "expiry_date", "minute_idx", "strike", "is_call", "close", "volume", "spot_close").collect())
        for (d,), g in x.group_by(["trade_date"]):
            sp = g.select("minute_idx", "spot_close").unique("minute_idx").sort("minute_idx")
            spot = np.full(375, np.nan)
            spot[sp["minute_idx"].to_numpy()] = sp["spot_close"].to_numpy()
            ks = np.array(sorted(g["strike"].unique().to_list()), np.int64)
            ki = {k: i for i, k in enumerate(ks)}
            c, v = np.full((2, len(ks), 375), np.nan), np.zeros((2, len(ks), 375))
            t = (g["is_call"].not_().cast(pl.Int32).to_numpy(), np.array([ki[k] for k in g["strike"].to_list()]), g["minute_idx"].to_numpy())
            c[t] = g["close"].to_numpy()
            v[t] = g["volume"].fill_null(0).to_numpy()
            days[int(d)] = {"spot": ffill(spot), "exp": int(g["expiry_date"][0]), "ks": ks, "c": ffill(c), "v": v}
    return days


def ffill(a):
    a = a.copy()
    for j in range(1, a.shape[-1]):
        m = np.isnan(a[..., j])
        a[..., j][m] = a[..., j - 1][m]
    return a


def tdte_of(days):
    dates = sorted(days)
    return {d: int(np.searchsorted(dates, days[d]["exp"], "right") - i - 1) for i, d in enumerate(dates)}


def px(day, k, call, m):
    i = np.searchsorted(day["ks"], k)
    if i >= len(day["ks"]) or day["ks"][i] != k:
        return None
    p = day["c"][0 if call else 1, i, m]
    return None if p != p or p <= 0 else float(p)


def fr(p):
    """Round-trip friction per unit for one option leg (round 11 model: 0.5 % or 0.10 slippage each way + Rs 40 a lot)."""
    return 2 * (2 * max(0.005 * p, 0.10)) + 40 / LOT


def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, v, call):
    if T <= 0 or v <= 0:
        return max(0.0, S - K if call else K - S)
    d1 = (math.log(S / K) + 0.5 * v * v * T) / (v * math.sqrt(T))
    d2 = d1 - v * math.sqrt(T)
    return S * ncdf(d1) - K * ncdf(d2) if call else K * ncdf(-d2) - S * ncdf(-d1)


def straddle_iv(S, K, T, D):
    lo, hi = 0.005, 3.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if bs(S, K, T, mid, True) + bs(S, K, T, mid, False) < D else (lo, mid)
    return (lo + hi) / 2


def short_pnl(day, legs, m_in, m_out=M1515):
    """(Rs per lot, net premium) for legs (k, call, +1 sold / -1 bought) opened at bar m_in and closed at m_out, net of
    friction; None if a price is missing."""
    p_in = [px(day, k, c, m_in) for k, c, _ in legs]
    p_out = [px(day, k, c, m_out) for k, c, _ in legs]
    if None in p_in or None in p_out:
        return None
    gross = sum(s * (a - b) for (_, _, s), a, b in zip(legs, p_in, p_out))
    return LOT * (gross - sum(fr(p) for p in p_in)), sum(s * a for (_, _, s), a in zip(legs, p_in))


def bucket(t):
    return min(t, 2)


# ---------------------------------------------------------------- features
def tail_at(day, tdte, m):
    """x = ln(R / R_bs), R = (call one straddle above + put one straddle below) / ATM straddle, at bar m."""
    S = day["spot"][m]
    if S != S:
        return None
    k0 = int(round(S / 50) * 50)
    c0, p0 = px(day, k0, True, m), px(day, k0, False, m)
    if c0 is None or p0 is None:
        return None
    D = c0 + p0
    ku, kd = int(round((S + D) / 50) * 50), int(round((S - D) / 50) * 50)
    if ku <= k0 or kd >= k0:
        return None
    cu, pd_ = px(day, ku, True, m), px(day, kd, False, m)
    if cu is None or pd_ is None:
        return None
    T = ((375 - m - 1) + tdte * 375) / (252 * 375)
    iv = straddle_iv(S, k0, T, D)
    rbs = (bs(S, ku, T, iv, True) + bs(S, kd, T, iv, False)) / D
    if rbs <= 0:
        return None
    return {"S": S, "k0": k0, "ku": ku, "kd": kd, "D": D, "iv": iv, "x": math.log((cu + pd_) / D / rbs)}


def lottery_at(day, m=M1015):
    """Share of bars 0..m volume (ATM +/- 10 steps at bar m) in strikes >= 1.5 % out of the money."""
    S = day["spot"][m]
    if S != S:
        return None
    atm = round(S / 50) * 50
    sel = np.abs(day["ks"] - atm) <= STEPS * 50
    v = day["v"][:, sel, : m + 1].sum(axis=2)
    ks = day["ks"][sel]
    tot = v.sum()
    if tot <= 0:
        return None
    far = v[0, ks >= S * (1 + FAR)].sum() + v[1, ks <= S * (1 - FAR)].sum()
    return float(far / tot)


def rows_for(days):
    td = tdte_of(days)
    dates = sorted(days)
    out = []
    for i, d in enumerate(dates):
        if d < IS_LO or td[d] < 0:
            continue
        day = days[d]
        prev = days[dates[i - 1]]["spot"][-1] if i else np.nan
        S0, S59 = day["spot"][0], day["spot"][M1015]
        r = {"d": d, "tdte": td[d], "b": bucket(td[d]),
             "gap": abs(math.log(S0 / prev)) if prev == prev and S0 == S0 else 0.0,
             "rng": float(np.nanmax(day["spot"][: M1015 + 1]) - np.nanmin(day["spot"][: M1015 + 1])) / S59 if S59 == S59 else None}
        for tag, m in (("o", M0920), ("h", M1015)):  # tail ratio at 09:20 and 10:15
            f = tail_at(day, td[d], m)
            if f:
                r[f"x_{tag}"], r[f"iv_{tag}"] = f["x"], f["iv"]
                body, wings = [(f["k0"], True, 1), (f["k0"], False, 1)], [(f["ku"], True, 1), (f["kd"], False, 1)]
                for nm, legs in (("strangle", wings), ("straddle", body), ("fly", body + [(k, c, -1) for k, c, _ in wings])):
                    s = short_pnl(day, legs, m + 1)
                    if s:
                        r[f"{nm}_{tag}"], r[f"{nm}_{tag}_ret"] = s[0], (s[0] / LOT) / s[1]
        L = lottery_at(day)
        if L is not None and S59 == S59:
            kc, kp = int(math.ceil(S59 * (1 + FAR) / 50) * 50), int(math.floor(S59 * (1 - FAR) / 50) * 50)
            s = short_pnl(day, [(kc, True, 1), (kp, False, 1)], M1015 + 1)
            if s:
                r["L"], r["wing"], r["wing_ret"] = L, s[0], (s[0] / LOT) / s[1]
        out.append(r)
    # lottery z-score against the previous 20 days of the same tdte bucket (retail participation trends up over the years)
    hist = {}
    for r in out:
        h = hist.setdefault(r["b"], [])
        if "L" in r:
            if len(h) >= 10:
                w = np.array(h[-20:])
                r["zL"] = (r["L"] - w.mean()) / (w.std(ddof=1) or 1)
            h.append(r["L"])
    return out


# ---------------------------------------------------------------- Part A
def periods(rows):
    return {"IS": [r for r in rows if r["d"] < SPLIT], "OOS": [r for r in rows if r["d"] >= SPLIT]}


def terciles(rows, key, tgt):
    isr = [r for r in rows if r["d"] < SPLIT and key in r and tgt in r]
    if len(isr) < 30:
        return None, {}
    lo, hi = np.quantile([r[key] for r in isr], [1 / 3, 2 / 3])
    out = {}
    for nm, rr in periods([r for r in rows if key in r and tgt in r]).items():
        top, bot = [r[tgt] for r in rr if r[key] >= hi], [r[tgt] for r in rr if r[key] <= lo]
        out[nm] = {"top": mean_t(top), "mid": mean_t([r[tgt] for r in rr if lo < r[key] < hi]), "bottom": mean_t(bot), "top_minus_bottom": diff_t(top, bot)}
    return (float(lo), float(hi)), out


def ols_by(rows, tgt, sig, ctrls):
    out = {}
    for nm, rr in periods([r for r in rows if all(k in r and r[k] is not None for k in [tgt, sig] + ctrls)]).items():
        if len(rr) > len(ctrls) + 10:
            out[nm] = ols_t([r[tgt] for r in rr], [[r[k] for r in rr] for k in [sig] + ctrls], [sig] + ctrls) | {"n": len(rr)}
    return out


def passes(ols, terc, sig, sign, min_spread):
    """IS: coefficient t >= 2.5 with the expected sign, top-minus-bottom tercile >= min_spread Rs/lot (signed);
    OOS: same sign on both."""
    try:
        b_is, t_is = ols["IS"][sig]
        b_oos = ols["OOS"][sig][0]
        sp_is, sp_oos = terc["IS"]["top_minus_bottom"]["diff"], terc["OOS"]["top_minus_bottom"]["diff"]
    except (KeyError, TypeError):
        return False
    return sign * t_is >= 2.5 and sign * b_oos > 0 and sign * sp_is >= min_spread and sign * sp_oos > 0


def save(name, index, signals):
    json.dump(index, open(P(f"results/hunt/round12_{name}_index.json"), "w"), indent=1, default=float)
    os.makedirs(P("results/hunt/raw"), exist_ok=True)
    json.dump(signals, open(P(f"results/hunt/raw/round12_{name}_signals.json"), "w"))
    print(json.dumps(index["gate"], indent=1))


def lottery(rows):
    out, gate, sig = {"n_with_volume": sum("L" in r for r in rows)}, {}, {}
    for b in (0, 1, 2):
        rr = [r for r in rows if r["b"] == b]
        cuts, terc = terciles(rr, "zL", "wing")
        ols = ols_by(rr, "wing_ret", "zL", ["x_h", "iv_h", "gap", "rng"])  # does volume add to the price of the tail?
        out[f"tdte{b}"] = {"cuts": cuts, "wing_short_by_zL": terc, "ols_wing_ret": ols,
                           "straddle_short_by_zL": terciles(rr, "zL", "straddle_h")[1]}
        gate[f"tdte{b}"] = passes(ols, terc, "zL", 1, 200)
        if gate[f"tdte{b}"]:
            sig[f"tdte{b}"] = {str(r["d"]): round(r["zL"], 3) for r in rr if "zL" in r}
    out["gate"] = gate | {"pass": any(gate.values())}
    save("lottery_wings", out, sig)


def tail(rows):
    out, gate, sig = {}, {}, {}
    for tag in ("o", "h"):
        for b in (0, 1, 2):
            rr = [r for r in rows if r["b"] == b]
            k = f"{tag}_tdte{b}"
            x = f"x_{tag}"
            res = {"cuts": None}
            for tgt in ("strangle", "straddle", "fly"):
                cuts, terc = terciles(rr, x, f"{tgt}_{tag}")
                res["cuts"] = res["cuts"] or cuts
                res[f"{tgt}_short_by_x"] = terc
            ols_w = ols_by(rr, f"strangle_{tag}_ret", x, [f"iv_{tag}", "gap"])
            ols_f = ols_by(rr, f"fly_{tag}_ret", x, [f"iv_{tag}", "gap"])
            res |= {"ols_strangle_ret": ols_w, "ols_fly_ret": ols_f}
            out[k] = res
            # rich tail -> selling the wings pays more (Kim & Kim 2016 jump premium); cheap tail -> the iron fly pays more
            gate[f"{k}_rich_wings"] = passes(ols_w, res["strangle_short_by_x"], x, 1, 200)
            gate[f"{k}_cheap_fly"] = passes(ols_f, res["fly_short_by_x"], x, -1, 200) if res["fly_short_by_x"] else False
            if gate[f"{k}_rich_wings"] or gate[f"{k}_cheap_fly"]:
                sig[k] = {str(r["d"]): round(r[x], 4) for r in rr if x in r}
    out["gate"] = gate | {"pass": any(gate.values())}
    save("tail_ratio", out, sig)


# ---------------------------------------------------------------- Part B
def cfg(cid, entry, legs, dates, sl):
    s = {"kind": "algotest", "name": cid, "entry_time": entry, "exit_time": "15:15", "no_reentry_after": entry, "underlying": "cash",
         "legs": legs, "square_off": "partial", "trail_to_breakeven": "none", "overall": {"sl_mtm": sl},
         "sizing": {"mode": "fixed", "multiplier": 1}, "allowed_dates": sorted(int(d) for d in dates)}
    return {"id": cid, "config": {"strategy": s, "exec": {"lot_size": 65}}}


def condor(n, w):
    return [leg("sell", "CE", n), leg("sell", "PE", n), leg("buy", "CE", n + w), leg("buy", "PE", n + w)]


def fly(n):
    return [leg("sell", "CE"), leg("sell", "PE"), leg("buy", "CE", n), leg("buy", "PE", n)]


def grid(spec):
    name = NAMES[spec]
    sg = json.load(open(P(f"results/hunt/raw/round12_{name}_signals.json")))
    gate = json.load(open(P(f"results/hunt/round12_{name}_index.json")))["gate"]
    out = []
    if spec == "lottery":
        for b, zs in sg.items():
            for zc in (0.5, 1.0):
                dd = [d for d, z in zs.items() if z >= zc]
                for n in (6, 7, 8):
                    for w in (2, 3):
                        for sl in (1500, 2000):
                            out.append(cfg(f"R12L {b} z{zc} n{n} w{w} sl{sl}", "10:16", condor(n, w), dd, sl))
    else:
        idx = json.load(open(P(f"results/hunt/round12_{name}_index.json")))
        for k, xs in sg.items():
            lo, hi = idx[k]["cuts"]
            entry = "09:21" if k.startswith("o_") else "10:16"
            if gate[f"{k}_rich_wings"]:
                dd = [d for d, x in xs.items() if x >= hi]
                for n in (3, 4, 5):
                    for sl in (1500, 2000):
                        out.append(cfg(f"R12T {k} rich n{n} w3 sl{sl}", entry, condor(n, 3), dd, sl))
            if gate[f"{k}_cheap_fly"]:
                dd = [d for d, x in xs.items() if x <= lo]
                for n in (3, 4, 5):
                    for sl in (1500, 2000):
                        out.append(cfg(f"R12T {k} cheap fly{n} w0 sl{sl}", entry, fly(n), dd, sl))
    os.makedirs(P("configs/hunt"), exist_ok=True)
    with open(P(f"configs/hunt/round12_{name}.jsonl"), "w") as f:
        for c in out:
            f.write(json.dumps(c) + "\n")
    print(len(out), "configs ->", P(f"configs/hunt/round12_{name}.jsonl"))


def score(spec):
    sys.path.insert(0, os.path.join(HERE, "..", "r15"))
    from score import load  # noqa: E402
    from round5_tod import line, spa_is  # noqa: E402
    name = NAMES[spec]
    runs = {k: sorted([int(r[0]), r[1], r[2]] for r in v) for k, v in load(P(f"results/hunt/raw/round12_{name}.json")).items()}
    lines = {k: line(v) for k, v in runs.items()}
    ok = {k: v for k, v in lines.items() if v["is"].get("trades", 0) >= 30 and (v["is"].get("peak_margin") or 9e9) <= 100000
          and (v["is"].get("worst_day_pct") or -99) >= -3 and (v["is"].get("worst_week_pct") or -99) >= -5}
    pick = max(ok, key=lambda k: ok[k]["is"]["per_month_pct"]) if ok else None
    out = {"cells": lines, "is_pick": pick, "spa_is": spa_is(runs)}
    if pick:
        key = pick.split()
        nb = [c for c in lines if c != pick and len(c.split()) == len(key) and sum(a != b for a, b in zip(c.split(), key)) == 1]
        out["pick_oos"] = lines[pick]["oos"]
        out["neighbours_oos_positive"] = f"{sum((lines[c]['oos'].get('per_month_pct') or 0) > 0 for c in nb)}/{len(nb)}"
    json.dump(out, open(P(f"results/hunt/round12_{name}.json"), "w"), indent=1)
    print(json.dumps({k: out[k] for k in out if k != "cells"}))


if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    if c in ("grid", "score") and len(sys.argv) > 2 and sys.argv[2] in NAMES:
        {"grid": grid, "score": score}[c](sys.argv[2])
    elif c in NAMES:
        {"lottery": lottery, "tail": tail}[c](rows_for(load_days()))
    else:
        sys.exit(__doc__)
