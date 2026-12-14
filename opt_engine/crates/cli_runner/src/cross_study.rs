//! `cross-study`: does the SENSEX expiry (BSE, Thursday since 1-Sep-2025) move or calm the NIFTY?
//! For each date in both caches, with NIFTY not expiring that day:
//! - `nifty_short_straddle`: seller's points (bps of spot, before costs) for the NIFTY synthetic-ATM straddle sold at
//!   13:00 and valued at 15:15;
//! - `nifty_rv`: NIFTY realised volatility 13:00-15:29 (root of summed squared 1-minute log returns, bps);
//! - `pin_pull`: when the SENSEX's largest-OI strike at 14:00 (calls + puts, within 8 strikes) is at least `--pin-bps`
//!   away from the SENSEX, the NIFTY move 14:00 -> 15:15 signed toward that strike (bps). > 0 = NIFTY drifts the way
//!   the SENSEX pin pulls.
//! Grouped by `sensex_expiry` (SENSEX tdte 0) vs `other`, in-sample (date < split) and out-of-sample, with a Welch t of
//! expiry minus other. `--dates-out` writes `{"all": [...], "up": [...], "down": [...]}`: the NIFTY dates of SENSEX
//! expiry days that are not NIFTY expiry days, and the subsets where the 14:00 SENSEX pin is >= `--pin-bps` above / below.

use core_types::TradingDayData;
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap};
use strategy_api::algotest::hhmm_to_idx;
use strategy_api::MarketView;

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

fn r2(x: f64) -> f64 {
    (x * 100.0).round() / 100.0
}

fn stat(xs: &[f64]) -> Value {
    let (n, mu, var) = mv(xs);
    json!({"n": n, "mean_bps": r2(mu), "t": r2(if var > 0.0 { mu / (var / n).sqrt() } else { 0.0 })})
}

fn welch(a: &[f64], b: &[f64]) -> Value {
    let (na, ma, va) = mv(a);
    let (nb, mb, vb) = mv(b);
    if na < 2.0 || nb < 2.0 {
        return Value::Null;
    }
    let se = (va / na + vb / nb).sqrt();
    json!({"diff_bps": r2(ma - mb), "t": r2(if se > 0.0 { (ma - mb) / se } else { 0.0 })})
}

/// SENSEX largest combined-OI strike within 8 steps of ATM at minute `m`.
fn max_oi_strike(day: &TradingDayData, m: usize) -> Option<u32> {
    let mk = MarketView::new(day, m);
    let (atm, step) = (mk.atm_strike() as i64, mk.strike_step() as i64);
    let mut best: Option<(u64, u32)> = None;
    for j in -8i64..=8 {
        let k = (atm + j * step) as u32;
        let oi = mk.option_bar(k, true).map(|b| b.oi as u64).unwrap_or(0)
            + mk.option_bar(k, false).map(|b| b.oi as u64).unwrap_or(0);
        if oi > 0 && best.map(|b| oi > b.0).unwrap_or(true) {
            best = Some((oi, k));
        }
    }
    best.map(|b| b.1)
}

pub fn run(
    nifty: &[TradingDayData],
    sensex: &[TradingDayData],
    split: u32,
    pin_bps: f64,
    dates_out: Option<&str>,
) -> Value {
    let sx: HashMap<u32, &TradingDayData> = sensex.iter().map(|d| (d.trade_date, d)).collect();
    let (t13, t14, x) = (
        hhmm_to_idx("13:00"),
        hhmm_to_idx("14:00"),
        hhmm_to_idx("15:15"),
    );
    let mut acc: BTreeMap<(&str, u8, &str), Vec<f64>> = BTreeMap::new();
    let (mut list, mut up, mut down) = (vec![], vec![], vec![]);
    for n in nifty {
        let Some(s) = sx.get(&n.trade_date) else {
            continue;
        };
        if n.tdte == 0 {
            continue;
        }
        let grp = if s.tdte == 0 {
            "sensex_expiry"
        } else {
            "other"
        };
        if s.tdte == 0 {
            list.push(n.trade_date);
        }
        let smp = if n.trade_date < split { 1u8 } else { 2 };
        let mut push = |k: &'static str, v: f64| {
            for sm in [0u8, smp] {
                acc.entry((k, sm, grp)).or_default().push(v);
            }
        };
        if let Some(v) = crate::regime_study::straddle_seller_bps(n, t13, x, false) {
            push("nifty_short_straddle", v);
        }
        // skip minutes with a missing (zero) price, which made the sum NaN in round 6
        let rv: f64 = (t13 + 1..n.spot.len())
            .filter(|&m| n.spot[m].close > 0.0 && n.spot[m - 1].close > 0.0)
            .map(|m| {
                ((n.spot[m].close / n.spot[m - 1].close) as f64)
                    .ln()
                    .powi(2)
            })
            .sum::<f64>()
            .sqrt()
            * 1e4;
        push("nifty_rv", rv);
        if let Some(k) = max_oi_strike(s, t14) {
            let ss = s.spot[t14].close as f64;
            let dist = (k as f64 - ss) / ss * 1e4;
            if dist.abs() >= pin_bps {
                if s.tdte == 0 {
                    if dist > 0.0 {
                        up.push(n.trade_date)
                    } else {
                        down.push(n.trade_date)
                    }
                }
                let r = (n.spot[x].close as f64 / n.spot[t14].close as f64 - 1.0) * 1e4;
                push("pin_pull", dist.signum() * r);
            }
        }
    }
    let names = ["all", "in_sample", "out_of_sample"];
    let mut out = BTreeMap::new();
    for k in ["nifty_short_straddle", "nifty_rv", "pin_pull"] {
        for sm in 0u8..3 {
            let e = acc
                .get(&(k, sm, "sensex_expiry"))
                .cloned()
                .unwrap_or_default();
            let o = acc.get(&(k, sm, "other")).cloned().unwrap_or_default();
            out.insert(format!("{}/{}", names[sm as usize], k), json!({"sensex_expiry": stat(&e), "other": stat(&o), "expiry_minus_other": welch(&e, &o)}));
        }
    }
    if let Some(p) = dates_out {
        std::fs::write(p, json!({"all": list, "up": up, "down": down}).to_string())
            .expect("write dates");
    }
    json!({"status": "SUCCESS", "split": split, "pin_bps": pin_bps, "sensex_expiry_days": list.len(), "cells": out})
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::regime_study::tests::mkday;

    /// On SENSEX expiry days the biggest SENSEX OI sits at 26100 (38 bps above) and the NIFTY rises 20 bps after 14:00;
    /// on other days the OI is flat (pin picks 25900, below) and the NIFTY stays flat. `pin_pull` must be +20 bps on
    /// expiry days and 0 on the rest, and the expiry dates must be written out.
    #[test]
    fn sensex_pin_pull_shows_on_expiry_days() {
        let t14 = hhmm_to_idx("14:00");
        let (mut n, mut s) = (vec![], vec![]);
        for i in 0..6u32 {
            let d = 20251001 + i;
            let exp = i % 2 == 0;
            n.push(mkday(
                d,
                2,
                move |m| if exp && m > t14 { 26052.0 } else { 26000.0 },
                |_| 50.0,
                |_| 10,
            ));
            s.push(mkday(
                d,
                if exp { 0 } else { 2 },
                |_| 26000.0,
                |_| 50.0,
                move |k| if exp && k == 4 { 900 } else { 10 },
            ));
        }
        let f = std::env::temp_dir().join("cross_study_dates.json");
        let r = run(&n, &s, 20260501, 15.0, f.to_str());
        let c = &r["cells"]["all/pin_pull"];
        assert_eq!(c["sensex_expiry"]["mean_bps"], 20.0);
        assert_eq!(c["other"]["mean_bps"], 0.0);
        assert_eq!(r["sensex_expiry_days"], 3);
        assert_eq!(
            std::fs::read_to_string(&f).unwrap(),
            r#"{"all":[20251001,20251003,20251005],"down":[],"up":[20251001,20251003,20251005]}"#
        );
    }
}
