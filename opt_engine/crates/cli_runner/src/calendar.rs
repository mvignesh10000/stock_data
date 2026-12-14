//! `calendar-study`: day-level index returns on turn-of-month and holiday-adjacent days vs all other days.
//! Trading days are the cache's days (a missing data day looks like a holiday, so pass `--holidays FILE`, one
//! YYYYMMDD or YYYY-MM-DD per line, from the NSE holiday list when you have it).
//! Tags: `tom-2`, `tom-1` (last two trading days of a month), `tom+1`..`tom+3` (first three), `tom` (any of
//! those), `pre_hol` (the next weekday is a holiday), `post_hol`, `other` (none of these).
//! Returns in bps: `gap` = open / previous close, `day` = 15:15 / 09:20 (what an intraday option holder sees),
//! `range` = (high - low) / open over 09:20-15:15. Prints a JSON summary by tag and sample (all, date < split,
//! date >= split) and writes the date list of each tag to `--dates-out` so configs can use `allowed_dates`.

use core_types::TradingDayData;
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashSet};
use strategy_api::algotest::hhmm_to_idx;

pub(crate) fn days_from_civil(d: u32) -> i64 {
    let (y, m, dd) = (
        (d / 10000) as i64,
        ((d / 100) % 100) as i64,
        (d % 100) as i64,
    );
    let y = if m <= 2 { y - 1 } else { y };
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let doy = (153 * (if m > 2 { m - 3 } else { m + 9 }) + 2) / 5 + dd - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146097 + doe - 719468
}

/// 0 = Monday .. 6 = Sunday
pub(crate) fn weekday(n: i64) -> i64 {
    (n + 3).rem_euclid(7)
}

fn next_weekday(n: i64) -> i64 {
    let mut x = n + 1;
    while weekday(x) >= 5 {
        x += 1;
    }
    x
}

fn prev_weekday(n: i64) -> i64 {
    let mut x = n - 1;
    while weekday(x) >= 5 {
        x -= 1;
    }
    x
}

pub fn read_dates(path: Option<&str>) -> HashSet<u32> {
    let mut s = HashSet::new();
    if let Some(p) = path {
        for l in std::fs::read_to_string(p).expect("holidays file").lines() {
            if let Ok(d) = l
                .split(',')
                .next()
                .unwrap_or("")
                .trim()
                .replace('-', "")
                .parse::<u32>()
            {
                s.insert(d);
            }
        }
    }
    s
}

#[derive(Default)]
struct Acc {
    v: Vec<[f64; 3]>,
}

fn stat(xs: &[f64]) -> Value {
    let n = xs.len() as f64;
    if n < 2.0 {
        return json!({"n": n});
    }
    let mu = xs.iter().sum::<f64>() / n;
    let sd = (xs.iter().map(|x| (x - mu) * (x - mu)).sum::<f64>() / (n - 1.0)).sqrt();
    let up = xs.iter().filter(|x| **x > 0.0).count() as f64 / n;
    let r = |x: f64| (x * 100.0).round() / 100.0;
    json!({"n": n, "mean": r(mu), "t": r(if sd > 0.0 { mu / (sd / n.sqrt()) } else { 0.0 }), "up": r(up), "mean_abs": r(xs.iter().map(|x| x.abs()).sum::<f64>() / n)})
}

pub fn run(
    days: &[TradingDayData],
    split: u32,
    holidays: &HashSet<u32>,
    dates_out: Option<&str>,
) -> Value {
    let (a, b) = (hhmm_to_idx("09:20"), hhmm_to_idx("15:15"));
    let hol: HashSet<i64> = holidays.iter().map(|d| days_from_civil(*d)).collect();
    let cache: HashSet<i64> = days.iter().map(|d| days_from_civil(d.trade_date)).collect();
    // a weekday is a non-trading day if it is in the holiday file, or (without a file) missing from the cache
    let closed = |n: i64| {
        if hol.is_empty() {
            !cache.contains(&n)
        } else {
            hol.contains(&n)
        }
    };
    let mut tags: BTreeMap<(u8, &'static str), Acc> = BTreeMap::new();
    let mut lists: BTreeMap<&'static str, Vec<u32>> = BTreeMap::new();
    for (i, d) in days.iter().enumerate() {
        let n = days_from_civil(d.trade_date);
        let month = d.trade_date / 100;
        let mut t: Vec<&'static str> = vec![];
        // position in the month from the cache's own trading days
        let after: Vec<u32> = days[i + 1..]
            .iter()
            .take(2)
            .map(|x| x.trade_date / 100)
            .collect();
        let before: Vec<u32> = days[..i]
            .iter()
            .rev()
            .take(3)
            .map(|x| x.trade_date / 100)
            .collect();
        if after.first().map(|m| *m != month).unwrap_or(false) {
            t.push("tom-1");
        } else if after.len() == 2 && after[0] == month && after[1] != month {
            t.push("tom-2");
        }
        let k = before.iter().take_while(|m| **m == month).count();
        if before.len() == 3 && k < 3 {
            t.push(["tom+1", "tom+2", "tom+3"][k]);
        }
        if !t.is_empty() {
            t.push("tom");
        }
        if closed(next_weekday(n)) {
            t.push("pre_hol");
        }
        if closed(prev_weekday(n)) {
            t.push("post_hol");
        }
        if t.is_empty() {
            t.push("other");
        }
        let sp = &d.spot;
        let prev_close = if i > 0 {
            Some(days[i - 1].spot.last().unwrap().close as f64)
        } else {
            None
        };
        let open = sp[0].open as f64;
        let gap = prev_close.map(|c| (open / c - 1.0) * 1e4);
        let day_r = (sp[b].close as f64 / sp[a].close as f64 - 1.0) * 1e4;
        let hi = sp[a..=b]
            .iter()
            .map(|x| x.high as f64)
            .fold(f64::MIN, f64::max);
        let lo = sp[a..=b]
            .iter()
            .map(|x| x.low as f64)
            .fold(f64::MAX, f64::min);
        let range = (hi - lo) / open * 1e4;
        for tag in &t {
            lists.entry(tag).or_default().push(d.trade_date);
            for smp in [0u8, if d.trade_date < split { 1 } else { 2 }] {
                tags.entry((smp, tag))
                    .or_default()
                    .v
                    .push([gap.unwrap_or(f64::NAN), day_r, range]);
            }
        }
    }
    let names = ["all", "in_sample", "out_of_sample"];
    let mut out: BTreeMap<String, Value> = BTreeMap::new();
    for ((smp, tag), acc) in &tags {
        let col = |j: usize| -> Vec<f64> {
            acc.v
                .iter()
                .map(|r| r[j])
                .filter(|x| x.is_finite())
                .collect()
        };
        out.insert(
            format!("{}/{}", names[*smp as usize], tag),
            json!({"gap_bps": stat(&col(0)), "day_bps": stat(&col(1)), "range_bps": stat(&col(2))}),
        );
    }
    if let Some(p) = dates_out {
        std::fs::write(p, serde_json::to_string(&lists).unwrap()).expect("write dates");
    }
    json!({"status": "SUCCESS", "split": split, "holidays_from": if hol.is_empty() { "cache gaps" } else { "file" }, "tags": out})
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn civil_dates_and_weekdays() {
        assert_eq!(days_from_civil(19700101), 0);
        assert_eq!(weekday(days_from_civil(20261213)), 6); // Sunday
        assert_eq!(weekday(days_from_civil(20261211)), 4); // Friday
        assert_eq!(
            next_weekday(days_from_civil(20261211)),
            days_from_civil(20261214)
        );
        assert_eq!(
            prev_weekday(days_from_civil(20261214)),
            days_from_civil(20261211)
        );
    }
}
