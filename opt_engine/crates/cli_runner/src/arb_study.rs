//! `arb-study`: static no-arbitrage violations in the option chain that a ₹1 lakh account can take without naked shorts.
//! Every structure here has a payoff at expiry that cannot go below a known floor, so a price below that floor is
//! money left on the table, if it can really be filled:
//! - `guts`: long call K1 + long put K2 (K1 < K2). Payoff >= K2 - K1 at any index level. Violation: cost < K2 - K1.
//! - `fly_call`, `fly_put`: long K-w, short 2 x K, long K+w. Payoff >= 0. Violation: the fly is offered at a credit.
//! - `vert_call_lo` / `vert_put_lo`: the nearer-to-money leg is cheaper than the farther one (buy it, sell the other,
//!   payoff >= 0). `vert_call_hi` / `vert_put_hi`: the spread costs more than its width (sell it, payoff >= -width).
//! A violation is read at minute m from closes with volume > 0 on every leg; the trade fills at minute m+1's closes
//! (every leg must trade at m+1) with slippage max(`--slip`, default 0.5 %, 0.10) per leg. Exits: `close` (sell/buy back at 15:15, or
//! 15:25 on expiry day, same slippage); on expiry day also `settle_intr` and `settle_value` (hold to the settlement
//! proxy; STT on exercised long legs at 0.15 % of intrinsic value or of settlement value: the two readings of the
//! rule found in broker notes). Costs: ₹20 per order, STT 0.15 % on sold premium, 0.06 % of premium for exchange
//! fees, stamp duty and GST. Each structure is taken at most once per day, at most `--max-per-day` per arm.
//! `--daily-out FILE` writes {cell: [[date, ₹, 0]]}, the layout `research/hunt/round3_snoop.py` reads for the SPA test.

use core_types::{TradingDayData, MINUTES};
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashSet};
use strategy_api::algotest::hhmm_to_idx;
use strategy_api::settle::settlement_proxy;

const STT: f64 = 0.0015;
const FEES: f64 = 0.0006;
const BROKERAGE: f64 = 20.0;

type Leg = (u32, bool, i32); // strike, is_call, signed quantity

fn px(day: &TradingDayData, k: u32, c: bool, m: usize) -> Option<f64> {
    day.bar(k, c, m)
        .filter(|b| b.volume > 0 && b.close > 0.0)
        .map(|b| b.close as f64)
}

fn slip(p: f64, pct: f64) -> f64 {
    (p * pct).max(0.10)
}

fn intrinsic(k: u32, c: bool, s: f64) -> f64 {
    if c {
        (s - k as f64).max(0.0)
    } else {
        (k as f64 - s).max(0.0)
    }
}

/// Every candidate structure around the money at minute m, with its violation in points (> 0 = mispriced).
fn candidates(
    day: &TradingDayData,
    m: usize,
    n_steps: i64,
    max_w: i64,
) -> Vec<(&'static str, Vec<Leg>, f64)> {
    let step = day.strike_step as i64;
    let s = day.spot[m].close as f64;
    let atm = ((s / step as f64).round() as i64) * step;
    let k = |j: i64| (atm + j * step) as u32;
    let p = |kk: u32, c: bool| px(day, kk, c, m);
    let mut out = vec![];
    for j in -n_steps..=n_steps {
        for w in 1..=max_w {
            let (k1, k2) = (k(j), k(j + w));
            let width = (w * step) as f64;
            if let (Some(c1), Some(p2)) = (p(k1, true), p(k2, false)) {
                out.push((
                    "guts",
                    vec![(k1, true, 1), (k2, false, 1)],
                    width - (c1 + p2),
                ));
            }
            if let (Some(a), Some(b)) = (p(k1, true), p(k2, true)) {
                out.push(("vert_call_lo", vec![(k1, true, 1), (k2, true, -1)], b - a));
                out.push((
                    "vert_call_hi",
                    vec![(k1, true, -1), (k2, true, 1)],
                    (a - b) - width,
                ));
            }
            if let (Some(a), Some(b)) = (p(k1, false), p(k2, false)) {
                out.push(("vert_put_lo", vec![(k2, false, 1), (k1, false, -1)], a - b));
                out.push((
                    "vert_put_hi",
                    vec![(k2, false, -1), (k1, false, 1)],
                    (b - a) - width,
                ));
            }
            for (name, c) in [("fly_call", true), ("fly_put", false)] {
                let (lo, mid, hi) = (k(j - w), k(j), k(j + w));
                if let (Some(a), Some(b), Some(d)) = (p(lo, c), p(mid, c), p(hi, c)) {
                    out.push((
                        name,
                        vec![(lo, c, 1), (mid, c, -2), (hi, c, 1)],
                        -(a - 2.0 * b + d),
                    ));
                }
            }
        }
    }
    out
}

/// Fill at minute f: (points paid, ₹ costs per lot unit excluding brokerage, sold premium) or None if a leg did not trade.
fn fill(
    day: &TradingDayData,
    legs: &[Leg],
    f: usize,
    buy_open: bool,
    sp: f64,
) -> Option<(f64, f64, f64)> {
    let (mut paid, mut turnover, mut sold) = (0.0, 0.0, 0.0);
    for &(k, c, q) in legs {
        let p = px(day, k, c, f)?;
        let long = (q > 0) == buy_open; // buying this leg now
        let eff = if long {
            p + slip(p, sp)
        } else {
            p - slip(p, sp)
        };
        paid += if long { eff } else { -eff } * q.unsigned_abs() as f64;
        turnover += eff * q.unsigned_abs() as f64;
        if !long {
            sold += eff * q.unsigned_abs() as f64;
        }
    }
    Some((paid, turnover, sold))
}

/// Last price with volume in the 10 minutes up to x.
fn last_px(day: &TradingDayData, k: u32, c: bool, x: usize) -> Option<usize> {
    (x.saturating_sub(10)..=x)
        .rev()
        .find(|&m| px(day, k, c, m).is_some())
}

#[derive(Default)]
struct Acc {
    days: BTreeMap<u32, f64>,
    trades: usize,
    signals: usize,
    persist: usize,
    no_fill: usize,
    edge_sum: f64,
}

fn summarise(a: &Acc, split: u32, months: (f64, f64)) -> Value {
    let part = |lo: u32, hi: u32, mo: f64| {
        let v: Vec<f64> = a
            .days
            .iter()
            .filter(|(d, _)| **d >= lo && **d < hi)
            .map(|(_, x)| *x)
            .collect();
        let n = v.len() as f64;
        let tot: f64 = v.iter().sum();
        let mu = tot / n.max(1.0);
        let sd = if n > 1.0 {
            (v.iter().map(|x| (x - mu).powi(2)).sum::<f64>() / (n - 1.0)).sqrt()
        } else {
            0.0
        };
        json!({"days": n, "rs_per_day": mu.round(), "t": if sd > 0.0 { ((mu / (sd / n.sqrt())) * 100.0).round() / 100.0 } else { 0.0 },
               "rs_per_month": (tot / mo.max(1e-9)).round(), "pct_of_1l_per_month": ((tot / mo.max(1e-9)) / 1000.0 * 100.0).round() / 100.0,
               "worst_day_rs": v.iter().cloned().fold(f64::INFINITY, f64::min).min(0.0).round()})
    };
    json!({"signals": a.signals, "trades": a.trades, "no_fill": a.no_fill,
           "persist_next_minute": if a.signals > 0 { ((a.persist as f64 / a.signals as f64) * 100.0).round() / 100.0 } else { 0.0 },
           "mean_edge_pts_at_signal": if a.signals > 0 { ((a.edge_sum / a.signals as f64) * 100.0).round() / 100.0 } else { 0.0 },
           "in_sample": part(0, split, months.0), "out_of_sample": part(split, u32::MAX, months.1)})
}

#[allow(clippy::too_many_arguments)]
pub fn run(
    days: &[TradingDayData],
    split: u32,
    lot: f64,
    from: &str,
    to: &str,
    n_steps: i64,
    max_w: i64,
    min_edge: f64,
    max_per_day: usize,
    sp: f64,
    daily_out: Option<&str>,
) -> Value {
    let (a, b) = (hhmm_to_idx(from), hhmm_to_idx(to));
    let mut acc: BTreeMap<String, Acc> = BTreeMap::new();
    let mut months = (HashSet::new(), HashSet::new());
    for day in days {
        if day.trade_date < split {
            months.0.insert(day.trade_date / 100)
        } else {
            months.1.insert(day.trade_date / 100)
        };
        let expiry = day.tdte == 0;
        let x = hhmm_to_idx(if expiry { "15:25" } else { "15:15" }).min(MINUTES - 1);
        let settle = if expiry {
            Some(settlement_proxy(&day.spot))
        } else {
            None
        };
        let mut taken: HashSet<(&str, Vec<Leg>)> = HashSet::new();
        let mut per_arm: BTreeMap<&str, usize> = BTreeMap::new();
        for m in a..=b.min(x - 1) {
            for (arm, legs, edge) in candidates(day, m, n_steps, max_w) {
                if edge < min_edge
                    || taken.contains(&(arm, legs.clone()))
                    || per_arm.get(arm).copied().unwrap_or(0) >= max_per_day
                {
                    continue;
                }
                taken.insert((arm, legs.clone()));
                *per_arm.entry(arm).or_default() += 1;
                let exits: Vec<&str> = if expiry {
                    vec!["close", "settle_intr", "settle_value"]
                } else {
                    vec!["close"]
                };
                // does the raw mispricing survive to the next minute's closes?
                let next = candidates(day, m + 1, n_steps, max_w)
                    .into_iter()
                    .find(|(n2, l2, _)| *n2 == arm && *l2 == legs)
                    .map(|c| c.2);
                let entry = fill(day, &legs, m + 1, true, sp);
                for ex in &exits {
                    let e = acc.entry(format!("{}/{}", arm, ex)).or_default();
                    e.signals += 1;
                    e.edge_sum += edge;
                    if next.map(|v| v >= min_edge).unwrap_or(false) {
                        e.persist += 1;
                    }
                    let Some((paid, turn_in, sold_in)) = entry else {
                        e.no_fill += 1;
                        continue;
                    };
                    let orders = legs.len() as f64;
                    let mut cost = BROKERAGE * orders + lot * (FEES * turn_in + STT * sold_in);
                    let value = match (*ex, settle) {
                        ("close", _) => {
                            // close every leg at its last traded price by x
                            let mut v = 0.0;
                            let (mut turn, mut sold) = (0.0, 0.0);
                            let mut ok = true;
                            for &(k, c, q) in &legs {
                                let Some(mm) = last_px(day, k, c, x) else {
                                    ok = false;
                                    break;
                                };
                                let p = px(day, k, c, mm).unwrap();
                                let eff = if q > 0 {
                                    p - slip(p, sp)
                                } else {
                                    p + slip(p, sp)
                                };
                                v += eff * q as f64;
                                turn += eff * q.unsigned_abs() as f64;
                                if q > 0 {
                                    sold += eff * q as f64;
                                }
                            }
                            if !ok {
                                e.no_fill += 1;
                                continue;
                            }
                            cost += BROKERAGE * orders + lot * (FEES * turn + STT * sold);
                            v
                        }
                        (kind, Some(s)) => {
                            let mut v = 0.0;
                            for &(k, c, q) in &legs {
                                let iv = intrinsic(k, c, s);
                                v += iv * q as f64;
                                if q > 0 && iv > 0.0 {
                                    let base = if kind == "settle_intr" { iv } else { s };
                                    cost += lot * STT * base * q as f64;
                                }
                            }
                            v
                        }
                        _ => unreachable!(),
                    };
                    e.trades += 1;
                    *e.days.entry(day.trade_date).or_default() += lot * (value - paid) - cost;
                }
            }
        }
    }
    let mo = (months.0.len() as f64, months.1.len() as f64);
    if let Some(p) = daily_out {
        // the layout research/r15/score.py `load` reads: {cell: [[date, rs, margin], ...]}
        let d: BTreeMap<&String, Vec<(u32, f64, f64)>> = acc
            .iter()
            .map(|(k, v)| (k, v.days.iter().map(|(d, x)| (*d, *x, 0.0)).collect()))
            .collect();
        std::fs::write(p, serde_json::to_string(&d).unwrap()).expect("write daily");
    }
    let cells: BTreeMap<String, Value> = acc
        .iter()
        .map(|(k, v)| (k.clone(), summarise(v, split, mo)))
        .collect();
    json!({"status": "SUCCESS", "split": split, "lot": lot, "window": [from, to], "n_steps": n_steps, "max_w": max_w,
           "min_edge_pts": min_edge, "slip_pct": sp, "max_per_day": max_per_day, "months": [mo.0, mo.1],
           "note": "rs figures are per lot after slippage and costs; days = days with a trade in that cell", "cells": cells})
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::regime_study::tests::mkday;

    /// Expiry day, index flat at 26000, every option priced at intrinsic + 5, except the 25900 call at 95 and the
    /// 26100 put at 100: the 25900/26100 guts costs 195 for a 200-point floor. Held to settlement it must make money
    /// with STT on intrinsic value and lose heavily with STT on settlement value.
    #[test]
    fn cheap_guts_is_found_and_settled() {
        let mut d = mkday(20250102, 0, |_| 26000.0, |_| 0.0, |_| 10);
        for (i, k) in (25900..=26100).step_by(50).enumerate() {
            for m in 0..MINUTES {
                let (c, p) = (
                    intrinsic(k, true, 26000.0) + 5.0,
                    intrinsic(k, false, 26000.0) + 5.0,
                );
                let c = if k == 25900 { 95.0 } else { c };
                let p = if k == 26100 { 100.0 } else { p };
                d.calls[i * MINUTES + m].close = c as f32;
                d.puts[i * MINUTES + m].close = p as f32;
            }
        }
        let r = run(
            &[d],
            20260101,
            65.0,
            "10:00",
            "10:00",
            2,
            4,
            1.0,
            3,
            0.005,
            None,
        );
        let g = &r["cells"];
        assert_eq!(g["guts/settle_intr"]["trades"], 1);
        assert!(
            g["guts/settle_intr"]["in_sample"]["rs_per_day"]
                .as_f64()
                .unwrap()
                > 150.0
        );
        assert!(
            g["guts/settle_value"]["in_sample"]["rs_per_day"]
                .as_f64()
                .unwrap()
                < -4000.0
        );
    }
}
