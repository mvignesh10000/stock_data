//! `pcr-study`: do end-of-day positioning readings predict the index over the next days?
//! Signals per day (all from the cache's own chain, plus an optional participant file):
//! - `pcr_oi`: log(total put OI / total call OI) at 15:15, all strikes of the cached expiry.
//! - `pcr_vol`: log(put volume / call volume), 09:15-15:15.
//! - `fii_ratio`, `fii_chg`: FII index-futures long / (long + short) and its change from the previous file day, from
//!   `--participant FILE` (CSV `date,fii_long,fii_short`, date as YYYYMMDD or YYYY-MM-DD).
//! Each signal is turned into a z-score against its previous 60 days (past only, at least 40).
//! Targets from day i, in bps: `next_intraday` (day i+1, 09:20 to 15:15, what an intraday option holder gets),
//! `h1`, `h3`, `h12` (close of day i+h over close of day i). Buckets by z; IS = date < split.
//! For h3 and h12 the windows overlap, so their t is divided by sqrt(h) as a rough correction.
//! `--dates-out FILE` writes, per signal and bucket, the NEXT trading dates (for `allowed_dates`).

use core_types::TradingDayData;
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap};
use strategy_api::algotest::hhmm_to_idx;

const SIGNALS: [&str; 4] = ["pcr_oi", "pcr_vol", "fii_ratio", "fii_chg"];
const TARGETS: [(&str, usize); 4] = [("next_intraday", 1), ("h1", 1), ("h3", 3), ("h12", 12)];
const LOOKBACK: usize = 60;
const MIN_HIST: usize = 40;

fn bucket(z: f64) -> &'static str {
    if z <= -1.5 {
        "z<=-1.5"
    } else if z <= -0.5 {
        "-1.5<z<=-0.5"
    } else if z < 0.5 {
        "-0.5<z<0.5"
    } else if z < 1.5 {
        "0.5<=z<1.5"
    } else {
        "z>=1.5"
    }
}

pub fn read_participant(path: Option<&str>) -> HashMap<u32, (f64, f64)> {
    let mut m = HashMap::new();
    if let Some(p) = path {
        for l in std::fs::read_to_string(p)
            .expect("participant file")
            .lines()
        {
            let f: Vec<&str> = l.split(',').map(|x| x.trim()).collect();
            if f.len() < 3 {
                continue;
            }
            if let (Ok(d), Ok(a), Ok(b)) = (
                f[0].replace('-', "").parse::<u32>(),
                f[1].parse::<f64>(),
                f[2].parse::<f64>(),
            ) {
                m.insert(d, (a, b));
            }
        }
    }
    m
}

fn stat(xs: &[f64], h: usize) -> Value {
    let n = xs.len() as f64;
    if n < 2.0 {
        return json!({"n": n});
    }
    let mu = xs.iter().sum::<f64>() / n;
    let sd = (xs.iter().map(|x| (x - mu) * (x - mu)).sum::<f64>() / (n - 1.0)).sqrt();
    let t = if sd > 0.0 {
        mu / (sd / n.sqrt()) / (h as f64).sqrt()
    } else {
        0.0
    };
    let r = |x: f64| (x * 100.0).round() / 100.0;
    json!({"n": n, "mean_bps": r(mu), "t": r(t), "up": r(xs.iter().filter(|x| **x > 0.0).count() as f64 / n)})
}

pub fn run(
    days: &[TradingDayData],
    split: u32,
    part: &HashMap<u32, (f64, f64)>,
    dates_out: Option<&str>,
) -> Value {
    let (a, x) = (hhmm_to_idx("09:20"), hhmm_to_idx("15:15"));
    let n = days.len();
    let mut raw: Vec<[Option<f64>; 4]> = Vec::with_capacity(n);
    let mut prev_fii: Option<f64> = None;
    for d in days {
        let (mut poi, mut coi, mut pv, mut cv) = (0f64, 0f64, 0f64, 0f64);
        for i in 0..d.n_strikes as usize {
            let k = d.strike_at(i);
            if let Some(b) = d.bar(k, true, x) {
                coi += b.oi as f64;
            }
            if let Some(b) = d.bar(k, false, x) {
                poi += b.oi as f64;
            }
            for m in 0..=x {
                if let Some(b) = d.bar(k, true, m) {
                    cv += b.volume as f64;
                }
                if let Some(b) = d.bar(k, false, m) {
                    pv += b.volume as f64;
                }
            }
        }
        let lr = |p: f64, c: f64| {
            if p > 0.0 && c > 0.0 {
                Some((p / c).ln())
            } else {
                None
            }
        };
        let fii =
            part.get(&d.trade_date)
                .and_then(|(l, s)| if l + s > 0.0 { Some(l / (l + s)) } else { None });
        let chg = match (fii, prev_fii) {
            (Some(f), Some(p)) => Some(f - p),
            _ => None,
        };
        if fii.is_some() {
            prev_fii = fii;
        }
        raw.push([lr(poi, coi), lr(pv, cv), fii, chg]);
    }
    let close: Vec<f64> = days
        .iter()
        .map(|d| d.spot.last().unwrap().close as f64)
        .collect();
    let mut acc: BTreeMap<(u8, &str, &str, &str), Vec<f64>> = BTreeMap::new();
    let mut lists: BTreeMap<String, Vec<u32>> = BTreeMap::new();
    for i in 0..n {
        for (si, sname) in SIGNALS.iter().enumerate() {
            let Some(v) = raw[i][si] else { continue };
            let hist: Vec<f64> = raw[i.saturating_sub(LOOKBACK)..i]
                .iter()
                .filter_map(|r| r[si])
                .collect();
            if hist.len() < MIN_HIST {
                continue;
            }
            let mu = hist.iter().sum::<f64>() / hist.len() as f64;
            let sd = (hist.iter().map(|h| (h - mu) * (h - mu)).sum::<f64>()
                / (hist.len() - 1) as f64)
                .sqrt();
            if sd <= 0.0 {
                continue;
            }
            let b = bucket((v - mu) / sd);
            if i + 1 < n {
                lists
                    .entry(format!("{}/{}", sname, b))
                    .or_default()
                    .push(days[i + 1].trade_date);
            }
            for (tname, h) in TARGETS {
                if i + h >= n {
                    continue;
                }
                let r = if tname == "next_intraday" {
                    let sp = &days[i + 1].spot;
                    (sp[x].close as f64 / sp[a].close as f64 - 1.0) * 1e4
                } else {
                    (close[i + h] / close[i] - 1.0) * 1e4
                };
                for smp in [0u8, if days[i].trade_date < split { 1 } else { 2 }] {
                    acc.entry((smp, sname, tname, b)).or_default().push(r);
                }
            }
        }
    }
    let names = ["all", "in_sample", "out_of_sample"];
    let mut out: BTreeMap<String, BTreeMap<&str, Value>> = BTreeMap::new();
    for ((smp, s, t, b), xs) in &acc {
        let h = TARGETS
            .iter()
            .find(|(n, _)| n == t)
            .map(|x| x.1)
            .unwrap_or(1);
        out.entry(format!("{}/{}/{}", names[*smp as usize], s, t))
            .or_default()
            .insert(b, stat(xs, h));
    }
    if let Some(p) = dates_out {
        std::fs::write(p, serde_json::to_string(&lists).unwrap()).expect("write dates");
    }
    json!({"status": "SUCCESS", "split": split, "days": n, "participant_days": part.len(), "lookback": LOOKBACK,
           "note": "mean_bps of the index over the target window after a day in the bucket; h3/h12 t divided by sqrt(h) for overlap",
           "cells": out})
}

#[cfg(test)]
mod tests {
    use super::*;
    use core_types::{OhlcBar, SpotBar, MINUTES};

    /// 80 days; put OI swings day to day and the index rises 50 bps on the day after a high-PCR day.
    /// The top bucket of pcr_oi must show the rise in next_intraday and its next dates must be listed.
    #[test]
    fn high_pcr_day_maps_to_next_day_rise() {
        let (step, k0, n) = (50u32, 25900u32, 5u32);
        let hi = |i: usize| i % 10 == 9;
        let mut days = vec![];
        for i in 0..80usize {
            let up = i > 0 && hi(i - 1);
            let spot: Vec<SpotBar> = (0..MINUTES)
                .map(|m| {
                    let c = if up {
                        26000.0 * (1.0 + 0.005 * m as f32 / MINUTES as f32)
                    } else {
                        26000.0
                    };
                    SpotBar {
                        open: c,
                        high: c,
                        low: c,
                        close: c,
                    }
                })
                .collect();
            let poi = if hi(i) {
                3000
            } else {
                1000 + (i % 3) as u32 * 50
            };
            let mut calls = vec![OhlcBar::default(); n as usize * MINUTES];
            let mut puts = calls.clone();
            for j in 0..n as usize * MINUTES {
                calls[j] = OhlcBar {
                    open: 10.0,
                    high: 10.0,
                    low: 10.0,
                    close: 10.0,
                    volume: 10,
                    oi: 1000,
                };
                puts[j] = OhlcBar {
                    open: 10.0,
                    high: 10.0,
                    low: 10.0,
                    close: 10.0,
                    volume: 10,
                    oi: poi,
                };
            }
            let date = 20250101 + i as u32; // dates only need to be increasing here
            days.push(TradingDayData {
                trade_date: date,
                expiry_date: date,
                dte: 0,
                expiry_rank: 0,
                weekday: 2,
                tdte: 0,
                strike_step: step,
                min_strike: k0,
                n_strikes: n,
                spot,
                calls,
                puts,
            });
        }
        let tmp = std::env::temp_dir().join("pcr_dates_test.json");
        let rep = run(&days, 20250101, &HashMap::new(), tmp.to_str());
        let top = &rep["cells"]["all/pcr_oi/next_intraday"]["z>=1.5"];
        assert!(
            top["mean_bps"].as_f64().unwrap() > 40.0,
            "{}",
            rep["cells"]["all/pcr_oi/next_intraday"]
        );
        let lists: Value = serde_json::from_str(&std::fs::read_to_string(&tmp).unwrap()).unwrap();
        assert!(!lists["pcr_oi/z>=1.5"].as_array().unwrap().is_empty());
        let _ = std::fs::remove_file(tmp);
    }
}
