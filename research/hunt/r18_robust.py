#!/usr/bin/env python3
"""Round 18 robustness for the tests that pass Gate S or have q < 0.10 (post-hoc, can only remove survivors; disclosed in the leaderboard).
Variants: A spec; B within-period, within-dte demeaning of factor and target; C entry delayed 5 minutes (factor known at 09:20 / 15:20, trade at 09:25 / 15:25);
D = B + C; E partial rank correlation controlling ln IV, ln VIX, |gap|/ATR (ranks, OLS). Also the single-side frictionless Rs of the tercile that the sign of rho points to."""
import json, os, sys
import numpy as np, polars as pl
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from r18_scan import rho_p, IS_END, cost, ROOT
from scipy.stats import rankdata, t as tdist

p = pl.read_parquet(f"{ROOT}/data/hunt/r18/panel.parquet").with_columns(pl.col("dte").clip(0, 5).alias("dtec"))
res = json.load(open(f"{ROOT}/results/hunt/round18_factor_map.json"))["rows"]
sel = [r for r in res if r["gate_S"] or r["q"] < 0.10]


def within(d, v, cell):
    """demean v by (period, cell) means, period = IS / OOS"""
    out = np.array(v, float)
    per = d > IS_END
    for a in (False, True):
        for c in np.unique(cell):
            m = (per == a) & (cell == c) & ~np.isnan(out)
            if m.sum() > 3:
                out[m] -= out[m].mean()
    return out


def is_demean(d, v, cells):
    """residual on IS cell mean (spec rule)"""
    out = np.array(v, float)
    keys = [tuple(c) for c in cells]
    ism = {}
    for k, vv, dd in zip(keys, out, d):
        if dd <= IS_END and not np.isnan(vv):
            ism.setdefault(k, []).append(vv)
    mu = {k: np.mean(v) for k, v in ism.items()}
    return np.array([vv - mu.get(k, 0) for k, vv in zip(keys, out)])


def partial(x, y, ctrl):
    m = ~np.isnan(x) & ~np.isnan(y) & ~np.isnan(ctrl).any(1)
    rx, ry = rankdata(x[m]), rankdata(y[m])
    Z = np.column_stack([np.ones(m.sum())] + [rankdata(ctrl[m][:, j]) for j in range(ctrl.shape[1])])
    bx = np.linalg.lstsq(Z, rx, rcond=None)[0]; by = np.linalg.lstsq(Z, ry, rcond=None)[0]
    e1, e2 = rx - Z @ bx, ry - Z @ by
    r = np.corrcoef(e1, e2)[0, 1]; n = m.sum(); t = r * np.sqrt((n - Z.shape[1] - 1) / (1 - r * r))
    return r, 2 * tdist.sf(abs(t), n - Z.shape[1] - 1)


out = []
print("test      | A_IS    A_OOS | B_IS    B_OOS | C_IS    C_OOS | D_IS    D_OOS | E_IS(p)       E_OOS(p)     | side: Rs IS / OOS (n) and delayed-entry Rs")
for r in sel:
    f, tg = r["factor"], r["target"]
    if tg == "Y3":
        continue
    tt = 0 if tg == "Y1" else 1
    df = p.filter((pl.col("tt") == tt)).drop_nulls([f, "ret"])
    if tg == "Y2":
        df = df.filter(pl.col("dte") >= 1)
    d = df["d"].to_numpy(); x = df[f].to_numpy().astype(float)
    cells = df.select("dtec").to_numpy() if tg == "Y1" else df.select("dtec", "ngap").to_numpy()
    cellid = np.array([hash(tuple(c)) for c in cells])
    y_a = is_demean(d, df["ret"].to_numpy(), cells)
    y_c = is_demean(d, df["ret_d"].to_numpy(), cells)
    xb = within(d, x, cellid); yb = within(d, df["ret"].to_numpy(), cellid); yd = within(d, df["ret_d"].to_numpy(), cellid)
    isr, oo = d <= IS_END, d > IS_END
    def pr(xx, yy):
        a = rho_p(xx[isr], yy[isr]); b = rho_p(xx[oo], yy[oo]); return f"{a[0]:+.3f} {b[0]:+.3f}", (a[0], a[1], b[0], b[1])
    sA, vA = pr(x, y_a); sB, vB = pr(xb, yb); sC, vC = pr(x, y_c); sD, vD = pr(xb, yd)
    ctrl = np.column_stack([np.log(df["iv"].to_numpy()), np.log(df["vix_now"].to_numpy()), df["absgap"].to_numpy() / df["atr14"].to_numpy()])
    cE = ctrl if f not in ("V3", "R1", "V4") else ctrl  # same controls for all; ln IV is the point for the IV-ratio factors
    eI = partial(x[isr], y_a[isr], cE[isr]); eO = partial(x[oo], y_a[oo], cE[oo])
    # single side: sell the top tercile if rho < 0 (the straddle return falls with the factor), buy it if rho > 0; tercile cuts from IS
    lo, hi = np.nanpercentile(x[isr], [100 / 3, 200 / 3])
    sgn = np.sign(r["rho_is"]); sel_m = (x >= hi) if sgn > 0 else (x <= lo)  # the side expected to win: top for rho>0 (buy), bottom for rho>0 (sell)... see below
    # long straddle wins when the factor is high if rho > 0, so buy top; if rho < 0, buy bottom (equivalently sell top)
    buy = (x >= hi) if sgn > 0 else (x <= lo); sell = (x <= lo) if sgn > 0 else (x >= hi)
    rs, rsd = df["rs"].to_numpy(), df["rs_d"].to_numpy()
    def side(m, period, v, sign):
        k = m & period & ~np.isnan(v); return sign * np.nanmean(v[k]), int(k.sum())
    b_is, bn = side(buy, isr, rs, 1); b_oo, bo = side(buy, oo, rs, 1); s_is, sn = side(sell, isr, rs, -1); s_oo, so = side(sell, oo, rs, -1)
    bd_is = side(buy, isr, rsd, 1)[0]; bd_oo = side(buy, oo, rsd, 1)[0]; sd_is = side(sell, isr, rsd, -1)[0]; sd_oo = side(sell, oo, rsd, -1)[0]
    c = float(np.nanmean(cost(df["strad"].to_numpy(), df["strad"].to_numpy() * (1 + df["ret"].to_numpy()))))
    print(f"{f} {tg} S{int(r['gate_S'])} | {sA} | {sB} | {sC} | {sD} | {eI[0]:+.3f}({eI[1]:.3f}) {eO[0]:+.3f}({eO[1]:.3f}) | buy {b_is:+.0f}/{b_oo:+.0f} ({bn}/{bo}) sell {s_is:+.0f}/{s_oo:+.0f} ({sn}/{so}); delayed buy {bd_is:+.0f}/{bd_oo:+.0f} sell {sd_is:+.0f}/{sd_oo:+.0f}; cost {c:.0f}")
    out.append(dict(factor=f, target=tg, A=vA, B=vB, C=vC, D=vD, E_is=eI, E_oos=eO, buy=[b_is, b_oo, bn, bo], sell=[s_is, s_oo, sn, so], buy_delayed=[bd_is, bd_oo], sell_delayed=[sd_is, sd_oo], cost=c))
json.dump(out, open(f"{ROOT}/results/hunt/round18_robust.json", "w"), indent=1, default=float)
