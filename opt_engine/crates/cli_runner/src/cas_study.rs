//! `cas-study`: the closing auction session (CAS) for F&O stocks, live on NSE and BSE from 3-Aug-2026.
//! Continuous trading in F&O stocks stops at 15:15, the auction runs to 15:35, and the official index close (also the
//! expiry settlement value) is built from the auction prices. Index options keep trading, so from 15:15 the printed
//! index is frozen and only options and futures move. Everything below uses the 15:14 -> 15:29 window:
//! - `auction`: the index move over the window read from the options (median of K + C - P over 3 strikes fixed at
//!   the start), in bps. `frozen` = share of days whose printed index did not move between 15:16 and 15:29.
//! - drift arms: buy the ATM call / put, or the call / put debit spread 2 steps wide, at the 15:14 close, sell at 15:29.
//! - freeze arms: sell the iron fly (short ATM straddle, wings 2 steps out) or the iron condor (shorts 1 step out,
//!   wings 3 steps out) at the 15:16 close; buy it back at 15:29 (`mkt`), or on expiry days value it at intrinsic
//!   against the 15:29 synthetic index (`settle`, entry costs only, plus STT on exercised long legs). `long_` arms
//!   are the same structures bought instead of sold.
//! Regimes: `pre` = --ctrl-from .. the day before the CAS start, `post` = from 2026-08-03; `post_h1` before --half,
//! `post_h2` from it, `post_x1w` without the first five CAS sessions. Groups: `exp` (expiry day) and `non`.
//! Money is ₹ per lot after slippage and costs.

use core_types::TradingDayData;
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use strategy_api::algotest::hhmm_to_idx;
use strategy_api::MarketView;

pub const CAS: u32 = 20260803;
const STT: f64 = 0.0015;
const FEES: f64 = 0.0006;
const BROKERAGE: f64 = 20.0;

type Leg = (u32, bool, i32); // strike, is_call, signed quantity (+ = long)

/// Close with volume at minute m, or up to 3 minutes before it.
pub(crate) fn px(day: &TradingDayData, k: u32, c: bool, m: usize) -> Option<f64> {
    (m.saturating_sub(3)..=m)
        .rev()
        .find_map(|j| day.bar(k, c, j).filter(|b| b.volume > 0 && b.close > 0.0))
        .map(|b| b.close as f64)
}

fn step(day: &TradingDayData, k: u32, n: i64) -> Option<u32> {
    let s = k as i64 + n * day.strike_step as i64;
    (s > 0 && day.strike_index(s as u32).is_some()).then_some(s as u32)
}

/// Listed strike spacing around k in cache steps: a SENSEX cache built with --step 50 has quotes only every 100 points.
fn mult(day: &TradingDayData, k: u32, m: usize) -> i64 {
    (1..=4)
        .find(|&j| {
            [j, -j].iter().any(|&n| {
                step(day, k, n).is_some_and(|s| {
                    px(day, s, true, m).is_some() || px(day, s, false, m).is_some()
                })
            })
        })
        .unwrap_or(1)
}

/// The synthetic ATM strike at minute m and its two listed neighbours.
pub(crate) fn synth_strikes(day: &TradingDayData, m: usize) -> Vec<u32> {
    let k = MarketView::new(day, m).atm_by_synthetic();
    let j = mult(day, k, m);
    (-1..=1).filter_map(|n| step(day, k, n * j)).collect()
}

/// Official closes from a CSV of `date,close` lines (YYYYMMDD or YYYY-MM-DD); other lines are skipped.
pub fn read_official(path: Option<&str>) -> HashMap<u32, f64> {
    let Some(p) = path else { return HashMap::new() };
    std::fs::read_to_string(p)
        .expect("read --official")
        .lines()
        .filter_map(|l| {
            let mut it = l.split(',');
            let d = it.next()?.trim().replace('-', "").parse::<u32>().ok()?;
            let c = it.next()?.trim().parse::<f64>().ok()?;
            Some((d, c))
        })
        .collect()
}

/// Slope of y on x with a Newey-West t (Bartlett, `lag`), and the top-minus-bottom quintile mean of y with a Welch t.
fn rev_stat(xy: &[(f64, f64)], lag: usize) -> Value {
    let n = xy.len();
    if n < 3 {
        return json!({"n": n});
    }
    let nf = n as f64;
    let (mx, my) = (
        xy.iter().map(|p| p.0).sum::<f64>() / nf,
        xy.iter().map(|p| p.1).sum::<f64>() / nf,
    );
    let sxx: f64 = xy.iter().map(|p| (p.0 - mx).powi(2)).sum();
    let b = xy.iter().map(|p| (p.0 - mx) * (p.1 - my)).sum::<f64>() / sxx;
    let u: Vec<f64> = xy
        .iter()
        .map(|p| (p.0 - mx) * ((p.1 - my) - b * (p.0 - mx)))
        .collect();
    let mut sv: f64 = u.iter().map(|v| v * v).sum();
    for l in 1..=lag.min(n - 1) {
        let w = 1.0 - l as f64 / (lag as f64 + 1.0);
        sv += 2.0 * w * (l..n).map(|t| u[t] * u[t - l]).sum::<f64>();
    }
    let t_nw = if sv > 0.0 { b / (sv.sqrt() / sxx) } else { 0.0 };
    let mut s = xy.to_vec();
    s.sort_by(|a, b| a.0.total_cmp(&b.0));
    let q = (n / 5).max(1);
    let lo: Vec<f64> = s[..q].iter().map(|p| p.1).collect();
    let hi: Vec<f64> = s[n - q..].iter().map(|p| p.1).collect();
    let mv = |v: &[f64]| {
        let k = v.len() as f64;
        let m = v.iter().sum::<f64>() / k;
        (
            k,
            m,
            if k > 1.0 {
                v.iter().map(|x| (x - m).powi(2)).sum::<f64>() / (k - 1.0)
            } else {
                0.0
            },
        )
    };
    let ((nh, mh, vh), (nl, ml, vl)) = (mv(&hi), mv(&lo));
    let se = (vh / nh + vl / nl).sqrt();
    let r = |v: f64| (v * 100.0).round() / 100.0;
    json!({"n": n, "beta": r(b), "t_nw": r(t_nw), "q5_minus_q1_bps": r(mh - ml), "t_q": r(if se > 0.0 { (mh - ml) / se } else { 0.0 })})
}

/// Synthetic index at minute m: median of K + C - P over `ks`.
pub(crate) fn synth(day: &TradingDayData, ks: &[u32], m: usize) -> Option<f64> {
    let mut v: Vec<f64> = ks
        .iter()
        .filter_map(|&k| Some(k as f64 + px(day, k, true, m)? - px(day, k, false, m)?))
        .collect();
    if v.is_empty() {
        return None;
    }
    v.sort_by(|a, b| a.total_cmp(b));
    Some(v[v.len() / 2])
}

fn intrinsic(k: u32, c: bool, s: f64) -> f64 {
    if c {
        (s - k as f64).max(0.0)
    } else {
        (k as f64 - s).max(0.0)
    }
}

fn slip(p: f64, sp: f64) -> f64 {
    if sp <= 0.0 {
        0.0
    } else {
        (p * sp).max(0.05)
    }
}

/// Cash in points (+ = received) for opening (`open`) or closing the legs at minute m, plus turnover and sold premium.
fn fill(
    day: &TradingDayData,
    legs: &[Leg],
    m: usize,
    open: bool,
    sp: f64,
) -> Option<(f64, f64, f64)> {
    let (mut cash, mut turn, mut sold) = (0.0, 0.0, 0.0);
    for &(k, c, q) in legs {
        let p = px(day, k, c, m)?;
        let buy = (q > 0) == open;
        let eff = if buy {
            p + slip(p, sp)
        } else {
            p - slip(p, sp)
        };
        let n = q.unsigned_abs() as f64;
        cash += if buy { -eff } else { eff } * n;
        turn += eff * n;
        if !buy {
            sold += eff * n;
        }
    }
    Some((cash, turn, sold))
}

/// One trade: (₹ per lot after costs, ₹ at risk). `settle_at` values the legs at intrinsic against that index instead
/// of buying them back at minute x.
pub(crate) fn trade(
    day: &TradingDayData,
    legs: &[Leg],
    e: usize,
    x: usize,
    settle_at: Option<f64>,
    lot: f64,
    sp: f64,
) -> Option<(f64, f64)> {
    let (c0, t0, s0) = fill(day, legs, e, true, sp)?;
    let mut cost = BROKERAGE * legs.len() as f64 + lot * (FEES * t0 + STT * s0);
    let c1 = match settle_at {
        Some(s) => {
            let mut v = 0.0;
            for &(k, c, q) in legs {
                let i = intrinsic(k, c, s) * q as f64;
                if q > 0 {
                    cost += lot * STT * i;
                }
                v += i;
            }
            v
        }
        None => {
            let (c1, t1, s1) = fill(day, legs, x, false, sp)?;
            cost += BROKERAGE * legs.len() as f64 + lot * (FEES * t1 + STT * s1);
            c1
        }
    };
    // Risk: the debit for a long position; for a credit structure, the widest wing gap less the credit.
    let risk = if c0 < 0.0 {
        -c0
    } else {
        let w = legs
            .iter()
            .filter(|l| l.2 < 0)
            .filter_map(|s| {
                legs.iter()
                    .filter(|l| l.2 > 0 && l.1 == s.1)
                    .map(|l| (l.0 as f64 - s.0 as f64).abs())
                    .min_by(|a, b| a.total_cmp(b))
            })
            .fold(0.0, f64::max);
        (w - c0).max(0.0)
    };
    Some((lot * (c0 + c1) - cost, lot * risk))
}

fn stat(xs: &[(u32, f64)], money: bool) -> Value {
    let n = xs.len() as f64;
    if n == 0.0 {
        return json!({"n": 0});
    }
    let mu = xs.iter().map(|x| x.1).sum::<f64>() / n;
    let var = if n > 1.0 {
        xs.iter().map(|x| (x.1 - mu).powi(2)).sum::<f64>() / (n - 1.0)
    } else {
        0.0
    };
    let t = if var > 0.0 {
        mu / (var / n).sqrt()
    } else {
        0.0
    };
    let r = |v: f64| (v * 100.0).round() / 100.0;
    let pos = xs.iter().filter(|x| x.1 > 0.0).count() as f64 / n;
    let worst = xs.iter().map(|x| x.1).fold(f64::MAX, f64::min);
    let mut o = json!({"n": n, "mean": r(mu), "t": r(t), "pos": r(pos), "worst": r(worst)});
    if money {
        let months: BTreeSet<u32> = xs.iter().map(|x| x.0 / 100).collect();
        o["rs_per_month"] = json!(r(xs.iter().map(|x| x.1).sum::<f64>() / months.len() as f64));
        o["pct_of_1l_per_month"] = json!(r(xs.iter().map(|x| x.1).sum::<f64>()
            / months.len() as f64
            / 1000.0));
    }
    o
}

pub fn run(
    days: &[TradingDayData],
    ctrl_from: u32,
    half: u32,
    lot: f64,
    sp: f64,
    daily_out: Option<&str>,
    official: &HashMap<u32, f64>,
) -> Value {
    let (e14, e16, x29) = (
        hhmm_to_idx("15:14"),
        hhmm_to_idx("15:16"),
        hhmm_to_idx("15:29"),
    );
    let first_post: Vec<u32> = days
        .iter()
        .map(|d| d.trade_date)
        .filter(|&d| d >= CAS)
        .take(5)
        .collect();
    let regs = |d: u32| -> Vec<&'static str> {
        if d < CAS {
            return if d >= ctrl_from { vec!["pre"] } else { vec![] };
        }
        let mut v = vec!["post", if d < half { "post_h1" } else { "post_h2" }];
        if !first_post.contains(&d) {
            v.push("post_x1w");
        }
        v
    };
    let mut acc: BTreeMap<String, Vec<(u32, f64)>> = BTreeMap::new();
    let mut daily: BTreeMap<String, Vec<(u32, f64, f64)>> = BTreeMap::new();
    let mut frozen: BTreeMap<&str, (f64, f64)> = BTreeMap::new();
    // Reversal rows: (index in days, regime, auction move in bps, close C).
    let mut rows: Vec<(usize, &'static str, f64, f64)> = vec![];
    for (i, d) in days.iter().enumerate() {
        let mut rg = regs(d.trade_date);
        if rg.is_empty() || d.spot.len() <= x29 {
            continue;
        }
        let is_frozen = d.spot[x29].close == d.spot[e16].close;
        if rg[0] == "post" {
            rg.push(if is_frozen { "post_fz" } else { "post_lv" });
        }
        let g = if d.tdte == 0 { "exp" } else { "non" };
        let mut put = |name: String, v: f64, risk: Option<f64>| {
            for r in &rg {
                acc.entry(format!("{}/{}/{}", name, g, r))
                    .or_default()
                    .push((d.trade_date, v));
            }
            if let Some(risk) = risk {
                let tag = if rg[0] == "pre" { "pre" } else { "post" };
                daily
                    .entry(format!("{}/{}/{}", name, g, tag))
                    .or_default()
                    .push((d.trade_date, v, risk));
            }
        };
        let ks = synth_strikes(d, e14);
        if let (Some(a), Some(b)) = (synth(d, &ks, e14), synth(d, &ks, x29)) {
            put("auction_bps".into(), (b / a - 1.0) * 1e4, None);
            let s14 = d.spot[e14].close as f64;
            let c = official.get(&d.trade_date).copied().unwrap_or(s14 + b - a);
            rows.push((
                i,
                if rg[0] == "pre" { "pre" } else { "post" },
                (c / s14 - 1.0) * 1e4,
                c,
            ));
        }
        for r in &rg {
            let f = frozen.entry(r).or_default();
            f.1 += 1.0;
            if is_frozen {
                f.0 += 1.0;
            }
        }
        let k = MarketView::new(d, e14).atm_by_synthetic();
        let mk = mult(d, k, e14);
        let w2 = |n: i64| step(d, k, n * mk);
        let mut drift: Vec<(&str, Vec<Leg>)> = vec![
            ("call_buy", vec![(k, true, 1)]),
            ("put_buy", vec![(k, false, 1)]),
        ];
        if let (Some(hi), Some(lo)) = (w2(2), w2(-2)) {
            drift.push(("call_spread", vec![(k, true, 1), (hi, true, -1)]));
            drift.push(("put_spread", vec![(k, false, 1), (lo, false, -1)]));
        }
        for (name, legs) in drift {
            if let Some((v, risk)) = trade(d, &legs, e14, x29, None, lot, sp) {
                put(name.into(), v, Some(risk));
            }
        }
        let kf = MarketView::new(d, e16).atm_by_synthetic();
        let mf = mult(d, kf, e16);
        let s = |n: i64| step(d, kf, n * mf);
        let mut freeze: Vec<(&str, Vec<Leg>)> = vec![];
        if let (Some(h2), Some(l2)) = (s(2), s(-2)) {
            freeze.push((
                "fly",
                vec![
                    (kf, true, -1),
                    (kf, false, -1),
                    (h2, true, 1),
                    (l2, false, 1),
                ],
            ));
        }
        if let (Some(h1), Some(l1), Some(h3), Some(l3)) = (s(1), s(-1), s(3), s(-3)) {
            freeze.push((
                "condor1",
                vec![
                    (h1, true, -1),
                    (l1, false, -1),
                    (h3, true, 1),
                    (l3, false, 1),
                ],
            ));
        }
        let settle = if d.tdte == 0 {
            let proxy = synth(d, &synth_strikes(d, e16), x29);
            if let (Some(p), Some(o)) = (proxy, official.get(&d.trade_date)) {
                put("proxy_err_bps".into(), (p / o - 1.0) * 1e4, None);
            }
            official.get(&d.trade_date).copied().or(proxy)
        } else {
            None
        };
        for (name, legs) in freeze {
            let long: Vec<Leg> = legs.iter().map(|l| (l.0, l.1, -l.2)).collect();
            for (pre, l) in [("", &legs), ("long_", &long)] {
                if let Some((v, risk)) = trade(d, l, e16, x29, None, lot, sp) {
                    put(format!("{}{}_mkt", pre, name), v, Some(risk));
                }
                if let Some(f) = settle {
                    if let Some((v, risk)) = trade(d, l, e16, x29, Some(f), lot, sp) {
                        put(format!("{}{}_settle", pre, name), v, Some(risk));
                    }
                }
            }
        }
    }
    if let Some(p) = daily_out {
        let m: BTreeMap<&String, Vec<[f64; 3]>> = daily
            .iter()
            .map(|(k, v)| (k, v.iter().map(|x| [x.0 as f64, x.1, x.2]).collect()))
            .collect();
        std::fs::write(p, serde_json::to_string(&m).unwrap()).expect("write daily-out");
    }
    let mut cells: BTreeMap<String, Value> = acc
        .iter()
        .map(|(k, v)| {
            (
                k.clone(),
                stat(v, !k.starts_with("auction") && !k.starts_with("proxy")),
            )
        })
        .collect();
    // Does the close's auction (or closing-window) move reverse? y = index at 15:14 h sessions later over C, in bps.
    for h in [1usize, 3] {
        for tag in ["pre", "post"] {
            let xy: Vec<(f64, f64)> = rows
                .iter()
                .filter(|r| r.1 == tag && r.0 + h < days.len() && days[r.0 + h].spot.len() > e14)
                .map(|r| {
                    (
                        r.2,
                        ((days[r.0 + h].spot[e14].close as f64) / r.3).ln() * 1e4,
                    )
                })
                .collect();
            cells.insert(format!("rev_h{}/{}", h, tag), rev_stat(&xy, h));
        }
    }
    let fz: BTreeMap<&str, f64> = frozen
        .iter()
        .map(|(k, v)| (*k, (v.0 / v.1 * 100.0).round() / 100.0))
        .collect();
    json!({"status": "SUCCESS", "cas_start": CAS, "ctrl_from": ctrl_from, "half": half, "lot": lot, "slip": sp,
           "first_cas_sessions": first_post, "frozen_share": fz,
           "official_closes": official.len(),
           "note": "auction_bps: 15:14 -> 15:29 synthetic index move in bps; proxy_err_bps: 15:29 synthetic minus official close on expiry days, bps; rev_h{1,3}: x = close C (official, else 15:14 index + auction move) over the 15:14 index, y = 15:14 index h sessions later over C, both bps (beta, Newey-West t, top-minus-bottom quintile of x); every other cell is ₹ per lot after slippage and costs. drift arms 15:14 -> 15:29; freeze arms entered 15:16, settled at the official close when given. Regimes add post_fz / post_lv (printed index frozen or not 15:16-15:29). Cell = arm/group/regime.",
           "cells": cells})
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use core_types::{OhlcBar, SpotBar, MINUTES};

    /// Nine strikes 25800..26200 (step 50). `idx(m)` is the true index the options price; `spot(m)` the printed one.
    /// Call = intrinsic + tv, put = intrinsic + tv, tv = max(30 - 0.2 x distance, 1), so K + C - P = idx exactly.
    pub(crate) fn chain(
        date: u32,
        tdte: u8,
        spot: impl Fn(usize) -> f32,
        idx: impl Fn(usize) -> f32,
    ) -> TradingDayData {
        let n = 9usize;
        let sp = (0..MINUTES)
            .map(|m| {
                let c = spot(m);
                SpotBar {
                    open: c,
                    high: c,
                    low: c,
                    close: c,
                }
            })
            .collect();
        let mut calls = vec![OhlcBar::default(); n * MINUTES];
        let mut puts = vec![OhlcBar::default(); n * MINUTES];
        for i in 0..n {
            let k = 25800.0 + 50.0 * i as f32;
            for m in 0..MINUTES {
                let s = idx(m);
                let tv = (30.0 - 0.2 * (s - k).abs()).max(1.0);
                let bar = |p: f32| OhlcBar {
                    open: p,
                    high: p,
                    low: p,
                    close: p,
                    volume: 1,
                    oi: 1,
                };
                calls[i * MINUTES + m] = bar((s - k).max(0.0) + tv);
                puts[i * MINUTES + m] = bar((k - s).max(0.0) + tv);
            }
        }
        TradingDayData {
            trade_date: date,
            expiry_date: date,
            dte: tdte,
            expiry_rank: 0,
            weekday: 2,
            tdte,
            strike_step: 50,
            min_strike: 25800,
            n_strikes: n as u32,
            spot: sp,
            calls,
            puts,
        }
    }

    /// After the CAS start the printed index stays at 26000 while the options price a 60-point auction rise at 15:29. The synthetic must see +23.08 bps; the ATM call (30 -> 30 + 60 - 12 = 78) earns 48 points,
    /// ₹3,120 less 40 brokerage and 65 x (0.0006 x 108 + 0.0015 x 78) = ₹11.82, so ₹3,068.18. On the expiry day the
    /// fly sold at 15:16 (credit 30 + 30 - 10 - 10 = 40) settles 60 points against it: -20 x 65 less 80 brokerage and
    /// 65 x (0.0006 x 80 + 0.0015 x 60) = ₹8.97, so -₹1,388.97.
    #[test]
    fn auction_move_and_arms() {
        let x = hhmm_to_idx("15:29");
        let day = |d: u32, t: u8| {
            chain(
                d,
                t,
                |_| 26000.0,
                move |m| if m >= x { 26060.0 } else { 26000.0 },
            )
        };
        let days = vec![day(20260803, 1), day(20260804, 0)];
        let off: HashMap<u32, f64> = [(20260804, 26060.0)].into_iter().collect();
        let r = run(&days, 20250101, 20261001, 65.0, 0.0, None, &off);
        let c = &r["cells"];
        assert_eq!(c["auction_bps/non/post"]["mean"], 23.08);
        assert_eq!(c["call_buy/non/post"]["mean"], 3068.18);
        assert_eq!(c["fly_settle/exp/post"]["mean"], -1388.97);
        // Bought instead: +1,300 less 80 brokerage, 65 x (0.0006 x 80 + 0.0015 x 20) = 5.07 and STT on the
        // exercised 26000 call, 65 x 0.0015 x 60 = 5.85, so ₹1,209.08.
        assert_eq!(c["long_fly_settle/exp/post"]["mean"], 1209.08);
        assert_eq!(c["proxy_err_bps/exp/post"]["mean"], 0.0);
        assert_eq!(c["fly_settle/exp/post_fz"]["n"], 1.0);
        assert_eq!(r["frozen_share"]["post"], 1.0);
        assert!(c["fly_settle/non/post"].is_null());
        assert_eq!(c["call_buy/non/post_x1w"]["n"], Value::Null);
    }

    /// Four CAS sessions; the options price an auction rise of 60 points on the second and fourth, and the next
    /// session's 15:14 index is back at 26000: x = +23.08 bps, y = ln(26000 / 26060) = -23.05 bps, so beta = -1.
    #[test]
    fn auction_move_reverses() {
        let x = hhmm_to_idx("15:29");
        let day = |d: u32, j: f32| {
            chain(
                d,
                1,
                |_| 26000.0,
                move |m| if m >= x { 26000.0 + j } else { 26000.0 },
            )
        };
        let days = vec![
            day(20260803, 0.0),
            day(20260804, 60.0),
            day(20260805, 0.0),
            day(20260806, 60.0),
        ];
        let r = run(&days, 20250101, 20261001, 65.0, 0.0, None, &HashMap::new());
        let c = &r["cells"]["rev_h1/post"];
        assert_eq!(c["n"], 3);
        assert_eq!(c["beta"], -1.0);
        assert_eq!(c["q5_minus_q1_bps"], -23.05);
    }
}
