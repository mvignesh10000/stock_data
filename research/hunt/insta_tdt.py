#!/usr/bin/env python3
"""Spec research/hunt/specs/insta_time_dilation.md ("Time Dilation Theory" candle count) on the Python simulator.

Reading used where the spec is silent (simplest one):
- Bars are 09:15-anchored resamples of the 1-minute NIFTY spot (5m / 15m / 60m; the 60m series ends with a 15-minute bar
  09:15-15:30 = 6 x 60 + 15). The bar series runs continuously across days, so a swing and its count survive the night; trades
  never do (flat by 15:15, no entry after 14:45).
- Swing low at bar i: Low[i] <= every low of bars i-2..i+2 (known at bar i+2). The latest confirmed swing (low or high) is the
  active one. Candle 1 = first bar at/after i closing up (swing low) or down (swing high); `all` counts every later bar,
  `skipopp` skips bars of the opposite colour. A doji (close == open) is neither colour (`doji`: it counts as candle 1 for both
  and is never "opposite").
- Signal at the close of candle N (bar j > i+2, counted this bar, N in set) when the bar's High equals the highest high since i
  (down: Low equals the lowest low). Up-leg signal buys the ATM PE, down-leg the ATM CE, current weekly expiry (expiry day included).
- Exit (1-minute closes): NIFTY beyond the signal bar's high (PE) / low (CE); option down 40 % or down Rs 2,000 per lot (cap2000);
  H signal-timeframe bars after entry; 15:15.
- Costs and fills: the simulator's (0.5 % slippage, brokerage, STT on sells, fees, GST, stamp); `--slip2` doubles slippage.
Usage: python3 research/hunt/insta_tdt.py [--slip2] [--only NAME ...] [--doji NAME]   -> results/hunt/raw/insta_tdt[_slip2].json
"""
import itertools, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import trader_sim  # noqa: E402  (sets up paths; applies --slip2 to engine.slip)
from trader_sim import SLIP2, ROOT, load, run, line, yearly, IDX, LOT, Strategy  # noqa: E402

OUT = os.path.join(ROOT, "results/hunt/raw/insta_tdt_slip2.json" if SLIP2 else "results/hunt/raw/insta_tdt.json")
SETS = {"tdt": {7, 9, 13}, "c13": {13}, "c9": {9}, "ctrl": {6, 8, 10, 11, 12, 14}}
TFN = {"5m": 5, "15m": 15, "60m": 60}
LAST_ENTRY, EXIT_M = IDX("14:45"), IDX("15:15")


class TDT(Strategy):
    def __init__(self, tf=5, nset="tdt", H=5, skipopp=False, doji=False):
        self.tf, self.N, self.H, self.skip, self.doji = tf, SETS[nset], H, skipopp, doji
        self.bars, self.sw = [], None  # global bar list (o,h,l,c); active swing dict
        self.leg = None

    def on_day(self, ctx):
        self.leg = None
        self.ends = {}
        for a in range(0, 375, self.tf):
            self.ends[min(a + self.tf, 375) - 1] = a

    # ----- candle counting
    def _up(self, b):
        return b[3] > b[0] or (self.doji and b[3] == b[0])

    def _dn(self, b):
        return b[3] < b[0] or (self.doji and b[3] == b[0])

    def _count(self, b):
        """apply bar b to the active swing; returns True if the bar was counted as a candle"""
        s = self.sw
        good, bad = (self._up, self._dn) if s["t"] == "L" else (self._dn, self._up)
        if s["n"] == 0:
            if good(b):
                s["n"] = 1
                return True
            return False
        if self.skip and bad(b) and not good(b):
            return False
        s["n"] += 1
        return True

    def _bar(self, ctx, a, b):
        sp = ctx.day["spot"]
        seg = sp[a:b + 1]
        ok = seg[:, 3] == seg[:, 3]
        if not ok.any():
            return None
        seg = seg[ok]
        return (float(seg[0, 0]), float(seg[:, 1].max()), float(seg[:, 2].min()), float(seg[-1, 3]))

    def _new_bar(self, ctx, bar):
        """-> (side, stop_level) when the new bar completes a signal"""
        B = self.bars
        B.append(bar)
        j = len(B) - 1
        if j >= 4:
            w = B[j - 4:j + 1]
            mid = B[j - 2]
            lo, hi = min(x[2] for x in w), max(x[1] for x in w)
            sl_, sh_ = mid[2] <= lo, mid[1] >= hi
            if sl_ != sh_:
                self.sw = {"t": "L" if sl_ else "H", "i": j - 2, "n": 0}
                for k in range(j - 2, j):  # bars i, i+1 (bar i+2 = j handled below with the signal test)
                    self._count(B[k])
        if self.sw is None:
            return None
        s = self.sw
        counted = self._count(bar)
        if not counted or j <= s["i"] + 2 or s["n"] not in self.N:
            return None
        if s["t"] == "L":  # up-leg: High is highest since i
            if bar[1] >= max(x[1] for x in B[s["i"]:j + 1]):
                return "PE", bar[1]
        elif bar[2] <= min(x[2] for x in B[s["i"]:j + 1]):
            return "CE", bar[2]
        return None

    def on_minute(self, ctx, m):
        if m in self.ends:
            bar = self._bar(ctx, self.ends[m], m)
            sig = self._new_bar(ctx, bar) if bar else None
            if sig and self.leg is None and m <= LAST_ENTRY and ctx.expiries:
                opt, lvl = sig
                k = ctx.atm(m)
                leg = k and ctx.open(ctx.expiries[0], k, opt, "B", 1, m, "tdt")
                if leg:
                    self.leg, self.lvl = leg, lvl
                    self.stop = max(leg.entry * 0.6, leg.entry - 2000 / LOT)
                    self.xm = min(m + self.H * self.tf, EXIT_M)
                return
        if self.leg is not None and self.leg in ctx.legs and m > self.leg.entry_m:
            p = ctx.px(self.leg.expiry, self.leg.strike, self.leg.opt, m)
            s = ctx.spot(m)
            if p is None or s is None:
                return
            beyond = s > self.lvl if self.leg.opt == "PE" else s < self.lvl
            if beyond or p <= self.stop or m >= self.xm:
                ctx.close(self.leg, m, "STOP" if beyond else "SL" if p <= self.stop else "TIME")
                self.leg = None


def grids():
    g = []
    for tf, ns, H, sk in itertools.product(TFN, SETS, (3, 5, 13), (False, True)):
        g.append((f"TDT {tf} {ns} H{H} {'skipopp' if sk else 'all'}", dict(tf=TFN[tf], nset=ns, H=H, skipopp=sk)))
    return g


if __name__ == "__main__":
    a = sys.argv[1:]
    only = set(a[a.index("--only") + 1:]) if "--only" in a else None
    cells = grids()
    if "--doji" in a:  # doji variant of the named IS pick(s)
        names = a[a.index("--doji") + 1:]
        cells = [(n + " doji", {**dict(c), "doji": True}) for n, c in grids() if n in names]
    out = json.load(open(OUT)) if os.path.exists(OUT) else {}
    days, f = load()
    for name, kw in cells:
        if name in out or (only and name not in only):
            continue
        r = run(TDT(**kw), days, f)
        print(line(name, r), "|", yearly(r), flush=True)
        out[name] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        json.dump(out, open(OUT, "w"))
