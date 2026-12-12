//! `settle-study`: do expiry-day option quotes in the last hour price the 15:00-15:30 settlement average
//! correctly? For every expiry day, every 5 minutes from 14:45 and every strike within 8 steps of spot,
//! compare the option's close with its payoff at settlement. Writes one CSV row per (day, minute, strike,
//! side) and prints a JSON summary bucketed by minute and by moneyness against the projected settlement
//! (in units of its remaining sd), in-sample (date < split) and out-of-sample.
//! `--official FILE` (CSV `date,close`, e.g. the index's daily close on expiry days) also checks the
//! settlement proxy against the exchange close and adds that payoff.
//! Also: `momentum` = correlation of r(09:20->15:00) with r(15:00->settlement proxy), all days and expiry days;
//! `pin` = how often the settlement lands near the 14:30 largest-OI strike vs near the 14:30 ATM strike.

use core_types::TradingDayData;
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap};
use std::io::Write;
use strategy_api::settle::{bachelier, project, settlement_proxy, sigma1, WINDOW_START};

const MINUTES_AT: [usize; 10] = [329, 334, 339, 344, 349, 354, 359, 364, 369, 372];
const EDGES: [f64; 7] = [-2.0, -1.0, -0.5, 0.0, 0.5, 1.0, 2.0];

fn bucket(x: f64) -> usize {
    EDGES.iter().position(|&e| x <= e).unwrap_or(EDGES.len())
}

fn bucket_name(i: usize) -> String {
    let lo = if i == 0 { "-inf".to_string() } else { format!("{}", EDGES[i - 1]) };
    let hi = if i == EDGES.len() { "inf".to_string() } else { format!("{}", EDGES[i]) };
    format!("({},{}]", lo, hi)
}

#[derive(Default)]
struct Acc {
    n: f64,
    prem: f64,
    pay: f64,
    d: f64,
    d2: f64,
}

impl Acc {
    fn add(&mut self, prem: f64, pay: f64) {
        let d = prem - pay;
        self.n += 1.0;
        self.prem += prem;
        self.pay += pay;
        self.d += d;
        self.d2 += d * d;
    }
    fn out(&self) -> Value {
        if self.n < 2.0 {
            return json!({"n": self.n});
        }
        let mu = self.d / self.n;
        let var = (self.d2 / self.n - mu * mu).max(0.0) * self.n / (self.n - 1.0);
        let t = if var > 0.0 { mu / (var / self.n).sqrt() } else { 0.0 };
        json!({"n": self.n, "prem": (self.prem / self.n * 100.0).round() / 100.0, "payoff": (self.pay / self.n * 100.0).round() / 100.0,
               "seller_edge": (mu * 100.0).round() / 100.0, "t": (t * 100.0).round() / 100.0})
    }
}

fn read_official(path: Option<&str>) -> HashMap<u32, f64> {
    let mut m = HashMap::new();
    if let Some(p) = path {
        for line in std::fs::read_to_string(p).expect("official closes").lines() {
            let mut it = line.split(',');
            if let (Some(d), Some(c)) = (it.next(), it.next()) {
                if let (Ok(d), Ok(c)) = (d.trim().replace('-', "").parse::<u32>(), c.trim().parse::<f64>()) {
                    m.insert(d, c);
                }
            }
        }
    }
    m
}

pub fn run(days: &[TradingDayData], out: &str, official: Option<&str>, split: u32) -> Value {
    let off = read_official(official);
    let mut f = std::io::BufWriter::new(std::fs::File::create(out).expect("create out"));
    writeln!(f, "date,time,spot,proj,sd,avg,strike,right,close,model,euro_spot,payoff,payoff_official").unwrap();
    // key: (sample, minute, bucket) -> Acc ; sample 0 = all, 1 = in-sample, 2 = out-of-sample
    let mut acc: BTreeMap<(u8, usize, usize), Acc> = BTreeMap::new();
    let mut acc_off: BTreeMap<(usize, usize), Acc> = BTreeMap::new();
    let (mut proxy_err, mut last_err) = (vec![], vec![]);
    let mut n_days = 0;
    for day in days.iter().filter(|d| d.tdte == 0) {
        let spot = &day.spot;
        if spot.iter().skip(WINDOW_START).any(|b| b.close <= 0.0) {
            continue;
        }
        n_days += 1;
        let settle = settlement_proxy(spot);
        let offc = off.get(&day.trade_date).copied();
        if let Some(o) = offc {
            proxy_err.push((settle - o).abs());
            last_err.push((spot[spot.len() - 1].close as f64 - o).abs());
        }
        let step = day.strike_step as f64;
        for &m in MINUTES_AT.iter() {
            let s = spot[m].close as f64;
            let sig = sigma1(spot, m);
            let (p, sd, avg) = project(spot, m, sig);
            let euro_sd = sig * s * ((spot.len() - 1 - m) as f64 + 1.0).sqrt();
            let atm = (s / step).round() * step;
            for j in -8i64..=8 {
                let k = atm + j as f64 * step;
                for &is_call in &[true, false] {
                    let b = match day.bar(k as u32, is_call, m) {
                        Some(b) if b.volume > 0 => *b,
                        _ => continue,
                    };
                    let prem = b.close as f64;
                    let pay = if is_call { (settle - k).max(0.0) } else { (k - settle).max(0.0) };
                    let model = bachelier(p, sd, k, is_call);
                    let euro = bachelier(s, euro_sd, k, is_call);
                    let pay_off = offc.map(|o| if is_call { (o - k).max(0.0) } else { (k - o).max(0.0) });
                    writeln!(f, "{},{},{:.2},{:.2},{:.3},{:.2},{},{},{:.2},{:.3},{:.3},{:.2},{}", day.trade_date, core_types::minute_to_hhmm(m), s, p, sd,
                             if avg.is_nan() { 0.0 } else { avg }, k, if is_call { "CE" } else { "PE" }, prem, model, euro, pay,
                             pay_off.map(|x| format!("{:.2}", x)).unwrap_or_default()).unwrap();
                    let x = if sd > 1e-9 { if is_call { (k - p) / sd } else { (p - k) / sd } } else { 0.0 };
                    let bk = bucket(x);
                    let samp = if day.trade_date < split { 1 } else { 2 };
                    acc.entry((0, m, bk)).or_default().add(prem, pay);
                    acc.entry((samp, m, bk)).or_default().add(prem, pay);
                    if let Some(po) = pay_off {
                        acc_off.entry((m, bk)).or_default().add(prem, po);
                    }
                }
            }
        }
    }
    // momentum pre-check: key (expiry_only, sample) -> (x, y) pairs
    let mut mom: BTreeMap<(u8, u8), Vec<(f64, f64)>> = BTreeMap::new();
    for day in days {
        let sp = &day.spot;
        if sp[4].close <= 0.0 || sp[344].close <= 0.0 || sp.iter().skip(WINDOW_START).any(|b| b.close <= 0.0) {
            continue;
        }
        let x = sp[344].close as f64 / sp[4].close as f64 - 1.0;
        let y = settlement_proxy(sp) / sp[344].close as f64 - 1.0;
        let samp = if day.trade_date < split { 1 } else { 2 };
        for e in if day.tdte == 0 { vec![0u8, 1] } else { vec![0u8] } {
            mom.entry((e, 0)).or_default().push((x, y));
            mom.entry((e, samp)).or_default().push((x, y));
        }
    }
    let corr = |v: &Vec<(f64, f64)>| -> Value {
        let n = v.len() as f64;
        if n < 3.0 { return json!({"n": n}); }
        let (mx, my) = (v.iter().map(|a| a.0).sum::<f64>() / n, v.iter().map(|a| a.1).sum::<f64>() / n);
        let (mut sxy, mut sxx, mut syy) = (0.0, 0.0, 0.0);
        for (x, y) in v { sxy += (x - mx) * (y - my); sxx += (x - mx).powi(2); syy += (y - my).powi(2); }
        let r = if sxx > 0.0 && syy > 0.0 { sxy / (sxx * syy).sqrt() } else { 0.0 };
        let t = r * ((n - 2.0) / (1.0 - r * r).max(1e-12)).sqrt();
        let hit = v.iter().filter(|a| a.0 != 0.0 && a.1 != 0.0).map(|a| ((a.0 > 0.0) == (a.1 > 0.0)) as u32 as f64).sum::<f64>() / n;
        json!({"n": n, "corr": (r * 1000.0).round() / 1000.0, "t": (t * 100.0).round() / 100.0, "same_sign_share": (hit * 1000.0).round() / 1000.0})
    };
    let momentum: Vec<Value> = mom.iter().map(|((e, s), v)| { let mut o = corr(v); o["days"] = json!(if *e == 1 { "expiry" } else { "all" }); o["sample"] = json!(["all", "in", "out"][*s as usize]); o }).collect();
    // pin pre-check at 14:30 (bar 314)
    let mut pin: BTreeMap<u8, [f64; 5]> = BTreeMap::new(); // n, kstar<=25, kstar<=50, atm<=25, atm<=50
    for day in days.iter().filter(|d| d.tdte == 0) {
        let sp = &day.spot;
        if sp[314].close <= 0.0 || sp.iter().skip(WINDOW_START).any(|b| b.close <= 0.0) {
            continue;
        }
        let step = day.strike_step as i64;
        let atm = ((sp[314].close as f64 / step as f64).round() as i64) * step;
        let mut best: Option<(u64, i64)> = None;
        for j in -6i64..=6 {
            let k = atm + j * step;
            if k <= 0 { continue; }
            let oi = day.bar(k as u32, true, 314).map(|b| b.oi as u64).unwrap_or(0) + day.bar(k as u32, false, 314).map(|b| b.oi as u64).unwrap_or(0);
            if best.map(|b| oi > b.0).unwrap_or(true) { best = Some((oi, k)); }
        }
        let kstar = match best { Some((oi, k)) if oi > 0 => k as f64, _ => continue };
        let st = settlement_proxy(sp);
        let samp = if day.trade_date < split { 1 } else { 2 };
        for s in [0u8, samp] {
            let a = pin.entry(s).or_insert([0.0; 5]);
            a[0] += 1.0;
            a[1] += ((st - kstar).abs() <= 25.0) as u8 as f64;
            a[2] += ((st - kstar).abs() <= 50.0) as u8 as f64;
            a[3] += ((st - atm as f64).abs() <= 25.0) as u8 as f64;
            a[4] += ((st - atm as f64).abs() <= 50.0) as u8 as f64;
        }
    }
    let pin_out: Vec<Value> = pin.iter().map(|(s, a)| json!({"sample": (["all", "in", "out"][*s as usize]), "days": a[0],
        "maxoi_within25": (a[1] / a[0] * 1000.0).round() / 1000.0, "maxoi_within50": (a[2] / a[0] * 1000.0).round() / 1000.0,
        "atm_within25": (a[3] / a[0] * 1000.0).round() / 1000.0, "atm_within50": (a[4] / a[0] * 1000.0).round() / 1000.0})).collect();
    let mut table: Vec<Value> = vec![];
    for ((samp, m, bk), a) in acc.iter() {
        let mut v = a.out();
        v["sample"] = json!(["all", "in", "out"][*samp as usize]);
        v["time"] = json!(core_types::minute_to_hhmm(*m));
        v["otm_sd"] = json!(bucket_name(*bk));
        table.push(v);
    }
    let off_table: Vec<Value> = acc_off.iter().map(|((m, bk), a)| { let mut v = a.out(); v["time"] = json!(core_types::minute_to_hhmm(*m)); v["otm_sd"] = json!(bucket_name(*bk)); v }).collect();
    let q = |v: &mut Vec<f64>, p: f64| -> f64 {
        if v.is_empty() { return f64::NAN; }
        v.sort_by(|a, b| a.partial_cmp(b).unwrap());
        v[((v.len() - 1) as f64 * p).round() as usize]
    };
    json!({"status": "SUCCESS", "expiry_days": n_days, "split": split, "rows_csv": out,
           "proxy_check": {"days": proxy_err.len(), "proxy_abs_err_median": q(&mut proxy_err, 0.5), "proxy_abs_err_p95": q(&mut proxy_err, 0.95),
                           "last_close_abs_err_median": q(&mut last_err, 0.5), "last_close_abs_err_p95": q(&mut last_err, 0.95)},
           "note": "seller_edge = mean(close - payoff) in premium points per option, before costs; otm_sd = (strike - projected settlement)/sd for calls, mirrored for puts",
           "momentum": momentum, "pin": pin_out, "table": table, "table_official_payoff": off_table})
}
