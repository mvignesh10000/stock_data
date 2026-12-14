//! `europe-study`: is the NIFTY's afternoon driven by the European cash open?
//! Frankfurt (09:00 local) and London (08:00 local) open at 12:30 IST while Europe is on summer time (last Sunday of
//! March to last Sunday of October) and at 13:30 IST in winter. India has no daylight saving, so the European open
//! moves by an hour against the NIFTY session twice a year: a natural experiment. If European flows matter, the NIFTY
//! should show a volatility step at 12:30 in summer and at 13:30 in winter, and a morning trend should carry on better
//! from the European open than from the same clock time an hour away. Round 3's closest near-miss entered at 12:30
//! all year, so in winter it entered an hour before Europe opened.
//! Per day (cache dates, IS = date < split):
//! - `vol_shift`: ln(mean |1-min return| 12:30-12:44 / 12:00-12:29) minus the same at 13:30 (13:30-13:44 / 13:00-13:29).
//!   Summer minus winter > 0 says the step follows Europe.
//! - `cont_eu`: the 09:20 -> E index move signed onto E -> 15:15 (bps), E = European open that day; `cont_other` the
//!   same at the other hour; `cont_gap` = cont_eu - cont_other, paired per day. All days and expiry days (tdte 0).
//! `--dates-out` writes {"summer": [...], "winter": [...]} for DST-aware configs.

use crate::calendar::{days_from_civil, weekday};
use core_types::TradingDayData;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use strategy_api::algotest::hhmm_to_idx;

/// Last Sunday of a month, as days from civil.
fn last_sunday(y: u32, m: u32) -> i64 {
    let first_next = if m == 12 {
        (y + 1) * 10000 + 101
    } else {
        y * 10000 + (m + 1) * 100 + 1
    };
    let mut n = days_from_civil(first_next) - 1;
    while weekday(n) != 6 {
        n -= 1;
    }
    n
}

/// Europe on summer time on this trading date.
pub fn eu_summer(d: u32) -> bool {
    let (y, n) = (d / 10000, days_from_civil(d));
    n > last_sunday(y, 3) && n < last_sunday(y, 10)
}

fn mean_abs_ret(day: &TradingDayData, a: usize, b: usize) -> Option<f64> {
    let v: Vec<f64> = (a.max(1)..b)
        .filter(|&m| day.spot[m].close > 0.0 && day.spot[m - 1].close > 0.0)
        .map(|m| {
            ((day.spot[m].close / day.spot[m - 1].close) as f64)
                .ln()
                .abs()
        })
        .collect();
    if v.len() < (b - a) / 2 {
        None
    } else {
        Some(v.iter().sum::<f64>() / v.len() as f64)
    }
}

fn step(day: &TradingDayData, e: usize) -> Option<f64> {
    let (after, before) = (mean_abs_ret(day, e, e + 15)?, mean_abs_ret(day, e - 30, e)?);
    if after > 0.0 && before > 0.0 {
        Some((after / before).ln())
    } else {
        None
    }
}

fn cont(day: &TradingDayData, e: usize, x: usize) -> Option<f64> {
    let s = |m: usize| day.spot[m].close as f64;
    let (a, b, c) = (s(hhmm_to_idx("09:20")), s(e), s(x));
    if a <= 0.0 || b <= 0.0 || c <= 0.0 || a == b {
        return None;
    }
    Some((b - a).signum() * (c / b - 1.0) * 1e4)
}

fn mv(xs: &[f64]) -> (f64, f64, f64) {
    let n = xs.len() as f64;
    let mu = xs.iter().sum::<f64>() / n.max(1.0);
    let var = if n > 1.0 {
        xs.iter().map(|x| (x - mu) * (x - mu)).sum::<f64>() / (n - 1.0)
    } else {
        0.0
    };
    (n, mu, var)
}

fn r3(x: f64) -> f64 {
    (x * 1000.0).round() / 1000.0
}

fn stat(xs: &[f64]) -> Value {
    let (n, mu, var) = mv(xs);
    json!({"n": n, "mean": r3(mu), "t": r3(if var > 0.0 { mu / (var / n).sqrt() } else { 0.0 })})
}

fn welch(a: &[f64], b: &[f64]) -> Value {
    let (na, ma, va) = mv(a);
    let (nb, mb, vb) = mv(b);
    if na < 2.0 || nb < 2.0 {
        return Value::Null;
    }
    let se = (va / na + vb / nb).sqrt();
    json!({"diff": r3(ma - mb), "t": r3(if se > 0.0 { (ma - mb) / se } else { 0.0 })})
}

pub fn run(days: &[TradingDayData], split: u32, dates_out: Option<&str>) -> Value {
    let (e1, e2, x) = (
        hhmm_to_idx("12:30"),
        hhmm_to_idx("13:30"),
        hhmm_to_idx("15:15"),
    );
    let mut acc: BTreeMap<String, Vec<f64>> = BTreeMap::new();
    let (mut summer, mut winter) = (vec![], vec![]);
    for d in days {
        let su = eu_summer(d.trade_date);
        if su {
            summer.push(d.trade_date)
        } else {
            winter.push(d.trade_date)
        }
        let season = if su { "summer" } else { "winter" };
        let (eu, other) = if su { (e1, e2) } else { (e2, e1) };
        let mut push = |k: String, v: f64| {
            let smp = if d.trade_date < split {
                "in_sample"
            } else {
                "out_of_sample"
            };
            for s in ["all", smp] {
                acc.entry(format!("{}/{}", s, k)).or_default().push(v);
            }
        };
        if let (Some(a), Some(b)) = (step(d, e1), step(d, e2)) {
            push(format!("vol_shift/{}", season), a - b);
        }
        for (subset, ok) in [("all_days", true), ("expiry_days", d.tdte == 0)] {
            if !ok {
                continue;
            }
            if let (Some(a), Some(b)) = (cont(d, eu, x), cont(d, other, x)) {
                push(format!("cont_eu/{}", subset), a);
                push(format!("cont_other/{}", subset), b);
                push(format!("cont_gap/{}", subset), a - b);
                push(format!("cont_eu/{}/{}", subset, season), a);
            }
        }
    }
    let mut out = BTreeMap::new();
    for s in ["all", "in_sample", "out_of_sample"] {
        let g = |k: &str| {
            acc.get(&format!("{}/{}", s, k))
                .cloned()
                .unwrap_or_default()
        };
        out.insert(format!("{}/vol_shift", s), json!({"summer": stat(&g("vol_shift/summer")), "winter": stat(&g("vol_shift/winter")),
                                                       "summer_minus_winter": welch(&g("vol_shift/summer"), &g("vol_shift/winter"))}));
        for sub in ["all_days", "expiry_days"] {
            out.insert(format!("{}/cont/{}", s, sub), json!({"eu_open_bps": stat(&g(&format!("cont_eu/{}", sub))),
                "other_hour_bps": stat(&g(&format!("cont_other/{}", sub))), "eu_minus_other_paired": stat(&g(&format!("cont_gap/{}", sub))),
                "eu_open_summer": stat(&g(&format!("cont_eu/{}/summer", sub))), "eu_open_winter": stat(&g(&format!("cont_eu/{}/winter", sub)))}));
        }
    }
    if let Some(p) = dates_out {
        std::fs::write(p, json!({"summer": summer, "winter": winter}).to_string())
            .expect("write dates");
    }
    json!({"status": "SUCCESS", "split": split, "eu_open_ist": {"summer": "12:30", "winter": "13:30"},
           "note": "vol_shift is a log ratio; cont values in bps of index", "cells": out})
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::regime_study::tests::mkday;

    #[test]
    fn dst_dates() {
        // 2025: summer time from 30 March to 26 October
        assert!(
            !eu_summer(20250328)
                && eu_summer(20250331)
                && eu_summer(20251024)
                && !eu_summer(20251027)
        );
        assert!(!eu_summer(20250115) && eu_summer(20250715));
    }

    /// Summer days get a volatility step at 12:30 and winter days at 13:30, and the index trends on from the step:
    /// vol_shift must be positive in summer, negative in winter, and the continuation from the European open must beat
    /// the other hour.
    #[test]
    fn step_follows_europe() {
        let mk = |date: u32| {
            let e = hhmm_to_idx(if eu_summer(date) { "12:30" } else { "13:30" });
            mkday(
                date,
                2,
                move |m| {
                    let wiggle = if m % 2 == 0 { 1.0 } else { -1.0 };
                    let base = 26000.0 + if m >= hhmm_to_idx("09:20") { 20.0 } else { 0.0 };
                    if m < e {
                        base + wiggle
                    } else {
                        base + 2.0 * (m - e) as f32 + 8.0 * wiggle
                    }
                },
                |_| 50.0,
                |_| 10,
            )
        };
        let days: Vec<_> = [20250715, 20250716, 20250115, 20250116]
            .into_iter()
            .map(mk)
            .collect();
        let r = run(&days, 20260101, None);
        let v = &r["cells"]["all/vol_shift"];
        assert!(
            v["summer"]["mean"].as_f64().unwrap() > 0.5
                && v["winter"]["mean"].as_f64().unwrap() < -0.5
        );
        assert!(
            r["cells"]["all/cont/all_days"]["eu_minus_other_paired"]["mean"]
                .as_f64()
                .unwrap()
                > 0.0
        );
    }
}
