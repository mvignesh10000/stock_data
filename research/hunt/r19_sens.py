#!/usr/bin/env python3
"""Round 19 cost sensitivity for the R5-based overnight series: frictionless, statutory only, half slippage, spec slippage (OOS, 2025-01..2026-11-09)."""
import os, sys, numpy as np, polars as pl
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r19_models as m
from r18_panel import load_quotes
q_ = load_quotes(mins=(5, 365))
q = {(d, mm, e, k, c): px for d, mm, e, k, c, px in zip(q_["d"].to_list(), q_["m"].to_list(), q_["exp"].to_list(), q_["strike"].to_list(), q_["cp"].to_list(), q_["px"].to_list())}
p = m.feature_frame(1)
print("variant                       series        n   mean Rs   net %/mo   worst   win")
for nm, slip_pct, stat in (("frictionless", 0.0, False), ("statutory only", 0.0, True), ("half slippage 0.25 %", 0.0025, True), ("spec slippage 0.5 %", 0.005, True)):
    m.SLIP_PCT, m.STATUTORY = slip_pct, stat
    tr = m.build_trades(p, q); pp = p.filter(pl.col("d").is_in(list(tr))).sort("d"); dl = pp["d"].to_list()
    first = dl[m.WARM]
    for kd in ("M0", "M1", "M2"):
        sig = np.ones(pp.height, bool) if kd == "M0" else m.sell_signals(pp, kd)
        for w in (400, 800):
            days = [d for d, s in zip(dl, sig) if s and d >= first and w in tr[d] and d > m.IS_END and d <= m.LAKE_END]
            v = np.array([tr[d][w][0] for d in days]); mo = m.months(min(x for x in dl if x > m.IS_END and x <= m.LAKE_END), max(x for x in dl if x > m.IS_END and x <= m.LAKE_END))
            print(f"{nm:26s} ON_{kd}_w{w}  {len(v):4d} {v.mean():+8.0f} {v.sum()/mo/1e3:+8.2f}%  {v.min():+8.0f} {np.mean(v>0):.2f}")
