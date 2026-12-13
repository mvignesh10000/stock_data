//! `regime-study`: did SEBI's index-derivative rules change what option sellers and buyers are paid?
//! Rule dates (SEBI circular of 1-Oct-2024, phases from 20-Nov-2024; NSE/BSE expiry-day change from 1-Sep-2025):
//! - `pre`:  before 2024-11-20 (many weekly index expiries; no expiry-day extra ELM)
//! - `r1`:   2024-11-20 .. 2025-08-31 (one weekly expiry per exchange, +2 % ELM on expiry-day shorts, bigger lots)
//! - `r2`:   from 2025-09-01 (NIFTY weekly expiry moved to Tuesday, SENSEX Thursday)
//! For each day and entry time (09:20, 12:30): sell the synthetic-ATM straddle at its close, value it at 15:15 (or at
//! the settlement proxy on expiry day, `--settle`), and report the seller's points in bps of spot, by regime and by
//! trading days to expiry, with Welch t-tests of r1 and r2 against pre. Also `trend`: the 09:20->12:30 index move
//! signed onto 12:30->15:15 (continuation), the quantity behind every near-miss so far.

use core_types::{TradingDayData, MINUTES};
use serde_json::{json, Value};
use std::collections::BTreeMap;
use strategy_api::algotest::hhmm_to_idx;
use strategy_api::settle::settlement_proxy;
use strategy_api::MarketView;

pub const R1: u32 = 20241120;
pub const R2: u32 = 20250901;

pub fn regime(d: u32) -> &'static str {
    if d < R1 {
        "pre"
    } else if d < R2 {
        "r1"
    } else {
        "r2"
    }
}

fn dte_group(t: u8) -> &'static str {
    match t {
        0 => "tdte0",
        1 => "tdte1",
        2 => "tdte2",
        _ => "tdte3+",
    }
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

fn r2(x: f64) -> f64 {
    (x * 100.0).round() / 100.0
}

fn stat(xs: &[f64]) -> Value {
    let (n, mu, var) = mv(xs);
    let t = if var > 0.0 {
        mu / (var / n).sqrt()
    } else {
        0.0
    };
    json!({"n": n, "mean_bps": r2(mu), "t": r2(t), "pos": r2(xs.iter().filter(|x| **x > 0.0).count() as f64 / n.max(1.0))})
}

fn welch(a: &[f64], b: &[f64]) -> Value {
    let (na, ma, va) = mv(a);
    let (nb, mb, vb) = mv(b);
    if na < 2.0 || nb < 2.0 {
        return Value::Null;
    }
    let se = (va / na + vb / nb).sqrt();
    json!({"diff_bps": r2(mb - ma), "t": r2(if se > 0.0 { (mb - ma) / se } else { 0.0 })})
}

/// Seller's points (premium in minus value out) for the straddle sold at minute `e`, in bps of spot. None if illiquid.
pub fn straddle_seller_bps(day: &TradingDayData, e: usize, x: usize, settle: bool) -> Option<f64> {
    let mk = MarketView::new(day, e);
    let k = mk.atm_by_synthetic();
    let (c, p) = (mk.option_bar(k, true)?, mk.option_bar(k, false)?);
    if c.volume == 0 || p.volume == 0 {
        return None;
    }
    let prem = (c.close + p.close) as f64;
    let out = if settle && day.tdte == 0 {
        (settlement_proxy(&day.spot) - k as f64).abs()
    } else {
        let mx = MarketView::new(day, x);
        let last = |is_call: bool| {
            (0..=x)
                .rev()
                .find_map(|m| mx.option_bar_at(k, is_call, m).filter(|b| b.volume > 0))
                .map(|b| b.close as f64)
        };
        last(true)? + last(false)?
    };
    Some((prem - out) / day.spot[e].close as f64 * 1e4)
}

pub fn run(days: &[TradingDayData], settle: bool) -> Value {
    let x = hhmm_to_idx("15:15");
    let entries = [
        ("e0920", hhmm_to_idx("09:20")),
        ("e1230", hhmm_to_idx("12:30")),
    ];
    let mut acc: BTreeMap<(String, &'static str), Vec<f64>> = BTreeMap::new();
    for d in days {
        let g = dte_group(d.tdte);
        let rg = regime(d.trade_date);
        for (en, e) in entries {
            if let Some(v) = straddle_seller_bps(d, e, x, settle) {
                acc.entry((format!("short_straddle_{}/{}", en, g), rg))
                    .or_default()
                    .push(v);
            }
        }
        let (a, b) = (hhmm_to_idx("09:20"), hhmm_to_idx("12:30"));
        if MINUTES > x {
            let s = |m: usize| d.spot[m].close as f64;
            let first = s(b) / s(a) - 1.0;
            if first != 0.0 {
                acc.entry((format!("trend_cont/{}", g), rg))
                    .or_default()
                    .push(first.signum() * (s(x) / s(b) - 1.0) * 1e4);
            }
        }
    }
    let keys: Vec<String> = acc
        .keys()
        .map(|(k, _)| k.clone())
        .collect::<std::collections::BTreeSet<_>>()
        .into_iter()
        .collect();
    let mut out = BTreeMap::new();
    for k in keys {
        let get = |r: &str| {
            acc.get(&(
                k.clone(),
                if r == "pre" {
                    "pre"
                } else if r == "r1" {
                    "r1"
                } else {
                    "r2"
                },
            ))
            .cloned()
            .unwrap_or_default()
        };
        let (pre, a1, a2) = (get("pre"), get("r1"), get("r2"));
        let post: Vec<f64> = a1.iter().chain(a2.iter()).copied().collect();
        out.insert(k, json!({"pre": stat(&pre), "r1": stat(&a1), "r2": stat(&a2), "post": stat(&post),
                             "r1_vs_pre": welch(&pre, &a1), "r2_vs_pre": welch(&pre, &a2), "post_vs_pre": welch(&pre, &post)}));
    }
    json!({"status": "SUCCESS", "regimes": {"pre": "< 2024-11-20", "r1": "2024-11-20 .. 2025-08-31", "r2": ">= 2025-09-01"},
           "settle_on_expiry": settle,
           "note": "short_straddle: seller points / spot, bps, before costs; trend_cont: 12:30->15:15 move signed by the 09:20->12:30 move",
           "cells": out})
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use core_types::{OhlcBar, SpotBar};

    /// Five strikes 25900..26100 around a 26000 index. `spot(m)` and `px(m)` give the index and every option's price.
    pub(crate) fn mkday(
        date: u32,
        tdte: u8,
        spot: impl Fn(usize) -> f32,
        px: impl Fn(usize) -> f32,
        oi: impl Fn(usize) -> u32,
    ) -> TradingDayData {
        let n = 5usize;
        let s = (0..MINUTES)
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
        for i in 0..n {
            for m in 0..MINUTES {
                let p = px(m);
                calls[i * MINUTES + m] = OhlcBar {
                    open: p,
                    high: p,
                    low: p,
                    close: p,
                    volume: 1,
                    oi: oi(i),
                };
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
            min_strike: 25900,
            n_strikes: n as u32,
            spot: s,
            puts: calls.clone(),
            calls,
        }
    }

    /// The straddle (2 x 50) is worth 2 x 30 at 15:15 before the rule change and 2 x 10 after it:
    /// sellers keep 40 points (15.4 bps) pre and 80 points (30.8 bps) in r2, and the Welch diff must say +15.4 bps.
    #[test]
    fn seller_points_split_by_regime() {
        let x = hhmm_to_idx("15:15");
        let day = |d: u32, v: f32| {
            mkday(
                d,
                3,
                |_| 26000.0,
                move |m| if m >= x { v } else { 50.0 },
                |_| 100,
            )
        };
        let days = vec![
            day(20240102, 30.0),
            day(20240103, 30.0),
            day(20251001, 10.0),
            day(20251002, 10.0),
        ];
        let r = run(&days, false);
        let c = &r["cells"]["short_straddle_e0920/tdte3+"];
        assert_eq!(c["pre"]["mean_bps"], 15.38);
        assert_eq!(c["r2"]["mean_bps"], 30.77);
        assert_eq!(c["r2_vs_pre"]["diff_bps"], 15.38);
        assert_eq!(c["r1"]["n"], 0.0);
    }
}
