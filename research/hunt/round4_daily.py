#!/usr/bin/env python3
"""Round 4 (specs research/hunt/specs/round4_rsi2_dip.md, round4_swing_trend.md): multi-day signals from daily closes.

Both systems read one close per day, the Nifty spot at 15:20 (the bar that closes 15:19), and trade at 15:20.
  RSI2  (Connors): long when close > SMA200 and RSI(2) < thr, exit on the first close above SMA5 or after `hold` days;
        short mirrored (close < SMA200, RSI(2) > 100 - thr, exit on a close below SMA5).
  DON   (Donchian, close only): long when close > highest of the previous N closes, exit when close < lowest of the
        previous X closes; short mirrored. An exit and an opposite entry on the same day flip the position.
Part A, index check (no options): every trade's points in its direction, by half (2015-20 / 2021-26), year and side,
against the drift a same-length random hold would have earned. Daily closes come from data/r13/idx_daily.parquet
(Nifty 2015 on); without it they are rebuilt from the option store (2021-11 on, so SMA200 warms up only in 2022-09).
Part B, options (engine, 1 lot): the same trades in the nearest expiry that is not today (this week's contract, whose
2021-24 Dhan chain spans ATM+-10 strikes; next week's spans only +-3, so marks go stale when spot runs away), rolled into
the next week's contract at 15:15 on the expiry day while the signal still holds:
  ps50 / ps100  short ATM option on the side the signal protects (PE for a long signal, CE for a short one)
                + long wing 50 / 100 points further out
  ps50otm1      the same 50-point spread with the short strike one strike (50 points) out of the money
Every structure has a Rs 2,000 trade stop on marked-to-market P&L, checked each minute; overnight gaps are capped only by
the spread width. A plain ITM option was dropped after the smoke test: one lot held overnight loses Rs 10-18k on a
1-1.5 % gap, far past the -3 % day limit.
Output: results/hunt/round4_daily_index.json (A) and results/hunt/round4_daily.json ({name: [[yyyymmdd, net, margin]]},
plus "_meta" with trade counts and stale-price counts), score with risk_overlay.py like round 3.
Usage: python3 research/hunt/round4_daily.py [A] [B]   (default both; B resumes)
"""
import json, math, os, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
from lib import line, load, run, yearly  # noqa: E402
from engine import IDX, Strategy  # noqa: E402

OUT_A = os.path.join(ROOT, "results/hunt/round4_daily_index.json")
OUT_B = os.path.join(ROOT, "results/hunt/round4_daily.json")
M1520, M1515 = IDX("15:20"), IDX("15:15")
STOP_RS = 2000.0


# ---------------------------------------------------------------- daily closes and signals
def closes(days=None):
    """[(yyyymmdd, close at 15:19)], from the 2015+ index table when present, else from the store."""
    p = os.path.join(ROOT, "data/r13/idx_daily.parquet")
    if os.path.exists(p):
        import polars as pl
        x = pl.read_parquet(p).select("d", "p1520").drop_nulls().sort("d")
        out = [(int(d), float(c)) for d, c in x.iter_rows()]
        if days:  # the store may run past the index table
            last = out[-1][0]
            out += [(d, float(days[d]["spot"][M1520 - 1, 3])) for d in sorted(days) if d > last and not math.isnan(days[d]["spot"][M1520 - 1, 3])]
        return out
    print("data/r13/idx_daily.parquet missing: closes from the option store (SMA200 only from 2022-09)", flush=True)
    return [(d, float(days[d]["spot"][M1520 - 1, 3])) for d in sorted(days) if not math.isnan(days[d]["spot"][M1520 - 1, 3])]


def rsi2(c):
    """Wilder RSI with period 2; NaN for the first two closes."""
    out = np.full(len(c), np.nan)
    if len(c) < 3:
        return out
    d = np.diff(c)
    g, l = np.maximum(d, 0), np.maximum(-d, 0)
    ag, al = g[:2].mean(), l[:2].mean()
    for i in range(2, len(c)):
        if i > 2:
            ag, al = (ag + g[i - 1]) / 2, (al + l[i - 1]) / 2
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def sma(c, n):
    out = np.full(len(c), np.nan)
    cs = np.cumsum(np.insert(c, 0, 0.0))
    out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def trades_rsi2(cl, thr, hold):
    """-> [(entry_date, exit_date, dir, entry_close, exit_close)]; exit_date None if still open at the end."""
    d = [x for x, _ in cl]
    c = np.array([v for _, v in cl])
    r, s200, s5 = rsi2(c), sma(c, 200), sma(c, 5)
    out, i = [], 0
    while i < len(c):
        if np.isnan(s200[i]) or np.isnan(r[i]):
            i += 1
            continue
        sg = 1 if (c[i] > s200[i] and r[i] < thr) else -1 if (c[i] < s200[i] and r[i] > 100 - thr) else 0
        if not sg:
            i += 1
            continue
        j = i + 1
        while j < len(c) and j - i < hold and not (sg * (c[j] - s5[j]) > 0):
            j += 1
        if j >= len(c):
            out.append((d[i], None, sg, c[i], c[-1]))
            break
        out.append((d[i], d[j], sg, c[i], c[j]))
        i = j + 1  # one trade at a time; a new entry can come the day after the exit
    return out


def trades_don(cl, n, x):
    d = [a for a, _ in cl]
    c = np.array([v for _, v in cl])
    out, pos, ent = [], 0, None
    for i in range(n, len(c)):
        hi_n, lo_n = c[i - n:i].max(), c[i - n:i].min()
        hi_x, lo_x = c[i - x:i].max(), c[i - x:i].min()
        if pos and ((pos > 0 and c[i] < lo_x) or (pos < 0 and c[i] > hi_x)):
            out.append((d[ent], d[i], pos, c[ent], c[i]))
            pos = 0
        if not pos:
            sg = 1 if c[i] > hi_n else -1 if c[i] < lo_n else 0
            if sg:
                pos, ent = sg, i
    if pos:
        out.append((d[ent], None, pos, c[ent], c[-1]))
    return out


def systems():
    s = [(f"RSI2 t{t} h5", lambda cl, t=t: trades_rsi2(cl, t, 5)) for t in (5, 10)]
    s += [(f"DON {n}/{x}", lambda cl, n=n, x=x: trades_don(cl, n, x)) for n, x in ((20, 10), (55, 20))]
    return s


# ---------------------------------------------------------------- part A
def tstat(v):
    if len(v) < 3:
        return None
    sd = float(np.std(v, ddof=1))
    return round(float(np.mean(v)) / sd * math.sqrt(len(v)), 2) if sd else None


def part_a(cl):
    di = {d: i for i, (d, _) in enumerate(cl)}
    c = np.array([v for _, v in cl])
    drift = float(np.mean(np.diff(c) / c[:-1]) * 100)  # mean daily % move, the "random hold" control
    out = {"closes": [cl[0][0], cl[-1][0], len(cl)], "drift_pct_per_day": round(drift, 4)}
    for nm, fn in systems():
        tr = [t for t in fn(cl) if t[1] is not None]
        rows = []
        for e, x, sg, c0, c1 in tr:
            days_held = di[x] - di[e]
            pct = sg * (c1 / c0 - 1) * 100
            rows.append((e, sg, days_held, pct, sg * (c1 - c0), pct - sg * drift * days_held))
        res = {}
        for key, f in (("all", lambda r: True), ("long", lambda r: r[1] > 0), ("short", lambda r: r[1] < 0),
                       ("2015-20", lambda r: r[0] < 20210101), ("2021-26", lambda r: r[0] >= 20210101),
                       ("2021-24", lambda r: 20210101 <= r[0] < 20250101), ("2025-26", lambda r: r[0] >= 20250101)):
            x = [r for r in rows if f(r)]
            if not x:
                continue
            pct = [r[3] for r in x]
            res[key] = {"n": len(x), "mean_pct": round(float(np.mean(pct)), 3), "mean_pts": round(float(np.mean([r[4] for r in x])), 1),
                        "excess_pct": round(float(np.mean([r[5] for r in x])), 3), "t": tstat(pct), "t_excess": tstat([r[5] for r in x]),
                        "win_pct": round(100 * float(np.mean([p > 0 for p in pct]))), "worst_pct": round(float(min(pct)), 2),
                        "hold_days": round(float(np.mean([r[2] for r in x])), 1)}
        yrs = {}
        for r in rows:
            yrs.setdefault(r[0] // 10000, []).append(r[3])
        res["years_pct"] = {y: round(float(np.sum(v)), 2) for y, v in sorted(yrs.items())}
        res["years_positive"] = f"{sum(np.sum(v) > 0 for v in yrs.values())}/{len(yrs)}"
        out[nm] = res
        print(nm, {k: res[k] for k in ("all", "2015-20", "2021-26") if k in res}, res["years_positive"], flush=True)
    json.dump(out, open(OUT_A, "w"), indent=1)


# ---------------------------------------------------------------- part B
class Daily(Strategy):
    """Trades a precomputed list of (entry, exit, dir) daily signals as option structures."""

    def __init__(self, trades, struct):
        self.entry = {e: (x, sg) for e, x, sg, *_ in trades}
        self.struct, self.cur, self.real = struct, None, 0.0  # cur = (exit_date, dir)
        self.n_trades = self.n_stop = self.n_roll = self.stale = 0
        self.opened = None

    def _expiry(self, ctx, min_tdte):
        es = [e for e in ctx.expiries if ctx.tdte(e) >= min_tdte]
        return es[0] if es else None

    def _open(self, ctx, m, sg, min_tdte):
        e, k = self._expiry(ctx, min_tdte), ctx.atm(m)
        if e is None or k is None:
            return False
        w = int(self.struct[2:].split("o")[0])
        if self.struct.endswith("otm1"):  # short strike one strike out of the money
            k = k - 50 if sg > 0 else k + 50
        legs = [("PE", k - w, "B"), ("PE", k, "S")] if sg > 0 else [("CE", k + w, "B"), ("CE", k, "S")]
        if any(ctx.px(e, kk, o, m) is None for o, kk, _ in legs):
            return False
        for o, kk, sd in legs:
            ctx.open(e, kk, o, sd, 1, m, self.struct)
        return True

    def _mark(self, ctx, m):
        """Missing quotes (strike outside the stored chain) are marked at intrinsic value when in the money, else at the
        last price, and written into leg.last so the engine's closes and day-end marks use the same value."""
        s = ctx.spot(m)
        for leg in ctx.legs:
            if ctx.px(leg.expiry, leg.strike, leg.opt, m) is None:
                self.stale += 1
                if s is not None:
                    intr = max(0.0, (s - leg.strike) if leg.opt == "CE" else (leg.strike - s))
                    if intr > 0:
                        leg.last = intr
        # a vertical spread is worth between 0 and its width: clip a stale leg against its quoted partner
        sh = [l for l in ctx.legs if l.side == "S"]
        lg = [l for l in ctx.legs if l.side == "B"]
        if len(sh) == 1 and len(lg) == 1:
            a, b = sh[0], lg[0]
            w = abs(a.strike - b.strike)
            pa, pb = ctx.px(a.expiry, a.strike, a.opt, m), ctx.px(b.expiry, b.strike, b.opt, m)
            if pa is None and pb is not None:
                a.last = min(max(a.last, pb), pb + w)
            elif pb is None and pa is not None:
                b.last = min(max(b.last, pa - w), pa)

    def _trade_pnl(self, ctx, m):
        return self.real + sum(leg.pnl(p if (p := ctx.px(leg.expiry, leg.strike, leg.opt, m)) is not None else leg.last)
                               for leg in ctx.legs)

    def _close(self, ctx, m, why):
        for leg in list(ctx.legs):
            p = ctx.px(leg.expiry, leg.strike, leg.opt, m)
            leg_p = leg.pnl(p if p is not None else leg.last)
            ctx.close(leg, m, why)
            self.real += leg_p

    def on_minute(self, ctx, m):
        if self.cur and not ctx.legs and ctx.date != self.opened:  # settled by the engine (e.g. no 15:15 bar)
            self.cur = None
        if self.cur and ctx.legs:
            self._mark(ctx, m)
            if self._trade_pnl(ctx, m) <= -STOP_RS:  # trade stop on marks (fills add slippage on top)
                self._close(ctx, m, "stop")
                self.cur, self.n_stop = None, self.n_stop + 1
                return
            if m == M1515 and any(ctx.tdte(l.expiry) == 0 for l in ctx.legs):
                self._close(ctx, m, "roll")
                if self.cur[0] == ctx.date or not self._open(ctx, m, self.cur[1], 1):
                    self.cur = None
                else:
                    self.n_roll += 1
                return
        if m != M1520:
            return
        if self.cur and self.cur[0] == ctx.date:
            self._close(ctx, m, "signal")
            self.cur = None
        if ctx.date in self.entry and not self.cur:
            x, sg = self.entry[ctx.date]
            self.real = 0.0
            if self._open(ctx, m, sg, 1):
                self.cur, self.n_trades, self.opened = (x, sg), self.n_trades + 1, ctx.date


def grid():
    return [(f"{nm} {st}", fn, st) for nm, fn in systems() for st in ("ps50", "ps100", "ps50otm1")]


def part_b(days, f, cl):
    out = json.load(open(OUT_B)) if os.path.exists(OUT_B) else {}
    meta = out.setdefault("_meta", {})
    for nm, fn, st in grid():
        if nm in out:
            continue
        s = Daily(fn(cl), st)
        r = run(s, days, f)
        print(line(nm, r), "|", yearly(r), f"| trades {s.n_trades} stops {s.n_stop} rolls {s.n_roll} stale {s.stale}", flush=True)
        out[nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
        meta[nm] = {"trades": s.n_trades, "stops": s.n_stop, "rolls": s.n_roll, "stale_marks": s.stale}
        json.dump(out, open(OUT_B, "w"))


if __name__ == "__main__":
    parts = sys.argv[1:] or ["A", "B"]
    days, f = load()
    cl = closes(days)
    if "A" in parts:
        part_a(cl)
    if "B" in parts:
        part_b(days, f, cl)
