//! `flow-study`: does intraday option order flow (see `strategy_api::flow`) predict the index?
//! At every `--every` minutes from `--from-time` to `--to-time`, computes the `vol` and `oi` flows, and the index
//! move from the NEXT minute (m+1) to m+1+h for h = 15, 30, 60 and to 15:15, in bps, signed by the flow's sign:
//! a positive mean means the index went the way the flow pointed. Buckets by |flow|, by trading days to expiry and
//! by sample (all, date < split, date >= split). t-stats are clustered by day.

use core_types::{TradingDayData, MINUTES};
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap};
use strategy_api::algotest::hhmm_to_idx;
use strategy_api::flow::flow_at;
use strategy_api::MarketView;

const EDGES: [f64; 3] = [0.1, 0.2, 0.4];
const HS: [&str; 4] = ["h15", "h30", "h60", "to1515"];

fn bucket(a: f64) -> usize {
    EDGES.iter().position(|&e| a < e).unwrap_or(EDGES.len())
}

fn bucket_name(i: usize) -> String {
    let lo = if i == 0 { 0.0 } else { EDGES[i - 1] };
    if i == EDGES.len() {
        format!("|f|>={}", lo)
    } else {
        format!("{}<=|f|<{}", lo, EDGES[i])
    }
}

fn dte_group(t: u8) -> &'static str {
    match t {
        0 => "tdte0",
        1 | 2 => "tdte1-2",
        _ => "tdte3+",
    }
}

fn r2(x: f64) -> f64 {
    (x * 100.0).round() / 100.0
}

pub fn run(
    days: &[TradingDayData],
    split: u32,
    from_t: &str,
    to_t: &str,
    every: usize,
    window: usize,
    k_steps: i64,
) -> Value {
    let (m0, m1, x) = (hhmm_to_idx(from_t), hhmm_to_idx(to_t), hhmm_to_idx("15:15"));
    // (sample, group, signal, horizon, bucket) -> (n obs, sum, per-day means)
    let mut cells: BTreeMap<(u8, &'static str, &'static str, usize, usize), (f64, f64, Vec<f64>)> =
        BTreeMap::new();
    let mut n_days = [0f64; 3];
    for day in days {
        let samples = [0u8, if day.trade_date < split { 1 } else { 2 }];
        for s in samples {
            n_days[s as usize] += 1.0;
        }
        let g = dte_group(day.tdte);
        let s: Vec<f64> = day.spot.iter().map(|b| b.close as f64).collect();
        let mut dc: HashMap<(&'static str, usize, usize), (f64, f64)> = HashMap::new();
        let mut m = m0;
        while m <= m1 && m + 1 < MINUTES {
            let (v, o) = flow_at(&MarketView::new(day, m), window, k_steps);
            for (name, f) in [("vol", v), ("oi", o)] {
                let Some(f) = f else { continue };
                if f == 0.0 {
                    continue;
                }
                let sg = f.signum();
                let ends = [m + 16, m + 31, m + 61, x];
                for (hi, &e) in ends.iter().enumerate() {
                    if e >= MINUTES || e <= m + 1 {
                        continue;
                    }
                    let r = sg * (s[e] / s[m + 1] - 1.0) * 1e4;
                    let c = dc.entry((name, hi, bucket(f.abs()))).or_default();
                    c.0 += 1.0;
                    c.1 += r;
                }
            }
            m += every.max(1);
        }
        for ((name, hi, bk), (n, sum)) in dc {
            for smp in samples {
                for grp in [g, "all"] {
                    let c = cells.entry((smp, grp, name, hi, bk)).or_default();
                    c.0 += n;
                    c.1 += sum;
                    c.2.push(sum / n);
                }
            }
        }
    }
    let names = ["all", "in_sample", "out_of_sample"];
    let mut out: BTreeMap<String, Vec<Value>> = BTreeMap::new();
    for ((smp, grp, name, hi, bk), (n, sum, dm)) in &cells {
        let nd = dm.len() as f64;
        let mu = dm.iter().sum::<f64>() / nd;
        let var = if nd > 1.0 {
            dm.iter().map(|x| (x - mu) * (x - mu)).sum::<f64>() / (nd - 1.0)
        } else {
            0.0
        };
        let t = if var > 0.0 {
            mu / (var / nd).sqrt()
        } else {
            0.0
        };
        out.entry(format!("{}/{}/{}/{}", names[*smp as usize], grp, name, HS[*hi])).or_default().push(json!({
            "bucket": bucket_name(*bk), "n": n, "days": nd, "per_day": r2(n / n_days[*smp as usize].max(1.0)),
            "spot_bps": r2(sum / n), "t_days": r2(t)
        }));
    }
    json!({"status": "SUCCESS", "split": split, "days": n_days, "window": window, "k_steps": k_steps, "every": every,
           "note": "spot_bps: mean index move from m+1 to the horizon, signed by the flow's sign; >0 = index went the flow's way",
           "cells": out})
}
