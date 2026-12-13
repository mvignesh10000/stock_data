//! `lead-study`: does the options' synthetic forward move ahead of the index, and does the forward keep going
//! (follow) or snap back (fade) afterwards? For every minute from `--from-time` to `--to-time` with a valid
//! deviation d (bps of spot, see `strategy_api::lead`), measures from the NEXT minute (m+1) to m+1+h, for
//! h in 1, 5, 15: the forward's move dF and the index's move dS, both in bps and signed by sign(d), so a
//! positive mean means "continues in the direction of d" and a negative one "reverts".
//! Buckets by |d|, by trading days to expiry (0, 1-2, 3+) and by sample (all, in-sample date < split, out-of-sample).
//! The t-stat is clustered by day: each day contributes one mean per cell.

use core_types::{TradingDayData, MINUTES};
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap};
use strategy_api::algotest::hhmm_to_idx;
use strategy_api::lead::{deviation, forward_series};

const EDGES: [f64; 4] = [1.0, 2.0, 4.0, 8.0];
const HS: [usize; 3] = [1, 5, 15];

fn bucket(abs_bps: f64) -> usize {
    EDGES
        .iter()
        .position(|&e| abs_bps < e)
        .unwrap_or(EDGES.len())
}

fn bucket_name(i: usize) -> String {
    let lo = if i == 0 { 0.0 } else { EDGES[i - 1] };
    if i == EDGES.len() {
        format!("|d|>={}", lo)
    } else {
        format!("{}<=|d|<{}", lo, EDGES[i])
    }
}

fn dte_group(t: u8) -> &'static str {
    match t {
        0 => "tdte0",
        1 | 2 => "tdte1-2",
        _ => "tdte3+",
    }
}

#[derive(Default)]
struct Cell {
    n: f64,
    sum_f: f64,
    sum_s: f64,
    days: Vec<f64>, // per-day mean of signed dF
}

#[derive(Default)]
struct DayCell {
    n: f64,
    f: f64,
    s: f64,
}

fn r2(x: f64) -> f64 {
    (x * 100.0).round() / 100.0
}

pub fn run(
    days: &[TradingDayData],
    split: u32,
    from_m: &str,
    to_m: &str,
    window: usize,
    min_valid: usize,
) -> Value {
    let (m0, m1) = (hhmm_to_idx(from_m), hhmm_to_idx(to_m));
    let mut cells: BTreeMap<(u8, &'static str, usize, usize), Cell> = BTreeMap::new();
    let mut n_days = [0f64; 3];
    for day in days {
        let fwd = forward_series(day);
        let s: Vec<f64> = day.spot.iter().map(|b| b.close as f64).collect();
        let b: Vec<Option<f64>> = fwd.iter().zip(&s).map(|(f, s)| f.map(|f| f - s)).collect();
        let samples: [u8; 2] = [0, if day.trade_date < split { 1 } else { 2 }];
        for &smp in &samples {
            n_days[smp as usize] += 1.0;
        }
        let g = dte_group(day.tdte);
        let mut dc: HashMap<(usize, usize), DayCell> = HashMap::new();
        for m in m0..=m1.min(MINUTES - 2) {
            let Some(d) = deviation(&b, m, window, min_valid) else {
                continue;
            };
            let dbps = d / s[m] * 1e4;
            if dbps == 0.0 {
                continue;
            }
            let sg = dbps.signum();
            let bk = bucket(dbps.abs());
            for (hi, &h) in HS.iter().enumerate() {
                let e = m + 1 + h;
                if e >= MINUTES {
                    continue;
                }
                let (Some(f0), Some(f1)) = (fwd[m + 1], fwd[e]) else {
                    continue;
                };
                let df = sg * (f1 - f0) / s[m] * 1e4;
                let ds = sg * (s[e] - s[m + 1]) / s[m] * 1e4;
                let c = dc.entry((hi, bk)).or_default();
                c.n += 1.0;
                c.f += df;
                c.s += ds;
            }
        }
        for ((hi, bk), c) in dc {
            for &smp in &samples {
                for grp in [g, "all"] {
                    let cell = cells.entry((smp, grp, hi, bk)).or_default();
                    cell.n += c.n;
                    cell.sum_f += c.f;
                    cell.sum_s += c.s;
                    cell.days.push(c.f / c.n);
                }
            }
        }
    }
    let names = ["all", "in_sample", "out_of_sample"];
    let mut out: BTreeMap<String, Vec<Value>> = BTreeMap::new();
    for ((smp, grp, hi, bk), c) in &cells {
        let nd = c.days.len() as f64;
        let mu = c.days.iter().sum::<f64>() / nd;
        let var = if nd > 1.0 {
            c.days.iter().map(|x| (x - mu) * (x - mu)).sum::<f64>() / (nd - 1.0)
        } else {
            0.0
        };
        let t = if var > 0.0 {
            mu / (var / nd).sqrt()
        } else {
            0.0
        };
        out.entry(format!("{}/{}/h{}", names[*smp as usize], grp, HS[*hi]))
            .or_default()
            .push(json!({
                "bucket": bucket_name(*bk), "n": c.n, "days": nd,
                "per_day": r2(c.n / n_days[*smp as usize].max(1.0)),
                "fwd_bps": r2(c.sum_f / c.n), "spot_bps": r2(c.sum_s / c.n), "t_days": r2(t)
            }));
    }
    json!({"status": "SUCCESS", "split": split, "days": n_days, "from": from_m, "to": to_m, "window": window,
           "note": "fwd_bps/spot_bps: mean move from m+1 to m+1+h signed by sign(d); >0 continues, <0 reverts",
           "cells": out})
}

#[cfg(test)]
mod tests {
    use super::*;
    use core_types::{OhlcBar, SpotBar};

    /// Forward steps up 20 points at 11:00 and keeps rising 2 points a minute for an hour; index flat.
    /// Minutes inside the ramp (|d| >= 8 bps) must show a positive signed forward move and zero index move.
    #[test]
    fn continuation_shows_as_positive_forward_move() {
        let (step, k0, n) = (50u32, 25700u32, 13u32);
        let spot: Vec<SpotBar> = (0..MINUTES)
            .map(|_| SpotBar {
                open: 26000.0,
                high: 26000.0,
                low: 26000.0,
                close: 26000.0,
            })
            .collect();
        let jump = hhmm_to_idx("11:00");
        let (mut calls, mut puts) = (
            vec![OhlcBar::default(); n as usize * MINUTES],
            vec![OhlcBar::default(); n as usize * MINUTES],
        );
        for i in 0..n as usize {
            let k = (k0 + i as u32 * step) as f32;
            for m in 0..MINUTES {
                let f = if m < jump {
                    26000.0
                } else {
                    26020.0 + 2.0 * (m - jump).min(60) as f32
                };
                let (c, p) = ((f - k).max(0.0) + 60.0, (k - f).max(0.0) + 60.0);
                calls[i * MINUTES + m] = OhlcBar {
                    open: c,
                    high: c,
                    low: c,
                    close: c,
                    volume: 100,
                    oi: 1000,
                };
                puts[i * MINUTES + m] = OhlcBar {
                    open: p,
                    high: p,
                    low: p,
                    close: p,
                    volume: 100,
                    oi: 1000,
                };
            }
        }
        let day = TradingDayData {
            trade_date: 20250805,
            expiry_date: 20250807,
            dte: 2,
            expiry_rank: 0,
            weekday: 2,
            tdte: 2,
            strike_step: step,
            min_strike: k0,
            n_strikes: n,
            spot,
            calls,
            puts,
        };
        let rep = run(
            std::slice::from_ref(&day),
            20250101,
            "09:45",
            "15:00",
            30,
            20,
        );
        let cell = &rep["cells"]["out_of_sample/all/h5"];
        let top = cell
            .as_array()
            .unwrap()
            .iter()
            .find(|c| c["bucket"] == "|d|>=8")
            .expect("bucket");
        assert!(
            top["fwd_bps"].as_f64().unwrap() > 3.0 && top["spot_bps"].as_f64().unwrap() == 0.0,
            "{}",
            top
        );
    }
}
