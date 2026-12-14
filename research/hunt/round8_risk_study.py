#!/usr/bin/env python3
"""Round 8 risk studies (research/hunt/specs/round8_carry_sentiment.md, round8_heavyweight_lead.md). NIFTY only.

carry: the forward that the options quote, F = median over 3 strikes near spot of (K + C - P), on the nearest expiry at
       least 5 calendar days away, read at 09:20, 12:30 and 15:15. c = ln(F/S) / T, annualised %. Its slow part (level and
       day-on-day change) is tested as a sentiment gauge for later index returns. No stock data needed.
lead:  15 heavyweight NIFTY stocks (1-min closes from Upstox historical) vs the index: divergence since the open and the
       15-minute lead, at 10 checkpoints 10:00..14:30, against the index move after the checkpoint.

  python3 research/hunt/round8_risk_study.py --fetch          # lead only: 1-min stock closes -> data/hunt/stocks1m/*.csv
  python3 research/hunt/round8_risk_study.py                  # Step 1 gates -> results/hunt/round8_risk_study.json
  python3 research/hunt/round8_risk_study.py --step2 carry|lead   # only for a gate that passed -> results/hunt/round8_risk_sim.json
"""
import csv, datetime as dt, gzip, json, math, os, ssl, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "r13"))
import lib  # noqa: E402
from lib import run, line, IDX, Strategy  # noqa: E402
from round6_risk_study import SPLIT, welch, spot, quintile_gate, SignalBuy  # noqa: E402

ROOT = os.path.join(HERE, "..", "..")
STOCK_DIR = os.path.join(ROOT, "data/hunt/stocks1m")
M920, M1230, M1515 = IDX("09:20"), IDX("12:30"), IDX("15:15")
Z_N = 60
HEAVY = ("HDFCBANK", "RELIANCE", "ICICIBANK", "INFY", "BHARTIARTL", "TCS", "LT", "ITC", "KOTAKBANK", "AXISBANK",
         "SBIN", "HINDUNILVR", "BAJFINANCE", "M&M", "SUNPHARMA")
CPS = [IDX(f"{h:02d}:{mm:02d}") for h in range(10, 15) for mm in (0, 30)]  # 10:00 .. 14:30


def bp(a, b):
    return None if a is None or b is None or a <= 0 else (b / a - 1) * 1e4


def caldays(d, e):
    f = lambda x: dt.date(x // 10000, x // 100 % 100, x % 100)  # noqa: E731
    return (f(e) - f(d)).days


# ---------------------------------------------------------------- carry study
def carry(day, d, m):
    """Annualised implied carry (%) of the nearest expiry >= 5 calendar days away, or None. -> (carry, expiry)."""
    S = spot(day, m)
    es = [e for e in sorted(day["chains"]) if caldays(d, e) >= 5]
    if S is None or not es:
        return None, None
    e = es[0]
    ch = day["chains"][e]
    ks = [int(k) for k in ch["strikes"]]
    k0 = int(round(S / 50) * 50)
    fs = []
    for K in (k0 - 50, k0, k0 + 50):
        if K in ks:
            c, p = float(ch["c"][0, ks.index(K), m]), float(ch["c"][1, ks.index(K), m])
            if c == c and p == p and c > 0 and p > 0:
                fs.append(K + c - p)
    if len(fs) < 2:
        return None, e
    F = sorted(fs)[len(fs) // 2]
    T = (caldays(d, e) + (375 - m) / 375 * 6.25 / 24) / 365
    return math.log(F / S) / T * 100, e


def carry_rows(days):
    dates = sorted(days)
    rows = []
    for i, d in enumerate(dates):
        day = days[d]
        row = {"date": d}
        for tag, m in (("0920", M920), ("1230", M1230), ("1515", M1515)):
            row[f"c{tag}"], row[f"e{tag}"] = carry(day, d, m)
        nxt = days.get(dates[i + 1]) if i + 1 < len(dates) else None
        s0, s1, s2 = spot(day, M1230 + 1), spot(day, M1515), spot(day, M1515)
        n0, n2 = (spot(nxt, M920), spot(nxt, M1515)) if nxt is not None else (None, None)
        row.update(r_pm=bp(s0, s1), r_gap=bp(s2, n0), r_c2c=bp(s2, n2), r_next_sess=bp(n0, n2))
        rows.append(row)
    hist = []
    for j, row in enumerate(rows):
        v = row["c1515"]
        row["z_c"] = None
        if v is not None and len(hist) >= 20:
            h = hist[-Z_N:]
            mu = sum(h) / len(h)
            sd = math.sqrt(sum((x - mu) ** 2 for x in h) / (len(h) - 1))
            row["z_c"] = (v - mu) / sd if sd else None
        prev = rows[j - 1] if j else None
        same = prev is not None and prev["c1515"] is not None and prev["e1515"] == row["e1515"]
        row["d_c"] = v - prev["c1515"] if v is not None and same else None
        a, b = row["c0920"], row["c1230"]
        row["i_c"] = b - a if a is not None and b is not None and row["e0920"] == row["e1230"] else None
        if v is not None:
            hist.append(v)
    return rows


CARRY_TESTS = [(s, t, 25) for s in ("z_c", "d_c") for t in ("r_gap", "r_c2c", "r_next_sess")] + [("i_c", "r_pm", 8)]


# ---------------------------------------------------------------- heavyweight lead study
def fetch():
    """1-min closes of HEAVY from Upstox historical v3 (read-only GET), Jan 2022 .. today, one month per request."""
    ctx = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE"))
    hdr = {"Accept": "application/json"}
    if os.environ.get("UPSTOX_ACCESS_TOKEN"):
        hdr["Authorization"] = "Bearer " + os.environ["UPSTOX_ACCESS_TOKEN"]
    get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=hdr), context=ctx, timeout=60).read()  # noqa: E731
    master = json.loads(gzip.decompress(get("https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz")))
    keys = {r["trading_symbol"]: r["instrument_key"] for r in master
            if r.get("segment") == "NSE_EQ" and r.get("instrument_type") == "EQ" and r.get("trading_symbol") in HEAVY}
    os.makedirs(STOCK_DIR, exist_ok=True)
    today = dt.date.today()
    for sym in HEAVY:
        if sym not in keys:
            print("no instrument key for", sym)
            continue
        out, a = [], dt.date(2022, 1, 1)
        while a <= today:
            b = min((a.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1), today)
            u = (f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(keys[sym], safe='')}/minutes/1/"
                 f"{b.isoformat()}/{a.isoformat()}")
            try:
                out += [(c[0], c[4]) for c in json.loads(get(u))["data"]["candles"]]
            except Exception as ex:  # one bad month is reported, not fatal
                print(sym, a, "failed:", ex)
            time.sleep(0.25)
            a = b + dt.timedelta(days=1)
        with open(os.path.join(STOCK_DIR, sym.replace("&", "_") + ".csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(("ts", "close"))
            w.writerows(sorted(set(out)))
        print(sym, len(out), "bars")


def load_stocks():
    """-> {date: {sym: [375 closes, nan where missing]}} from data/hunt/stocks1m/*.csv (ts like 2025-01-02T09:15:00+05:30)."""
    out = {}
    for fn in sorted(os.listdir(STOCK_DIR)):
        sym = fn[:-4]
        for r in csv.DictReader(open(os.path.join(STOCK_DIR, fn))):
            ts = r["ts"]
            d, m = int(ts[:10].replace("-", "")), int(ts[11:13]) * 60 + int(ts[14:16]) - 555
            if 0 <= m < 375:
                out.setdefault(d, {}).setdefault(sym, [float("nan")] * 375)[m] = float(r["close"])
    return out


def lead_rows(days, stocks):
    rows = []
    for d in sorted(days):
        st = stocks.get(d)
        if not st or len(st) < 12:
            continue
        S = [float(v) for v in days[d]["spot"][:, 3]]
        for m in CPS:
            rs, r15 = [], []
            for c in st.values():
                if all(x == x for x in (c[0], c[m], c[m - 15])):
                    rs.append((c[m] / c[0] - 1) * 1e4)
                    r15.append((c[m] / c[m - 15] - 1) * 1e4)
            ix, ix15 = bp(S[0], S[m]), bp(S[m - 15], S[m])
            if len(rs) < 12 or ix is None or ix15 is None:
                continue
            fwd = lambda h: bp(S[m + 1], S[min(m + 1 + h, M1515)]) if m + 1 < M1515 else None  # noqa: E731
            rows.append({"date": d, "m": m, "div": sum(rs) / len(rs) - ix, "lead15": sum(r15) / len(r15) - ix15,
                         "share_up": sum(x > 0 for x in rs) / len(rs), "t15": fwd(15), "t30": fwd(30),
                         "t_eod": bp(S[m + 1], S[M1515])})
    return rows


LEAD_TESTS = [("div", "t30"), ("div", "t_eod"), ("lead15", "t15"), ("lead15", "t30")]


def clustered_gate(rows, sig, tgt, bar=8):
    """Quintile cuts on in-sample (day, checkpoint) readings; spread of per-day mean target, top vs bottom (day-clustered)."""
    ins = sorted(r[sig] for r in rows if r["date"] < SPLIT and r[tgt] is not None)
    if len(ins) < 250:
        return dict(n_is=len(ins), passed=False)
    lo, hi = ins[len(ins) // 5], ins[4 * len(ins) // 5]
    out = {"cuts": [lo, hi]}
    for h, sel in (("is", lambda d: d < SPLIT), ("oos", lambda d: d >= SPLIT)):
        top, bot = {}, {}
        for r in rows:
            if sel(r["date"]) and r[tgt] is not None:
                if r[sig] >= hi:
                    top.setdefault(r["date"], []).append(r[tgt])
                elif r[sig] <= lo:
                    bot.setdefault(r["date"], []).append(r[tgt])
        a = [sum(v) / len(v) for v in top.values()]
        b = [sum(v) / len(v) for v in bot.values()]
        spread, t = welch(a, b)
        out[h] = dict(spread_bps=spread, t=t, days_top=len(a), days_bot=len(b))
    i, o = out["is"], out["oos"]
    out["passed"] = bool(i["spread_bps"] is not None and o["spread_bps"] is not None and abs(i["spread_bps"]) >= bar
                         and abs(i["t"] or 0) >= 2.5 and i["spread_bps"] * o["spread_bps"] > 0
                         and abs(o["spread_bps"]) >= abs(i["spread_bps"]) / 2)
    return out


class CheckpointBuy(Strategy):
    """Buy 1 lot ATM (CE if dir > 0 else PE) on the first expiry after today, the minute after the planned checkpoint;
    `plan` maps date -> (checkpoint minute, dir, hold minutes or None for 15:15); whole-position stop `sl` Rs."""

    def __init__(self, plan, sl):
        self.plan, self.sl, self.until = plan, sl, None

    def on_minute(self, ctx, m):
        if ctx.legs:
            if ctx.open_pnl(m) <= -self.sl or m >= self.until:
                ctx.close_all(m, "exit")
            return
        p = self.plan.get(ctx.date)
        if p and m == p[0] + 1:
            es, k = [e for e in ctx.expiries if e > ctx.date], ctx.atm(m)
            if es and k is not None and ctx.open(es[0], k, "CE" if p[1] > 0 else "PE", "B", 1, m, "r8lead"):
                self.until = min(m + p[2], M1515) if p[2] else M1515


# ---------------------------------------------------------------- step 2 and main
def save_sim(out):
    p = os.path.join(ROOT, "results/hunt/round8_risk_sim.json")
    old = json.load(open(p)) if os.path.exists(p) else {}
    old.update(out)
    json.dump(old, open(p, "w"))


def step2(which, days, study):
    out = {}
    dates = sorted(days)
    nxt = {d: dates[i + 1] for i, d in enumerate(dates[:-1])}
    rows = carry_rows(days) if which == "carry" else lead_rows(days, load_stocks())
    for name, g in study[which].items():
        if not g.get("passed"):
            continue
        sig, tgt = name.split(" -> ")
        lo, hi = g["cuts"]
        sign = 1 if g["is"]["spread_bps"] > 0 else -1  # direction fixed by the in-sample sign
        plan = {}
        for r in rows:
            v, d = r[sig], r["date"]
            if v is None or not (v >= hi or v <= lo):
                continue
            dr = sign * (1 if v >= hi else -1)
            if which == "lead":
                plan.setdefault(d, (r["m"], dr, {"t15": 15, "t30": 30, "t_eod": None}[tgt]))  # first signal of the day
            elif d in nxt:
                plan[{"r_next_sess": nxt[d]}.get(tgt, d)] = (dr, d if tgt == "r_pm" else nxt[d])
        for sl in (1000, 1500):
            nm = f"R8{which[0].upper()} {sig} {tgt} sl{sl}"
            if which == "lead":
                strat = CheckpointBuy(plan, sl)
            else:
                times = {"r_gap": ("15:15", "09:20"), "r_c2c": ("15:15", "15:15"), "r_next_sess": ("09:20", "15:15"),
                         "r_pm": ("12:31", "15:15")}[tgt]
                strat = SignalBuy(plan, *times, sl)
            r = run(strat, days, lib.load()[1])
            print(line(nm, r), flush=True)
            out[nm] = [[d, round(p, 1), round(mg)] for d, p, mg, _ in r["daily"]]
    save_sim(out)


def main():
    if "--fetch" in sys.argv:
        fetch()
        return
    days, _ = lib.load()
    sp = os.path.join(ROOT, "results/hunt/round8_risk_study.json")
    if "--step2" in sys.argv:
        step2(sys.argv[sys.argv.index("--step2") + 1], days, json.load(open(sp)))
        return
    crows = carry_rows(days)
    study = {"carry": {f"{s} -> {t}": quintile_gate(crows, s, t, b) for s, t, b in CARRY_TESTS},
             "carry_days": sum(r["c1515"] is not None for r in crows)}
    if os.path.isdir(STOCK_DIR) and os.listdir(STOCK_DIR):
        lrows = lead_rows(days, load_stocks())
        study["lead"] = {f"{s} -> {t}": clustered_gate(lrows, s, t) for s, t in LEAD_TESTS}
        study["lead_days"] = len({r["date"] for r in lrows})
    else:
        study["lead"] = {}
        print("lead: no stock data in data/hunt/stocks1m (run --fetch first); lead study NOT RUN")
    for fam in ("carry", "lead"):
        for k, v in study[fam].items():
            print(fam, k, "PASS" if v.get("passed") else "fail", {h: v.get(h) for h in ("is", "oos")})
    os.makedirs(os.path.dirname(sp), exist_ok=True)
    json.dump(study, open(sp, "w"), indent=1)


if __name__ == "__main__":
    main()
