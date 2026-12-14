//! `rebal-study`: passive index-rebalance closes. Index funds trade at the close of the day before a review takes
//! effect, so large one-sided orders meet the close on:
//! - `msci`: the last trading day of Feb, May, Aug, Nov ("implemented as of the close of" that day);
//! - `ftse`: the third Friday of Mar, Jun, Sep, Dec (effective the Monday after);
//! - `sensex`: the third Friday of Jun and Dec (BSE review, effective the Monday after);
//! - `nifty`: the trading day before the last trading day of Mar and Sep (effective that last day).
//! A computed date that is not a trading day moves to the trading day before it. `--events FILE` (JSON
//! {"label": [YYYYMMDD, ...]}) replaces the computed lists for the labels it names.
//! Per day, from the synthetic index (median K + C - P, strikes fixed at 14:30, so it also works after the CAS start):
//! `move_bps` = |14:30 -> 15:29| and `rv_bps` = root of the summed squared 5-minute returns over that hour; and the
//! arm `straddle_buy`: long the ATM straddle at the 14:30 close, sold at 15:29, ₹ per lot after slippage and costs.
//! Controls: `month_end` (last trading day of every other month) and `other` (every non-event day). Splits `is` / `oos`
//! at --split. Groups: `exp` (expiry day) and `non`.

use crate::calendar::{days_from_civil, weekday};
use crate::cas_study::{synth, synth_strikes, trade};
use core_types::TradingDayData;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use strategy_api::algotest::hhmm_to_idx;
use strategy_api::MarketView;

fn third_friday(y: u32, m: u32) -> u32 {
    let first = y * 10000 + m * 100 + 1;
    let wd = weekday(days_from_civil(first)); // 0 = Monday
    let first_fri = 1 + (4 - wd).rem_euclid(7) as u32;
    y * 10000 + m * 100 + first_fri + 14
}

/// Trading day on or before d.
fn on_or_before(dates: &[u32], d: u32) -> Option<u32> {
    let i = dates.partition_point(|&x| x <= d);
    (i > 0).then(|| dates[i - 1])
}

/// Event labels per trading date, from the sorted trading dates.
pub fn event_days(dates: &[u32]) -> BTreeMap<u32, Vec<&'static str>> {
    let mut by_month: BTreeMap<u32, Vec<u32>> = BTreeMap::new();
    for &d in dates {
        by_month.entry(d / 100).or_default().push(d);
    }
    let mut out: BTreeMap<u32, Vec<&'static str>> = BTreeMap::new();
    for (&ym, ds) in &by_month {
        let (y, m) = (ym / 100, ym % 100);
        let last = *ds.last().unwrap();
        if [2, 5, 8, 11].contains(&m) {
            out.entry(last).or_default().push("msci");
        }
        if [3, 6, 9, 12].contains(&m) {
            if let Some(d) = on_or_before(dates, third_friday(y, m)).filter(|d| d / 100 == ym) {
                out.entry(d).or_default().push("ftse");
                if m == 6 || m == 12 {
                    out.entry(d).or_default().push("sensex");
                }
            }
        }
        if (m == 3 || m == 9) && ds.len() >= 2 {
            out.entry(ds[ds.len() - 2]).or_default().push("nifty");
        }
    }
    out
}

fn stat(xs: &[f64]) -> Value {
    let n = xs.len() as f64;
    if n == 0.0 {
        return json!({"n": 0});
    }
    let mu = xs.iter().sum::<f64>() / n;
    let var = if n > 1.0 {
        xs.iter().map(|x| (x - mu).powi(2)).sum::<f64>() / (n - 1.0)
    } else {
        0.0
    };
    let r = |v: f64| (v * 100.0).round() / 100.0;
    json!({"n": n, "mean": r(mu), "t": r(if var > 0.0 { mu / (var / n).sqrt() } else { 0.0 }),
           "pos": r(xs.iter().filter(|x| **x > 0.0).count() as f64 / n), "worst": r(xs.iter().copied().fold(f64::MAX, f64::min))})
}

fn welch(a: &[f64], b: &[f64]) -> Value {
    let mv = |x: &[f64]| {
        let n = x.len() as f64;
        let mu = x.iter().sum::<f64>() / n;
        (
            n,
            mu,
            x.iter().map(|v| (v - mu).powi(2)).sum::<f64>() / (n - 1.0),
        )
    };
    if a.len() < 2 || b.len() < 2 {
        return Value::Null;
    }
    let ((na, ma, va), (nb, mb, vb)) = (mv(a), mv(b));
    let se = (va / na + vb / nb).sqrt();
    let r = |v: f64| (v * 100.0).round() / 100.0;
    json!({"diff": r(ma - mb), "ratio": r(if mb != 0.0 { ma / mb } else { 0.0 }), "t": r(if se > 0.0 { (ma - mb) / se } else { 0.0 })})
}

pub fn run(days: &[TradingDayData], split: u32, lot: f64, sp: f64, events: Option<&str>) -> Value {
    let dates: Vec<u32> = days.iter().map(|d| d.trade_date).collect();
    let mut ev = event_days(&dates);
    if let Some(p) = events {
        let txt = std::fs::read_to_string(p).expect("read --events");
        let given: BTreeMap<String, Vec<u32>> = serde_json::from_str(&txt).expect("--events JSON");
        for labels in ev.values_mut() {
            labels.retain(|l| !given.contains_key(*l));
        }
        for (l, ds) in &given {
            let l: &'static str = Box::leak(l.clone().into_boxed_str());
            for d in ds {
                ev.entry(*d).or_default().push(l);
            }
        }
        ev.retain(|_, v| !v.is_empty());
    }
    let month_last: std::collections::HashSet<u32> = {
        let mut m: BTreeMap<u32, u32> = BTreeMap::new();
        for &d in &dates {
            m.insert(d / 100, d);
        }
        m.into_values().collect()
    };
    let (e, x) = (hhmm_to_idx("14:30"), hhmm_to_idx("15:29"));
    let mut acc: BTreeMap<String, Vec<f64>> = BTreeMap::new();
    let mut listed: BTreeMap<u32, Vec<&str>> = BTreeMap::new();
    for d in days {
        if d.spot.len() <= x {
            continue;
        }
        let mut labels: Vec<&str> = ev.get(&d.trade_date).cloned().unwrap_or_default();
        if !labels.is_empty() {
            listed.insert(d.trade_date, labels.clone());
            labels.push("any_event");
        } else if month_last.contains(&d.trade_date) {
            labels.push("month_end");
        }
        if !labels.contains(&"any_event") {
            labels.push("other");
        }
        let g = if d.tdte == 0 { "exp" } else { "non" };
        let half = if d.trade_date < split { "is" } else { "oos" };
        let ks = synth_strikes(d, e);
        let path: Vec<Option<f64>> = (0..12)
            .map(|i| e + 5 * i)
            .chain([x])
            .map(|m| synth(d, &ks, m))
            .collect();
        let mut vals: Vec<(&str, f64)> = vec![];
        if let (Some(a), Some(b)) = (path[0], path[12]) {
            vals.push(("move_bps", (b / a - 1.0).abs() * 1e4));
        }
        if path.iter().all(|p| p.is_some()) {
            let p: Vec<f64> = path.iter().map(|v| v.unwrap()).collect();
            vals.push((
                "rv_bps",
                p.windows(2)
                    .map(|w| ((w[1] / w[0]).ln() * 1e4).powi(2))
                    .sum::<f64>()
                    .sqrt(),
            ));
        }
        let k = MarketView::new(d, e).atm_by_synthetic();
        if let Some((v, _)) = trade(d, &[(k, true, 1), (k, false, 1)], e, x, None, lot, sp) {
            vals.push(("straddle_buy", v));
        }
        for (name, v) in vals {
            for l in &labels {
                for key in [
                    format!("{}/{}/{}", name, l, g),
                    format!("{}/{}/all", name, l),
                    format!("{}/{}/{}", name, l, half),
                ] {
                    acc.entry(key).or_default().push(v);
                }
            }
        }
    }
    let mut cells: BTreeMap<String, Value> =
        acc.iter().map(|(k, v)| (k.clone(), stat(v))).collect();
    for name in ["move_bps", "rv_bps", "straddle_buy"] {
        for cut in ["all", "is", "oos", "exp", "non"] {
            let get = |l: &str| {
                acc.get(&format!("{}/{}/{}", name, l, cut))
                    .cloned()
                    .unwrap_or_default()
            };
            cells.insert(
                format!("{}/event_vs_other/{}", name, cut),
                welch(&get("any_event"), &get("other")),
            );
            cells.insert(
                format!("{}/event_vs_month_end/{}", name, cut),
                welch(&get("any_event"), &get("month_end")),
            );
        }
    }
    json!({"status": "SUCCESS", "split": split, "lot": lot, "slip": sp, "event_days": listed,
           "note": "window 14:30 -> 15:29 on the synthetic index; move_bps and rv_bps in bps, straddle_buy in ₹ per lot after costs; welch diff = event minus control, ratio = event mean / control mean. Cell = measure/label/cut.",
           "cells": cells})
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::cas_study::tests::chain;

    #[test]
    fn rebalance_dates() {
        // Every weekday of 2025 except 31-Mar (a market holiday) and 20-Jun (pretend holiday: FTSE / Sensex move back).
        let mut dates = vec![];
        let mut n = days_from_civil(20250101);
        while n < days_from_civil(20260101) {
            if weekday(n) < 5 {
                let z = n + 719468;
                let era = z.div_euclid(146097);
                let doe = z - era * 146097;
                let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
                let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
                let mp = (5 * doy + 2) / 153;
                let dd = doy - (153 * mp + 2) / 5 + 1;
                let mm = if mp < 10 { mp + 3 } else { mp - 9 };
                let yy = yoe + era * 400 + if mm <= 2 { 1 } else { 0 };
                let d = (yy * 10000 + mm * 100 + dd) as u32;
                if d != 20250331 && d != 20250620 {
                    dates.push(d);
                }
            }
            n += 1;
        }
        let ev = event_days(&dates);
        assert_eq!(ev[&20250228], vec!["msci"]);
        assert_eq!(ev[&20250321], vec!["ftse"]);
        assert_eq!(ev[&20250327], vec!["nifty"]);
        assert_eq!(ev[&20250619], vec!["ftse", "sensex"]);
        assert_eq!(ev[&20251128], vec!["msci"]);
        assert_eq!(ev[&20251219], vec!["ftse", "sensex"]);
    }

    /// The options price a 100-point rise between 14:30 and 15:29 on the MSCI day only: the long straddle bought
    /// at 60 (30 + 30) is worth 100 + 2 x 10 = 120 at 15:29.
    #[test]
    fn event_hour_and_straddle() {
        let x = hhmm_to_idx("15:29");
        let flat = |d: u32| chain(d, 1, |_| 26000.0, |_| 26000.0);
        let days = vec![
            flat(20250227),
            chain(
                20250228,
                1,
                |_| 26000.0,
                move |m| if m >= x { 26100.0 } else { 26000.0 },
            ),
        ];
        let r = run(&days, 20260101, 65.0, 0.0, None);
        let c = &r["cells"];
        assert_eq!(c["move_bps/msci/all"]["mean"], 38.46);
        assert_eq!(c["move_bps/other/all"]["mean"], 0.0);
        // 60 points x 65 = 3,900, less 4 orders (80) and 65 x (0.0006 x 180 + 0.0015 x 120) = 18.72.
        assert_eq!(c["straddle_buy/any_event/non"]["mean"], 3801.28);
    }
}
