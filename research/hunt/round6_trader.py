#!/usr/bin/env python3
"""Round 6 trader specs: research/hunt/specs/round6_nr_expansion.md and round6_turtle_soup.md.

Both read Nifty spot only for their signals (data/r13/idx_min.parquet and idx_daily.parquet, 2015 on, built by
research/r13/idx.py). Minute index m in idx_min = minutes since 09:15 (09:15 bar = 0, 15:19 bar = 364).

NR  (Crabel narrow range): signal day s is NR7 (its high-low range is the smallest of the last 7 days), NR4 (of 4) or
    IDNR4 (NR4 and an inside day: high below and low above the previous day's). The next trading day n is traded.
TS  (Raschke "Turtle Soup", close version): on day i the low up to 15:19 breaks the lowest low of the previous N days,
    that previous low is at least 4 days old, and the 15:19 close is back above it -> long at 15:20. Short mirrored with
    highs. Exit at 15:20 after `hold` days, or at 15:20 on the first close beyond day i's extreme (low for a long).

Part A, index (no options), results/hunt/round6_trader_index.json:
  NR  range ratio: next-day high-low / ATR20 (mean range of the 20 days to s) after a signal vs every other day;
      move ratio: |close 15:19 - close 09:20| / ATR20 on day n, same comparison (what a 09:20 straddle can catch);
      break follow-through: first 1-minute close on day n, 09:20-12:59, beyond day s's high (up) or low (down); return in
      that direction from the break to 15:14, against the same rule on all other days with the previous day's range.
  TS  every trade's % in its direction and its excess over the drift of a random hold of the same length (as round 4).
  All split 2015-20 / 2021-26, plus 2025-26.
Part B, options (Python sim, 1 lot, nearest expiry), results/hunt/round6_trader.json ({name: [[yyyymmdd, net, margin]]}):
  NR  sd     buy the ATM straddle at 09:20 on day n, exit 15:15, Rs 2,000 trade stop on marks
      buy    on the break: buy the ATM call (up) or put (down), exit 15:15, Rs 1,500 stop
      ds100  on the break: buy ATM, sell 100 points further out (debit spread), exit 15:15, Rs 1,500 stop
  TS  round4_daily.Daily structures ps50 / ps100 / ps50otm1 (credit spread on the side the signal protects).
Usage: python3 research/hunt/round6_trader.py [A] [B]   (default both; B resumes)
"""
import json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)
import round4_daily as r4  # noqa: E402  (also puts research/r13 and research/sim on the path)
from engine import IDX, Strategy  # noqa: E402

OUT_A = os.path.join(ROOT, "results/hunt/round6_trader_index.json")
OUT_B = os.path.join(ROOT, "results/hunt/round6_trader.json")
M0920, M1300, M1515 = IDX("09:20"), IDX("13:00"), IDX("15:15")
NR_SIGS = ("NR7", "NR4", "IDNR4")
TS_SYS = ((20, 3), (20, 5), (10, 3), (10, 5))
HALVES = (("all", 0, 99999999), ("2015-20", 0, 20210101), ("2021-26", 20210101, 99999999), ("2025-26", 20250101, 99999999))


# ---------------------------------------------------------------- data
def daily_table():
    """Rows (d, o, h, l, c1520, h1519, l1519, p0920, p1514) from idx_min, one per full trading day."""
    import polars as pl
    p = os.path.join(ROOT, "data/r13/idx_min.parquet")
    if not os.path.exists(p):
        sys.exit("data/r13/idx_min.parquet missing: build it with research/r13/idx.py (see HANDOFF_2026-11-11_R13-14.md)")
    x = pl.read_parquet(p).select("d", "m", "open", "high", "low", "close")
    full = x.group_by("d").agg(pl.len().alias("n")).filter(pl.col("n") > 300).select("d")
    x = x.join(full, on="d").filter(pl.col("m") <= 364)
    g = x.group_by("d").agg(
        pl.col("open").sort_by("m").first().alias("o"), pl.col("high").max().alias("h"), pl.col("low").min().alias("l"),
        pl.col("close").sort_by("m").last().alias("c")).sort("d")
    for mm, nm in ((5, "p0920"), (359, "p1514")):
        g = g.join(x.filter(pl.col("m") <= mm).group_by("d").agg(pl.col("close").sort_by("m").last().alias(nm)), on="d", how="left")
    # full-day high/low (to 15:29) for the NR ranges of completed days
    fd = pl.read_parquet(p).join(full, on="d").group_by("d").agg(pl.col("high").max().alias("H"), pl.col("low").min().alias("L"))
    g = g.join(fd, on="d").sort("d").drop_nulls()
    return g, x


def mean_t(a, b=None):
    """Mean and t of a, or of a - b (Welch) when b is given."""
    a = np.asarray(a, float)
    if b is None:
        return (round(float(a.mean()), 4), r4.tstat(list(a))) if len(a) else (None, None)
    b = np.asarray(b, float)
    if len(a) < 3 or len(b) < 3:
        return None, None
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return round(float(a.mean() - b.mean()), 4), round(float((a.mean() - b.mean()) / se), 2) if se else None


# ---------------------------------------------------------------- NR signals
def nr_signals(g):
    """{sig: {next_day: (H_s, L_s)}} and per-day ATR20, from full-day ranges."""
    d, H, L = g["d"].to_list(), g["H"].to_numpy(), g["L"].to_numpy()
    rng = H - L
    out = {s: {} for s in NR_SIGS}
    atr = {}
    for i in range(20, len(d) - 1):
        atr[d[i + 1]] = float(rng[i - 19:i + 1].mean())
        nr7 = rng[i] <= rng[i - 6:i + 1].min()
        nr4 = rng[i] <= rng[i - 3:i + 1].min()
        inside = H[i] < H[i - 1] and L[i] > L[i - 1]
        for s, ok in (("NR7", nr7), ("NR4", nr4), ("IDNR4", nr4 and inside)):
            if ok:
                out[s][d[i + 1]] = (float(H[i]), float(L[i]))
    prev = {d[i + 1]: (float(H[i]), float(L[i])) for i in range(len(d) - 1)}
    return out, atr, prev


def breaks(x, levels):
    """{day: (dir, % return from the break close to 15:14)} for days in `levels` {day: (H, L)}."""
    import polars as pl
    w = x.filter(pl.col("d").is_in(list(levels)) & pl.col("m").is_between(5, 359)).sort("d", "m")
    out = {}
    for (day,), grp in w.group_by(["d"], maintain_order=True):
        hi, lo = levels[day]
        m, c = grp["m"].to_numpy(), grp["close"].to_numpy()
        win = m <= 224
        up = np.nonzero(win & (c > hi))[0]
        dn = np.nonzero(win & (c < lo))[0]
        if not len(up) and not len(dn):
            continue
        first_up = up[0] if len(up) else 10 ** 9
        first_dn = dn[0] if len(dn) else 10 ** 9
        k, sg = (first_up, 1) if first_up < first_dn else (first_dn, -1)
        out[day] = (sg, sg * (c[-1] / c[k] - 1) * 100)
    return out


def part_a_nr(g, x):
    sigs, atr, prev = nr_signals(g)
    row = {r[0]: r for r in g.select("d", "H", "L", "p0920", "p1514").iter_rows()}
    rr = {d: (row[d][1] - row[d][2]) / atr[d] for d in atr}
    mv = {d: abs(row[d][4] - row[d][3]) / atr[d] for d in atr}
    allb = breaks(x, {d: prev[d] for d in atr})
    res = {}
    for s in NR_SIGS:
        days = set(sigs[s]) & set(atr)
        sb = breaks(x, {d: sigs[s][d] for d in days})
        r = {}
        for nm, lo, hi in HALVES:
            on = [d for d in days if lo <= d < hi]
            off = [d for d in atr if lo <= d < hi and d not in days]
            bon = [v[1] for d, v in sb.items() if lo <= d < hi]
            boff = [v[1] for d, v in allb.items() if lo <= d < hi and d not in days]
            r[nm] = {"days": len(on),
                     "range_ratio": round(float(np.mean([rr[d] for d in on])), 3) if on else None,
                     "range_ratio_others": round(float(np.mean([rr[d] for d in off])), 3) if off else None,
                     "range_diff_t": mean_t([rr[d] for d in on], [rr[d] for d in off])[1],
                     "move_ratio": round(float(np.mean([mv[d] for d in on])), 3) if on else None,
                     "move_ratio_others": round(float(np.mean([mv[d] for d in off])), 3) if off else None,
                     "move_diff_t": mean_t([mv[d] for d in on], [mv[d] for d in off])[1],
                     "breaks": len(bon), "break_ret_pct": mean_t(bon)[0], "break_t": mean_t(bon)[1],
                     "break_ret_others_pct": mean_t(boff)[0], "break_diff_t": mean_t(bon, boff)[1],
                     "break_win_pct": round(100 * float(np.mean([v > 0 for v in bon]))) if bon else None}
        res[s] = r
        print(s, json.dumps({k: r[k] for k in ("2015-20", "2021-26")}), flush=True)
    return res


# ---------------------------------------------------------------- Turtle Soup
def trades_ts(g, n, hold):
    """[(entry, exit, dir, c0, c1)] on 15:20 closes; c1 None-exit trades left open at the data end are dropped."""
    d, c, h, l = g["d"].to_list(), g["c"].to_numpy(), g["h"].to_numpy(), g["l"].to_numpy()
    H, L = g["H"].to_numpy(), g["L"].to_numpy()
    out, i = [], n
    while i < len(d) - 1:
        sg = 0
        lo_win, hi_win = L[i - n:i], H[i - n:i]
        jl, jh = int(lo_win.argmin()), int(hi_win.argmax())
        if l[i] < lo_win[jl] and n - jl >= 4 and c[i] > lo_win[jl]:
            sg, ext = 1, l[i]
        elif h[i] > hi_win[jh] and n - jh >= 4 and c[i] < hi_win[jh]:
            sg, ext = -1, h[i]
        if not sg:
            i += 1
            continue
        k = i + 1
        while k < len(d) - 1 and k - i < hold and not (sg > 0 and c[k] < ext) and not (sg < 0 and c[k] > ext):
            k += 1
        out.append((d[i], d[k], sg, float(c[i]), float(c[k])))
        i = k  # one trade at a time; a new signal can start on the exit day
    return out


def part_a_ts(g):
    d, c = g["d"].to_list(), g["c"].to_numpy()
    di = {x: i for i, x in enumerate(d)}
    drift = float(np.mean(np.diff(c) / c[:-1]) * 100)
    res = {"drift_pct_per_day": round(drift, 4)}
    for n, hold in TS_SYS:
        rows = []
        for e, x, sg, c0, c1 in trades_ts(g, n, hold):
            pct = sg * (c1 / c0 - 1) * 100
            rows.append((e, sg, pct, pct - sg * drift * (di[x] - di[e])))
        r = {}
        for nm, lo, hi in HALVES + (("long", 0, 99999999), ("short", 0, 99999999)):
            z = [q for q in rows if lo <= q[0] < hi and (nm != "long" or q[1] > 0) and (nm != "short" or q[1] < 0)]
            if not z:
                continue
            r[nm] = {"n": len(z), "mean_pct": round(float(np.mean([q[2] for q in z])), 3), "t": r4.tstat([q[2] for q in z]),
                     "excess_pct": round(float(np.mean([q[3] for q in z])), 3), "t_excess": r4.tstat([q[3] for q in z]),
                     "win_pct": round(100 * float(np.mean([q[2] > 0 for q in z]))), "worst_pct": round(float(min(q[2] for q in z)), 2)}
        res[f"TS{n} h{hold}"] = r
        print(f"TS{n} h{hold}", json.dumps({k: r.get(k) for k in ("all", "2015-20", "2021-26")}), flush=True)
    return res


# ---------------------------------------------------------------- Part B
class NRDay(Strategy):
    """Day-n trades after an NR signal: 09:20 straddle or a bought option / debit spread on the break of day s's range."""

    def __init__(self, sig, struct):
        self.sig, self.struct = sig, struct
        self.stop = 2000.0 if struct == "sd" else 1500.0
        self.done, self.n_trades, self.n_stop = None, 0, 0

    def _pnl(self, ctx, m):
        return sum(l.pnl(p if (p := ctx.px(l.expiry, l.strike, l.opt, m)) is not None else l.last) for l in ctx.legs)

    def on_minute(self, ctx, m):
        if ctx.legs:
            if self._pnl(ctx, m) <= -self.stop:
                ctx.close_all(m, "stop")
                self.n_stop += 1
            elif m >= M1515:
                ctx.close_all(m, "time")
            return
        if ctx.date not in self.sig or self.done == ctx.date or m < M0920 or m > M1300 or not ctx.expiries:
            return
        e, k, s = ctx.expiries[0], ctx.atm(m), ctx.spot(m)
        if k is None:
            return
        if self.struct == "sd":
            legs = [("CE", k, "B"), ("PE", k, "B")]
        else:
            hi, lo = self.sig[ctx.date]
            sg = 1 if s > hi else -1 if s < lo else 0
            if not sg:
                return
            o = "CE" if sg > 0 else "PE"
            legs = [(o, k, "B")] + ([(o, k + 100 * sg, "S")] if self.struct == "ds100" else [])
        self.done = ctx.date
        if any(ctx.px(e, kk, o, m) is None for o, kk, _ in legs):
            return
        for o, kk, sd in legs:
            ctx.open(e, kk, o, sd, 1, m, self.struct)
        self.n_trades += 1


def grid(g):
    sigs = nr_signals(g)[0]
    out = [(f"NR {s} {st}", lambda s=s, st=st: NRDay(sigs[s], st)) for s in NR_SIGS for st in ("sd", "buy", "ds100")]
    out += [(f"TS{n} h{h} {st}", lambda n=n, h=h, st=st: r4.Daily(trades_ts(g, n, h), st))
            for n, h in TS_SYS for st in ("ps50", "ps100", "ps50otm1")]
    return out


def part_b(g):
    days, f = r4.load()
    out = json.load(open(OUT_B)) if os.path.exists(OUT_B) else {}
    meta = out.setdefault("_meta", {})
    for nm, mk in grid(g):
        if nm in out:
            continue
        s = mk()
        r = r4.run(s, days, f)
        print(r4.line(nm, r), "|", r4.yearly(r), f"| trades {s.n_trades} stops {s.n_stop}", flush=True)
        out[nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
        meta[nm] = {"trades": s.n_trades, "stops": s.n_stop}
        json.dump(out, open(OUT_B, "w"))


if __name__ == "__main__":
    parts = sys.argv[1:] or ["A", "B"]
    g, x = daily_table()
    if "A" in parts:
        res = {"days": [g["d"][0], g["d"][-1], g.height], "nr": part_a_nr(g, x), "ts": part_a_ts(g)}
        json.dump(res, open(OUT_A, "w"), indent=1)
        print(OUT_A)
    if "B" in parts:
        part_b(g)
