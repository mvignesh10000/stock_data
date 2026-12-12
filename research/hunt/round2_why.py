#!/usr/bin/env python3
"""Round 2 diagnostics: why trader_gng and trader_trail_straddle lost here while their sources showed profits
(spec research/hunt/specs/round2_why_failed.md).

Part A, Gap-and-Go: the source config (ITM150, stop 30 %, trail 20 % armed at +5 %) at the audit's light costs
(0.1 %/side) on 2024-01..2026-11, matched trade by trade to the repo's earlier audit (results/audit_v9/gap_williams.json,
gap_and_go trades, +Rs 87.9k), then the same config at engine costs on 2024-26 and on 2021-23.
Part B, trailing straddle: the Quantsapp straddle (11:00, leg stop 30 %, 5-for-5 trail, exit 14:30) under
legs {naked, wings 300} x days {all, nonexp, exp} x costs {engine, none} x stop fill {engine +1 %, at the level},
reported on 2021-11..2023-12, 2024-01..2026-11 and Quantsapp's own window 2025-10-01..2026-09-30.
Usage: python3 research/hunt/round2_why.py [A] [B]   -> results/hunt/round2_why.json and printed tables
"""
import collections, itertools, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)
import trader_sim  # noqa: E402  (sets up the r13/sim import paths)
import engine  # noqa: E402
from trader_sim import GNG, TS, load, run  # noqa: E402

OUT = os.path.join(ROOT, "results/hunt/round2_why.json")
SLIP0, CHG0 = engine.slip, engine.charges
WINDOWS = {"2021-23": (0, 20231231), "2024-26": (20240101, 99999999), "qs_window": (20251001, 20260930)}


def costs(mode, stop_slip=0.01):
    engine.slip = {"engine": SLIP0, "light": lambda p: 0.001 * p, "none": lambda p: 0.0}[mode]
    engine.charges = CHG0 if mode != "none" else (lambda *a: 0.0)
    engine.STOP_SLIP = stop_slip


def summ(daily, trades_by_day, lo, hi):
    rows = [(d, p) for d, p, *_ in daily if lo <= d <= hi]
    n = sum(trades_by_day.get(d, 0) for d, _ in rows)
    net = sum(p for _, p in rows)
    return dict(trades=n, net=round(net), per_trade=round(net / n) if n else 0, worst_day=round(min((p for _, p in rows), default=0)))


def part_a(days, f):
    out = {}
    audit = [t for t in json.load(open(os.path.join(ROOT, "results/audit_v9/gap_williams.json")))
             ["spec costs (0.1%/side)"]["trades"] if t["type"] == "gap_and_go"]
    A = {t["date"]: t for t in audit}
    costs("light")
    r = run(GNG(itm=150, sl=30), days, f, date_from=20240101)
    S = {l.entry_date: l for l in r["trades"] if l.tag == "gng"}
    both = sorted(set(A) & set(S))
    g = lambda l: (l.exit - l.entry) * engine.LOT  # gross Rs incl. slippage, before charges
    yearly = lambda xs: {y: round(sum(v for d, v in xs if d // 10000 == y)) for y in (2024, 2025, 2026)}
    out["match"] = dict(
        audit_trades=len(A), sim_trades=len(S), both=len(both),
        same_side=sum(A[d]["opt"] == S[d].opt for d in both), same_strike=sum(A[d]["strike"] == S[d].strike for d in both),
        same_exit_reason=sum(A[d]["reason"] == S[d].why for d in both),
        mean_entry_diff=round(sum(S[d].entry - A[d]["entry"] for d in both) / max(len(both), 1), 2),
        audit_net_on_both=round(sum(A[d]["net"] for d in both)), sim_gross_on_both=round(sum(g(S[d]) for d in both)),
        audit_net_only_audit=round(sum(A[d]["net"] for d in set(A) - set(S))),
        sim_gross_only_sim=round(sum(g(S[d]) for d in set(S) - set(A))),
        audit_yearly=yearly([(d, t["net"]) for d, t in A.items()]), sim_gross_yearly=yearly([(d, g(l)) for d, l in S.items()]),
        only_audit=[dict(date=d, gap=A[d]["gap_pct"], opt=A[d]["opt"], entry_time=A[d]["entry_time"], net=round(A[d]["net"]))
                    for d in sorted(set(A) - set(S))[:20]],
        only_sim=[dict(date=d, opt=S[d].opt, entry_m=S[d].entry_m, gross=round(g(S[d]))) for d in sorted(set(S) - set(A))[:20]],
        biggest_diffs=sorted(({"date": d, "audit_net": round(A[d]["net"]), "sim_gross": round(g(S[d])),
                               "audit": [A[d]["entry"], A[d]["exit"], A[d]["reason"], A[d]["exit_time"]],
                               "sim": [round(S[d].entry, 2), round(S[d].exit or 0, 2), S[d].why, S[d].exit_m]} for d in both),
                             key=lambda x: -abs(x["audit_net"] - x["sim_gross"]))[:15])
    for mode in ("light", "engine"):
        costs(mode)
        r = run(GNG(itm=150, sl=30), days, f)
        tbd = collections.Counter(l.entry_date for l in r["trades"])
        out[f"source_{mode}"] = {w: summ(r["daily"], tbd, *rng) for w, rng in WINDOWS.items()}
    costs("engine")
    return out


def part_b(days, f):
    out = {}
    for w, dd, mode, ss in itertools.product((0, 300), ("all", "nonexp", "exp"), ("engine", "none"), (0.01, 0.0)):
        costs(mode, ss)
        r = run(TS(entry="11:00", sl=30, step=5, w=w, exit_="14:30", days=dd), days, f)
        tbd = collections.Counter(l.entry_date for l in r["trades"] if l.tag == "short")
        tbd = {d: 1 for d in tbd}  # one straddle per day
        name = f"TS w{w} {dd} cost-{mode} stopslip{ss}"
        out[name] = {win: summ(r["daily"], tbd, *rng) for win, rng in WINDOWS.items()}
        print(name, out[name], flush=True)
    costs("engine")
    return out


if __name__ == "__main__":
    parts = [a for a in sys.argv[1:] if a in ("A", "B")] or ["A", "B"]
    res = json.load(open(OUT)) if os.path.exists(OUT) else {}
    days, f = load()
    if "A" in parts:
        res["A_gap_and_go"] = part_a(days, f)
        print(json.dumps(res["A_gap_and_go"], indent=1), flush=True)
    if "B" in parts:
        res["B_trail_straddle"] = part_b(days, f)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, "w"), indent=1)
