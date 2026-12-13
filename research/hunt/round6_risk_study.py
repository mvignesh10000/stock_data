#!/usr/bin/env python3
"""Round 6 risk studies (research/hunt/specs/round6_smirk_signal.md, round6_round_levels.md). NIFTY, research/sim store only.

Step 1 (no trades, no costs):  python3 research/hunt/round6_risk_study.py
  smirk: implied-volatility smirk of the nearest non-0DTE weekly, read from option prices (Black-Scholes, r = 0):
         rr = IV(put ~1.5 % OTM) - IV(call ~1.5 % OTM), sk = IV(put ~1.5 % OTM) - IV(ATM), at 09:20, 11:00 and 15:15.
         Signals are z-scores vs the previous 60 sessions (no look-ahead); targets are later index returns (bps).
  levels: first touch of a round NIFTY level (multiple of 100) after a 30-point approach, 09:30-14:45; forward move
         away from the level (bounce) and through it (break), vs the same rule on off-round control levels (+37, +63).
  Writes results/hunt/round6_risk_study.json and prints each gate.
Step 2 (run only for a gate that passed):  python3 research/hunt/round6_risk_study.py --step2 smirk|levels
  Writes results/hunt/round6_risk_sim.json ({name: [[date, pnl, margin], ...]}, for risk_overlay.py / round3_snoop.py).
"""
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
import lib  # noqa: E402
from lib import run, line, IDX, Strategy, LOT  # noqa: E402
from round4_gates import ivol  # noqa: E402

ROOT = os.path.join(HERE, "..", "..")
SPLIT = 20250101
M920, M1100, M1515 = IDX("09:20"), IDX("11:00"), IDX("15:15")
OTM = 0.015
Z_N = 60


# ---------------------------------------------------------------- helpers
def stats(x):
    n = len(x)
    if n < 3:
        return dict(n=n, mean=None, t=None)
    mu = sum(x) / n
    sd = math.sqrt(sum((v - mu) ** 2 for v in x) / (n - 1))
    return dict(n=n, mean=round(mu, 2), t=round(mu / sd * math.sqrt(n), 2) if sd else None)


def welch(a, b):
    if len(a) < 3 or len(b) < 3:
        return None, None
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    va = sum((v - ma) ** 2 for v in a) / (len(a) - 1)
    vb = sum((v - mb) ** 2 for v in b) / (len(b) - 1)
    se = math.sqrt(va / len(a) + vb / len(b))
    return round(ma - mb, 2), (round((ma - mb) / se, 2) if se else None)


def spot(day, m):
    v = float(day["spot"][m, 3])
    return None if v != v else v


def iv_at(day, e, tdte, S, K, call, m):
    ch = day["chains"].get(e)
    if ch is None:
        return None
    ks = [int(k) for k in ch["strikes"]]
    if K not in ks:
        return None
    p = float(ch["c"][0 if call else 1, ks.index(K), m])
    if p != p or p <= 0:
        return None
    T = ((375 - m - 1) + tdte * 375) / (252 * 375)
    return ivol(p, S, K, T, call)


def smirk(day, e, tdte, m):
    S = spot(day, m)
    if S is None:
        return None
    k0, kp, kc = (int(round(x / 50) * 50) for x in (S, S * (1 - OTM), S * (1 + OTM)))
    ip, ic = iv_at(day, e, tdte, S, kp, False, m), iv_at(day, e, tdte, S, kc, True, m)
    ia = iv_at(day, e, tdte, S, k0, k0 >= S, m)  # ATM IV from the OTM side
    if None in (ip, ic, ia):
        return None
    return dict(rr=ip - ic, sk=ip - ia)


# ---------------------------------------------------------------- smirk study
def smirk_rows(days, f):
    dates = sorted(days)
    rows = []
    for i, d in enumerate(dates):
        r = f.get(d, {})
        if not r.get("tdte"):  # tdte 0 (expiry day) or missing: no 0DTE smirk
            continue
        day, e, t = days[d], r["expiry"], r["tdte"]
        row = {"date": d}
        for tag, m in (("0920", M920), ("1100", M1100), ("1515", M1515)):
            s = smirk(day, e, t, m)
            for k in ("rr", "sk"):
                row[f"{k}{tag}"] = None if s is None else s[k]
        s0, s1, s2 = spot(day, M920), spot(day, M1100), spot(day, M1515)
        nxt = days.get(dates[i + 1]) if i + 1 < len(dates) else None
        n0, n2 = (spot(nxt, M920), spot(nxt, M1515)) if nxt is not None else (None, None)
        bp = lambda a, b: None if a is None or b is None else (b / a - 1) * 1e4  # noqa: E731
        row.update(r_am_pm=bp(s1, s2), r_c2c=bp(s2, n2), r_next_sess=bp(n0, n2))
        rows.append(row)
    # z-scores vs the previous Z_N rows, and day-on-day changes of the 15:15 reading
    for k in ("rr", "sk"):
        hist = []
        for j, row in enumerate(rows):
            v = row[f"{k}1515"]
            row[f"z_{k}"] = None
            if v is not None and len(hist) >= 20:
                h = hist[-Z_N:]
                mu = sum(h) / len(h)
                sd = math.sqrt(sum((x - mu) ** 2 for x in h) / (len(h) - 1))
                row[f"z_{k}"] = (v - mu) / sd if sd else None
            prev = rows[j - 1][f"{k}1515"] if j else None
            row[f"d_{k}"] = None if v is None or prev is None else v - prev
            a, b = row[f"{k}0920"], row[f"{k}1100"]
            row[f"i_{k}"] = None if a is None or b is None else b - a
            if v is not None:
                hist.append(v)
    return rows


SMIRK_TESTS = [(sig, tgt, bar) for k in ("rr", "sk") for sig, tgts, bar in
               ((f"z_{k}", ("r_c2c", "r_next_sess"), 25), (f"d_{k}", ("r_c2c", "r_next_sess"), 25), (f"i_{k}", ("r_am_pm",), 8))
               for tgt in tgts]


def quintile_gate(rows, sig, tgt, bar):
    """IS quintile cuts; spread = mean(target | top quintile) - mean(target | bottom quintile)."""
    ins = sorted(r[sig] for r in rows if r["date"] < SPLIT and r[sig] is not None and r[tgt] is not None)
    if len(ins) < 50:
        return dict(n_is=len(ins), passed=False)
    lo, hi = ins[len(ins) // 5], ins[4 * len(ins) // 5]
    out = {"cuts": [lo, hi]}
    for h, sel in (("is", lambda d: d < SPLIT), ("oos", lambda d: d >= SPLIT)):
        top = [r[tgt] for r in rows if sel(r["date"]) and r[sig] is not None and r[tgt] is not None and r[sig] >= hi]
        bot = [r[tgt] for r in rows if sel(r["date"]) and r[sig] is not None and r[tgt] is not None and r[sig] <= lo]
        spread, t = welch(top, bot)
        out[h] = dict(spread_bps=spread, t=t, n_top=len(top), n_bot=len(bot), top=stats(top), bot=stats(bot))
    i, o = out["is"], out["oos"]
    out["passed"] = bool(i["spread_bps"] is not None and o["spread_bps"] is not None and abs(i["spread_bps"]) >= bar
                         and abs(i["t"] or 0) >= 2.5 and i["spread_bps"] * o["spread_bps"] > 0
                         and abs(o["spread_bps"]) >= abs(i["spread_bps"]) / 2)
    return out


# ---------------------------------------------------------------- round-level study
LV_FIRST, LV_LAST, APPROACH, TOUCH, BREAK, HS = IDX("09:30"), IDX("14:45"), 30, 3, 10, (15, 30, 60)


def level_events(c, offset):
    """Events on one day's 1-min closes c for levels 100*n + offset. -> [(minute, side, level, kind)]
    side +1: price came from above (a bounce goes up), -1: from below. kind 'touch' or 'break' (10 pts through)."""
    ev, seen = [], set()
    for m in range(LV_FIRST, LV_LAST + 1):
        x, past = c[m], c[m - 30]
        if x != x or past != past:
            continue
        lv = round((x - offset) / 100) * 100 + offset
        if abs(x - lv) > TOUCH or abs(past - lv) < APPROACH or (lv, "touch") in seen:
            continue
        side = 1 if past > lv else -1
        seen.add((lv, "touch"))
        ev.append((m, side, lv, "touch"))
        for m2 in range(m + 1, min(m + 31, LV_LAST + 1)):  # break within 30 min of the touch
            y = c[m2]
            if y == y and side * (lv - y) >= BREAK:
                ev.append((m2, side, lv, "break"))
                break
    return ev


def level_rows(days):
    rows = []
    for d in sorted(days):
        c = [float(v) for v in days[d]["spot"][:, 3]]
        for grp, offs in (("round", (0,)), ("control", (37, 63))):
            for off in offs:
                for m, side, lv, kind in level_events(c, off):
                    r = {"date": d, "grp": grp, "kind": kind, "five": grp == "round" and lv % 500 == 0}
                    for h in HS:
                        y = c[m + h] if m + h < 375 else float("nan")
                        sgn = side if kind == "touch" else -side  # touch: bounce away; break: carry on through
                        r[f"h{h}"] = None if y != y else sgn * (y / c[m] - 1) * 1e4
                    rows.append(r)
    return rows


def level_gate(rows):
    out = {}
    for kind in ("touch", "break"):
        for h in HS:
            key, res = f"{kind} h{h}", {}
            for half, sel in (("is", lambda d: d < SPLIT), ("oos", lambda d: d >= SPLIT)):
                byday = {}
                for r in rows:
                    if r["kind"] == kind and sel(r["date"]) and r[f"h{h}"] is not None:
                        byday.setdefault((r["date"], r["grp"]), []).append(r[f"h{h}"])
                rnd = [sum(v) / len(v) for (d, g), v in byday.items() if g == "round"]
                ctl = [sum(v) / len(v) for (d, g), v in byday.items() if g == "control"]
                diff, t = welch(rnd, ctl)
                fv = [r[f"h{h}"] for r in rows if r["kind"] == kind and r["five"] and sel(r["date"]) and r[f"h{h}"] is not None]
                res[half] = dict(excess_bps=diff, t=t, round=stats(rnd), control=stats(ctl), level500=stats(fv))
            i, o = res["is"], res["oos"]
            res["passed"] = bool(i["excess_bps"] is not None and o["excess_bps"] is not None and i["excess_bps"] >= 8
                                 and (i["t"] or 0) >= 3 and o["excess_bps"] > 0)
            out[key] = res
    return out


# ---------------------------------------------------------------- step 2 strategies (1 lot, long options only)
class SignalBuy(Strategy):
    """Buy 1 lot of the ATM option (CE if dir > 0 else PE) on the first expiry after the exit day; `plan` maps
    entry date -> (dir, exit date); entry/exit at the given clock times; whole-position stop `sl` Rs."""

    def __init__(self, plan, entry, exit_, sl):
        self.plan, self.me, self.mx, self.sl, self.exit_date = plan, IDX(entry), IDX(exit_), sl, None

    def on_minute(self, ctx, m):
        if ctx.legs:
            if ctx.open_pnl(m) <= -self.sl:
                ctx.close_all(m, "SL")
            elif ctx.date >= self.exit_date and m >= self.mx:
                ctx.close_all(m, "time")
            return
        if m == self.me and ctx.date in self.plan:
            d, x = self.plan[ctx.date]
            es, k = [e for e in ctx.expiries if e > x], ctx.atm(m)
            if es and k is not None and ctx.open(es[0], k, "CE" if d > 0 else "PE", "B", 1, m, "r6"):
                self.exit_date = x


class LevelBuy(Strategy):
    """Live version of level_events (only data up to the current minute): buy 1 lot ATM in the bounce (touch) or
    continuation (break) direction, exit after `h` minutes or at the stop."""

    def __init__(self, kind, h, sl, five_only=False):
        self.kind, self.h, self.sl, self.five, self.until = kind, h, sl, five_only, None

    def on_day(self, ctx):
        self.touched, self.pending, self.until = {}, {}, None

    def on_minute(self, ctx, m):
        if ctx.legs:
            if ctx.open_pnl(m) <= -self.sl or m >= self.until:
                ctx.close_all(m, "exit")
            return
        if m < LV_FIRST or m > LV_LAST:
            return
        x, past = ctx.spot(m), ctx.spot(m - 30)
        if x is None or past is None:
            return
        sig = None
        lv = round(x / 100) * 100
        if abs(x - lv) <= TOUCH and abs(past - lv) >= APPROACH and lv not in self.touched and (not self.five or lv % 500 == 0):
            side = 1 if past > lv else -1
            self.touched[lv] = (m, side)
            sig = side if self.kind == "touch" else None
        if self.kind == "break":
            for l2, (m0, side) in list(self.touched.items()):
                if l2 not in self.pending and m - m0 <= 30 and side * (l2 - x) >= BREAK:
                    self.pending[l2] = True
                    sig = -side
        if sig is not None:
            es, k = [e for e in ctx.expiries if e > ctx.date], ctx.atm(m)
            if es and k is not None and ctx.open(es[0], k, "CE" if sig > 0 else "PE", "B", 1, m, "r6lv"):
                self.until = m + self.h


def step2(which, days, f, study):
    out = {}
    if which == "smirk":
        rows = {r["date"]: r for r in smirk_rows(days, f)}
        dates = sorted(days)
        nxt = {d: dates[i + 1] for i, d in enumerate(dates[:-1])}
        for name, g in study["smirk"].items():
            if not g.get("passed"):
                continue
            sig, tgt = name.split(" -> ")
            lo, hi = g["cuts"]
            sign = 1 if g["is"]["spread_bps"] > 0 else -1  # direction fixed by the in-sample sign
            plan = {}
            for d, r in rows.items():
                v = r.get(sig)
                if v is None or not (v >= hi or v <= lo) or d not in nxt:
                    continue
                dr = sign * (1 if v >= hi else -1)
                if tgt == "r_c2c":
                    plan[d] = (dr, nxt[d])
                elif tgt == "r_next_sess":
                    plan[nxt[d]] = (dr, nxt[d])
                else:
                    plan[d] = (dr, d)
            times = {"r_c2c": ("15:15", "15:15"), "r_next_sess": ("09:20", "15:15"), "r_am_pm": ("11:00", "15:15")}[tgt]
            for sl in (1000, 1500):
                nm = f"R6S {sig} {tgt} sl{sl}"
                r = run(SignalBuy(plan, *times, sl), days, f)
                print(line(nm, r), flush=True)
                out[nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
    else:
        for name, g in study["levels"].items():
            if not g.get("passed"):
                continue
            kind, h = name.split(" h")
            for five in (False, True):
                for sl in (1000, 1500):
                    nm = f"R6L {kind} h{h} {'l500' if five else 'l100'} sl{sl}"
                    r = run(LevelBuy(kind, int(h), sl, five), days, f)
                    print(line(nm, r), flush=True)
                    out[nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
    p = os.path.join(ROOT, "results/hunt/round6_risk_sim.json")
    old = json.load(open(p)) if os.path.exists(p) else {}
    old.update(out)
    json.dump(old, open(p, "w"))


def main():
    days, f = lib.load()
    sp = os.path.join(ROOT, "results/hunt/round6_risk_study.json")
    if "--step2" in sys.argv:
        step2(sys.argv[sys.argv.index("--step2") + 1], days, f, json.load(open(sp)))
        return
    srows = smirk_rows(days, f)
    study = {"smirk": {f"{s} -> {t}": quintile_gate(srows, s, t, b) for s, t, b in SMIRK_TESTS},
             "levels": level_gate(level_rows(days)), "smirk_days": len(srows)}
    for fam in ("smirk", "levels"):
        for k, v in study[fam].items():
            print(fam, k, "PASS" if v.get("passed") else "fail", {h: v.get(h) for h in ("is", "oos")})
    os.makedirs(os.path.dirname(sp), exist_ok=True)
    json.dump(study, open(sp, "w"), indent=1)


if __name__ == "__main__":
    main()
