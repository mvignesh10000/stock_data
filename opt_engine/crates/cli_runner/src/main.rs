//! `opt_engine` — headless CLI for the agent loop.
//!
//!   opt_engine build-cache --parquet-dir DIR [--parquet-dir DIR2 ...] --out FILE [--rank 0] [--step 50]
//!   opt_engine info        --cache FILE
//!   opt_engine backtest    --cache FILE --strategy-config CFG.json [--date-from N] [--date-to N] --out OUT.json
//!   opt_engine batch-sweep --cache FILE --batch-file GRID.jsonl [--date-from N] [--date-to N] --out OUT.json [--with-daily]
//!   opt_engine settle-study --cache FILE --out ROWS.csv [--date-from N] [--date-to N] [--official CLOSES.csv] [--split N]
//!   opt_engine lead-study --cache FILE [--date-from N] [--date-to N] [--split N] [--from-time 09:45] [--to-time 15:00] [--window 30] [--min-valid 20]
//!   opt_engine flow-study --cache FILE [--date-from N] [--date-to N] [--split N] [--from-time 10:00] [--to-time 14:30] [--every 5] [--window 30] [--k-steps 3]
//!   opt_engine pcr-study --cache FILE [--date-from N] [--date-to N] [--split N] [--participant FII.csv] [--dates-out DATES.json]
//!   opt_engine regime-study --cache FILE [--date-from N] [--date-to N] [--settle]
//!   opt_engine cross-study --cache NIFTY.bin --sensex-cache SENSEX.bin [--split N] [--pin-bps 15] [--dates-out DATES.json]
//!   opt_engine arb-study --cache FILE [--date-from N] [--date-to N] [--split N] [--lot 65] [--from-time 09:20] [--to-time 15:10] [--n-steps 10] [--max-w 4] [--min-edge 1] [--max-per-day 3] [--slip 0.005] [--daily-out DAILY.json]
//!   opt_engine cas-study --cache FILE [--date-from N] [--date-to N] [--ctrl-from 20250101] [--half 20261001] [--lot 65] [--slip 0.005] [--daily-out DAILY.json] [--official CLOSES.csv]
//!   opt_engine rebal-study --cache FILE [--date-from N] [--date-to N] [--split 20250101] [--lot 65] [--slip 0.005] [--events EVENTS.json]
//!   opt_engine europe-study --cache FILE [--date-from N] [--date-to N] [--split N] [--dates-out DATES.json]
//!   opt_engine calendar-study --cache FILE [--date-from N] [--date-to N] [--split N] [--holidays FILE] [--dates-out DATES.json]
//!
//! A strategy config is either a bare `NdConfig` object, or
//! `{"strategy": {...}, "exec": {...}, "gates": {...}}`, or a portfolio
//! `{"portfolio": [cfg, cfg, ...], "exec": {...}, "gates": {...}}` whose daily P&L is summed.

mod arb_study;
mod calendar;
mod cas_study;
mod cross_study;
mod europe_study;
mod flow_study;
mod lead_study;
mod metrics;
mod pcr_study;
mod rebal_study;
mod regime_study;
mod study;

use core_types::{ChainCache, TradingDayData, MINUTES};
use metrics::{compute, DayRow, GateConfig};
use oms_simulator::{DayResult, ExecConfig, TradeRecord, VirtualOms};
use rayon::prelude::*;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::time::Instant;
use strategy_api::algotest::AlgoTestStrategy;
use strategy_api::nd_seller::NdSeller;
use strategy_api::flow::FlowStrategy;
use strategy_api::lead::LeadStrategy;
use strategy_api::settle::SettleStrategy;
use strategy_api::{IntradayStrategy, MarketView};

struct Args {
    cmd: String,
    kv: HashMap<String, Vec<String>>,
    flags: Vec<String>,
}

fn parse_args() -> Args {
    let mut it = std::env::args().skip(1);
    let cmd = it.next().unwrap_or_default();
    let mut kv: HashMap<String, Vec<String>> = HashMap::new();
    let mut flags = vec![];
    let rest: Vec<String> = it.collect();
    let mut i = 0;
    while i < rest.len() {
        let k = rest[i].trim_start_matches("--").to_string();
        if i + 1 < rest.len() && !rest[i + 1].starts_with("--") {
            kv.entry(k).or_default().push(rest[i + 1].clone());
            i += 2;
        } else {
            flags.push(k);
            i += 1;
        }
    }
    Args { cmd, kv, flags }
}

impl Args {
    fn get(&self, k: &str) -> Option<&str> {
        self.kv.get(k).and_then(|v| v.first()).map(|s| s.as_str())
    }
    fn req(&self, k: &str) -> &str {
        self.get(k).unwrap_or_else(|| {
            eprintln!("missing --{}", k);
            std::process::exit(2)
        })
    }
    fn num(&self, k: &str, d: u32) -> u32 {
        self.get(k).map(|s| s.parse().expect("number")).unwrap_or(d)
    }
}

pub struct DayOut {
    active: bool,
    result: DayResult,
    trades: Vec<TradeRecord>,
}

/// Engine loop for one strategy across a slice of days.
fn run_single(days: &[TradingDayData], strat_cfg: &Value, exec: &ExecConfig, keep_trades: bool) -> Result<Vec<DayOut>, String> {
    let mut strat: Box<dyn IntradayStrategy> = match strat_cfg.get("kind").and_then(|k| k.as_str()) {
        Some("algotest") => Box::new(AlgoTestStrategy::from_value(strat_cfg.clone())?),
        Some("settle") => Box::new(SettleStrategy::from_value(strat_cfg.clone())?),
        Some("lead") => Box::new(LeadStrategy::from_value(strat_cfg.clone())?),
        Some("flow") => Box::new(FlowStrategy::from_value(strat_cfg.clone())?),
        _ => Box::new(NdSeller::from_value(strat_cfg.clone())?),
    };
    let mut out = Vec::with_capacity(days.len());
    for day in days {
        let meta = day.meta();
        let mut oms = VirtualOms::new(day, exec);
        let active = strat.on_day_start(&meta);
        if active {
            for m in 0..MINUTES {
                oms.process_triggers(m);
                if m >= exec.eod_minute {
                    oms.square_off_all("EOD");
                    break;
                }
                let view = MarketView::new(day, m);
                strat.on_minute(m, &view, &mut oms);
            }
            strat.on_day_end(&mut oms);
        }
        out.push(DayOut { active, result: oms.result(), trades: if keep_trades { oms.trade_records() } else { vec![] } });
    }
    Ok(out)
}

fn split_config(v: &Value) -> (Vec<Value>, ExecConfig, GateConfig) {
    let exec: ExecConfig = v.get("exec").map(|e| serde_json::from_value(e.clone()).expect("exec config")).unwrap_or_default();
    let gates: GateConfig = v.get("gates").map(|e| serde_json::from_value(e.clone()).expect("gates config")).unwrap_or_default();
    let strats = if let Some(Value::Array(p)) = v.get("portfolio") {
        p.iter().map(|x| x.get("strategy").cloned().unwrap_or_else(|| x.clone())).collect()
    } else if let Some(s) = v.get("strategy") {
        vec![s.clone()]
    } else {
        vec![v.clone()]
    };
    (strats, exec, gates)
}

fn item_exec(v: &Value, idx: usize) -> ExecConfig {
    // portfolio-level exec, overridden field-by-field by the item's own "exec"
    let mut base = v.get("exec").cloned().unwrap_or(json!({}));
    if let Some(Value::Array(p)) = v.get("portfolio") {
        if let Some(Value::Object(o)) = p.get(idx).and_then(|x| x.get("exec")) {
            if let Value::Object(b) = &mut base {
                for (k, val) in o {
                    b.insert(k.clone(), val.clone());
                }
            }
        }
    }
    serde_json::from_value(base).expect("exec config")
}

fn make_strategy(cfg: &Value) -> Result<Box<dyn IntradayStrategy>, String> {
    Ok(match cfg.get("kind").and_then(|k| k.as_str()) {
        Some("algotest") => Box::new(AlgoTestStrategy::from_value(cfg.clone())?),
        Some("settle") => Box::new(SettleStrategy::from_value(cfg.clone())?),
        Some("lead") => Box::new(LeadStrategy::from_value(cfg.clone())?),
        Some("flow") => Box::new(FlowStrategy::from_value(cfg.clone())?),
        _ => Box::new(NdSeller::from_value(cfg.clone())?),
    })
}

/// Shared-capital portfolio: all strategies are stepped together minute by minute so that a
/// portfolio-level max loss / max profit (AlgoTest "broker-level" SL/Target, checked at candle close)
/// can stop everything for the day.
fn run_joint(days: &[TradingDayData], v: &Value, strats: &[Value], keep_trades: bool) -> Result<Vec<DayOut>, String> {
    let po = v.get("portfolio_overall").cloned().unwrap_or(json!({}));
    let sl = po.get("sl_mtm").and_then(|x| x.as_f64()).unwrap_or(0.0);
    let tgt = po.get("tgt_mtm").and_then(|x| x.as_f64()).unwrap_or(0.0);
    let execs: Vec<ExecConfig> = (0..strats.len()).map(|i| item_exec(v, i)).collect();
    let mut ss: Vec<Box<dyn IntradayStrategy>> = strats.iter().map(make_strategy).collect::<Result<_, _>>()?;
    let mut out = Vec::with_capacity(days.len());
    for day in days {
        let meta = day.meta();
        let mut omss: Vec<VirtualOms> = execs.iter().map(|e| VirtualOms::new(day, e)).collect();
        let act: Vec<bool> = ss.iter_mut().map(|s| s.on_day_start(&meta)).collect();
        let any = act.iter().any(|a| *a);
        let mut halted = false;
        let mut reason = String::new();
        if any {
            let eod = execs.iter().map(|e| e.eod_minute).min().unwrap_or(370);
            for m in 0..MINUTES {
                for o in omss.iter_mut() {
                    o.process_triggers(m);
                }
                if m >= eod {
                    break;
                }
                if !halted {
                    let view = MarketView::new(day, m);
                    for (i, s) in ss.iter_mut().enumerate() {
                        if act[i] {
                            s.on_minute(m, &view, &mut omss[i]);
                        }
                    }
                    let tot: f64 = omss.iter().map(|o| o.mtm_points() * o.cfg.lot_size).sum();
                    if (sl > 0.0 && tot <= -sl) || (tgt > 0.0 && tot >= tgt) {
                        halted = true;
                        reason = if tot <= -sl && sl > 0.0 { "PORTFOLIO_SL".into() } else { "PORTFOLIO_TGT".into() };
                        for o in omss.iter_mut() {
                            o.square_off_all(&reason);
                        }
                    }
                }
            }
            for (i, s) in ss.iter_mut().enumerate() {
                if act[i] {
                    s.on_day_end(&mut omss[i]);
                }
            }
            for o in omss.iter_mut() {
                o.square_off_all("EOD");
            }
        }
        let mut res = omss[0].result();
        let mut trades = if keep_trades { omss[0].trade_records() } else { vec![] };
        for (i, o) in omss.iter().enumerate().skip(1) {
            let q = o.result();
            res.traded |= q.traded;
            res.points += q.points;
            res.slippage_points += q.slippage_points;
            res.charges_rupees += q.charges_rupees;
            res.net_rupees += q.net_rupees;
            res.n_orders += q.n_orders;
            res.n_stops += q.n_stops;
            res.max_lots += q.max_lots;
            res.peak_margin += q.peak_margin;
            if q.traded {
                res.exit_reason = format!("{}{}{}", res.exit_reason, if res.exit_reason.is_empty() { "" } else { "+" }, q.exit_reason);
                res.last_exit_minute = res.last_exit_minute.max(q.last_exit_minute);
            }
            if keep_trades {
                let name = strats[i].get("name").and_then(|x| x.as_str()).unwrap_or("s");
                trades.extend(o.trade_records().into_iter().map(|mut t| {
                    t.tag = format!("{}:{}", name, t.tag);
                    t
                }));
            }
        }
        if keep_trades {
            let name0 = strats[0].get("name").and_then(|x| x.as_str()).unwrap_or("s");
            let n0 = omss[0].trade_records().len();
            for t in trades.iter_mut().take(n0) {
                t.tag = format!("{}:{}", name0, t.tag);
            }
        }
        if halted {
            res.exit_reason = reason;
        }
        out.push(DayOut { active: any, result: res, trades });
    }
    Ok(out)
}

fn run_config(days: &[TradingDayData], v: &Value, keep_trades: bool) -> Result<(Vec<DayOut>, GateConfig), String> {
    let (strats, _exec, gates) = split_config(v);
    if v.get("portfolio").is_some() && v.get("portfolio_overall").is_some() {
        return Ok((run_joint(days, v, &strats, keep_trades)?, gates));
    }
    let mut acc: Option<Vec<DayOut>> = None;
    for (si, s) in strats.iter().enumerate() {
        let exec = item_exec(v, si);
        let mut r = run_single(days, s, &exec, keep_trades)?;
        if strats.len() > 1 {
            let name = s.get("name").and_then(|x| x.as_str()).unwrap_or("s").to_string();
            for d in r.iter_mut() {
                for t in d.trades.iter_mut() {
                    t.tag = format!("{}:{}", name, t.tag);
                }
            }
            let _ = si;
        }
        acc = Some(match acc {
            None => r,
            Some(mut a) => {
                for (x, y) in a.iter_mut().zip(r.into_iter()) {
                    x.active |= y.active;
                    let (p, q) = (&mut x.result, &y.result);
                    p.traded |= q.traded;
                    p.points += q.points;
                    p.slippage_points += q.slippage_points;
                    p.charges_rupees += q.charges_rupees;
                    p.net_rupees += q.net_rupees;
                    p.n_orders += q.n_orders;
                    p.n_stops += q.n_stops;
                    p.max_lots += q.max_lots;
                    p.peak_margin += q.peak_margin;
                    if q.traded {
                        p.exit_reason = format!("{}{}{}", p.exit_reason, if p.exit_reason.is_empty() { "" } else { "+" }, q.exit_reason);
                        p.last_exit_minute = p.last_exit_minute.max(q.last_exit_minute);
                    }
                    x.trades.extend(y.trades);
                }
                a
            }
        });
    }
    Ok((acc.unwrap_or_default(), gates))
}

fn slice_days<'a>(cache: &'a ChainCache, from: u32, to: u32) -> &'a [TradingDayData] {
    let a = cache.days.partition_point(|d| d.trade_date < from);
    let b = cache.days.partition_point(|d| d.trade_date <= to);
    &cache.days[a..b]
}

fn day_rows(outs: &[DayOut]) -> Vec<DayRow<'_>> {
    outs.iter().map(|d| DayRow { active: d.active, r: &d.result }).collect()
}

fn main() {
    let a = parse_args();
    match a.cmd.as_str() {
        "build-cache" => {
            let t = Instant::now();
            let dirs: Vec<PathBuf> = a.kv.get("parquet-dir").cloned().unwrap_or_default().into_iter().map(PathBuf::from).collect();
            let cache = data_loader::build_cache(&dirs, a.num("rank", 0) as u8, a.num("step", 50), a.get("instrument").unwrap_or("NIFTY"));
            data_loader::write_cache(&cache, &PathBuf::from(a.req("out")));
            println!(
                "{}",
                json!({"status": "SUCCESS", "days": cache.days.len(),
                       "from": cache.days.first().map(|d| d.trade_date), "to": cache.days.last().map(|d| d.trade_date),
                       "elapsed_ms": t.elapsed().as_millis() as u64})
            );
        }
        "info" => {
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let dates: Vec<Value> = cache.days.iter().map(|d| json!([d.trade_date, d.dte, d.weekday, d.expiry_date, d.n_strikes])).collect();
            println!("{}", json!({"instrument": cache.instrument, "days": cache.days.len(), "dates": dates}));
        }
        "backtest" => {
            let t0 = Instant::now();
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let load_ms = t0.elapsed().as_secs_f64() * 1000.0;
            let cfg: Value = serde_json::from_str(&std::fs::read_to_string(a.req("strategy-config")).expect("read config")).expect("parse config");
            let days = slice_days(&cache, a.num("date-from", 0), a.num("date-to", 99_999_999));
            let t1 = Instant::now();
            let (outs, gates) = match run_config(days, &cfg, true) {
                Ok(x) => x,
                Err(e) => {
                    println!("{}", json!({"status": "ERROR", "error": e}));
                    std::process::exit(1)
                }
            };
            let exec_ms = t1.elapsed().as_secs_f64() * 1000.0;
            let rows = day_rows(&outs);
            let (m, bd) = compute(&rows, &gates);
            let days_tdte: HashMap<u32, u8> = days.iter().map(|d| (d.trade_date, d.tdte)).collect();
            let daily: Vec<Value> = outs
                .iter()
                .map(|d| {
                    let r = &d.result;
                    json!({"date": r.trade_date, "dte": r.dte, "tdte": days_tdte.get(&r.trade_date).copied().unwrap_or(0), "wd": r.weekday, "margin": r.peak_margin.round(), "lots": r.max_lots, "active": d.active, "traded": r.traded,
                           "net": (r.net_rupees * 100.0).round() / 100.0, "points": (r.points * 100.0).round() / 100.0,
                           "charges": (r.charges_rupees * 100.0).round() / 100.0, "stops": r.n_stops, "orders": r.n_orders,
                           "exit": r.exit_reason, "exit_time": core_types::minute_to_hhmm(r.last_exit_minute)})
                })
                .collect();
            let trades: Vec<&TradeRecord> = outs.iter().flat_map(|d| d.trades.iter()).collect();
            let rep = json!({
                "status": "SUCCESS", "load_ms": load_ms, "execution_time_ms": exec_ms,
                "period": {"from": days.first().map(|d| d.trade_date), "to": days.last().map(|d| d.trade_date), "trading_days": days.len()},
                "config": cfg, "summary_metrics": m, "dte_breakdown": bd.dte, "monthly_pnl": bd.monthly,
                "quarterly_pnl": bd.quarterly, "yearly_pnl": bd.yearly, "weekday_pnl": bd.weekday,
                "worst_drawdown_episodes": bd.worst_drawdown_episodes, "daily": daily,
                "trades": if a.flags.iter().any(|f| f == "no-trades") { vec![] } else { trades },
            });
            let s = serde_json::to_string(&rep).unwrap();
            if let Some(o) = a.get("out") {
                std::fs::write(o, &s).expect("write out");
                println!("{}", json!({"status": "SUCCESS", "out": o, "net_pnl_rupees": m.net_pnl_rupees, "max_dd": m.max_drawdown_rupees, "calmar": m.calmar_ratio, "execution_time_ms": exec_ms}));
            } else {
                println!("{}", s);
            }
        }
        "settle-study" => {
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let days = slice_days(&cache, a.num("date-from", 0), a.num("date-to", 99_999_999));
            let rep = study::run(days, a.req("out"), a.get("official"), a.num("split", 20240701));
            println!("{}", rep);
        }
        "lead-study" => {
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let days = slice_days(&cache, a.num("date-from", 0), a.num("date-to", 99_999_999));
            let rep = lead_study::run(days, a.num("split", 20250101), a.get("from-time").unwrap_or("09:45"), a.get("to-time").unwrap_or("15:00"),
                                      a.num("window", 30) as usize, a.num("min-valid", 20) as usize);
            println!("{}", rep);
        }
        "flow-study" => {
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let days = slice_days(&cache, a.num("date-from", 0), a.num("date-to", 99_999_999));
            let rep = flow_study::run(days, a.num("split", 20250101), a.get("from-time").unwrap_or("10:00"), a.get("to-time").unwrap_or("14:30"),
                                      a.num("every", 5) as usize, a.num("window", 30) as usize, a.num("k-steps", 3) as i64);
            println!("{}", rep);
        }
        "arb-study" => {
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let days = slice_days(&cache, a.num("date-from", 0), a.num("date-to", 99_999_999));
            let f = |k: &str, d: f64| a.get(k).and_then(|v| v.parse::<f64>().ok()).unwrap_or(d);
            println!("{}", arb_study::run(days, a.num("split", 20250101), f("lot", 65.0), a.get("from-time").unwrap_or("09:20"), a.get("to-time").unwrap_or("15:10"),
                                          a.num("n-steps", 10) as i64, a.num("max-w", 4) as i64, f("min-edge", 1.0), a.num("max-per-day", 3) as usize, f("slip", 0.005), a.get("daily-out")));
        }
        "cas-study" => {
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let days = slice_days(&cache, a.num("date-from", 0), a.num("date-to", 99_999_999));
            let f = |k: &str, d: f64| a.get(k).and_then(|v| v.parse::<f64>().ok()).unwrap_or(d);
            let official = cas_study::read_official(a.get("official"));
            println!("{}", cas_study::run(days, a.num("ctrl-from", 20250101), a.num("half", 20261001), f("lot", 65.0), f("slip", 0.005), a.get("daily-out"), &official));
        }
        "rebal-study" => {
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let days = slice_days(&cache, a.num("date-from", 0), a.num("date-to", 99_999_999));
            let f = |k: &str, d: f64| a.get(k).and_then(|v| v.parse::<f64>().ok()).unwrap_or(d);
            println!("{}", rebal_study::run(days, a.num("split", 20250101), f("lot", 65.0), f("slip", 0.005), a.get("events")));
        }
        "europe-study" => {
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let days = slice_days(&cache, a.num("date-from", 0), a.num("date-to", 99_999_999));
            println!("{}", europe_study::run(days, a.num("split", 20250101), a.get("dates-out")));
        }
        "regime-study" => {
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let days = slice_days(&cache, a.num("date-from", 0), a.num("date-to", 99_999_999));
            println!("{}", regime_study::run(days, a.flags.iter().any(|f| f == "settle")));
        }
        "cross-study" => {
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let sx = data_loader::load_cache(&PathBuf::from(a.req("sensex-cache")));
            let days = slice_days(&cache, a.num("date-from", 0), a.num("date-to", 99_999_999));
            let sdays = slice_days(&sx, a.num("date-from", 0), a.num("date-to", 99_999_999));
            let pin = a.get("pin-bps").and_then(|v| v.parse::<f64>().ok()).unwrap_or(15.0);
            println!("{}", cross_study::run(days, sdays, a.num("split", 20260501), pin, a.get("dates-out")));
        }
        "pcr-study" => {
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let days = slice_days(&cache, a.num("date-from", 0), a.num("date-to", 99_999_999));
            let part = pcr_study::read_participant(a.get("participant"));
            let rep = pcr_study::run(days, a.num("split", 20250101), &part, a.get("dates-out"));
            println!("{}", rep);
        }
        "calendar-study" => {
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let days = slice_days(&cache, a.num("date-from", 0), a.num("date-to", 99_999_999));
            let hol = calendar::read_dates(a.get("holidays"));
            let rep = calendar::run(days, a.num("split", 20250101), &hol, a.get("dates-out"));
            println!("{}", rep);
        }
        "batch-sweep" => {
            let t0 = Instant::now();
            let cache = data_loader::load_cache(&PathBuf::from(a.req("cache")));
            let from = a.num("date-from", 0);
            let to = a.num("date-to", 99_999_999);
            let with_daily = a.flags.iter().any(|f| f == "with-daily");
            let f = std::fs::File::open(a.req("batch-file")).expect("batch file");
            let lines: Vec<Value> = BufReader::new(f).lines().map_while(Result::ok).filter(|l| !l.trim().is_empty()).map(|l| serde_json::from_str(&l).expect("jsonl line")).collect();
            let t1 = Instant::now();
            let res: Vec<Value> = lines
                .par_iter()
                .map(|line| {
                    let id = line.get("id").cloned().unwrap_or(Value::Null);
                    let cfg = line.get("config").cloned().unwrap_or_else(|| line.clone());
                    let lf = line.get("date_from").and_then(|x| x.as_u64()).map(|x| x as u32).unwrap_or(from);
                    let lt = line.get("date_to").and_then(|x| x.as_u64()).map(|x| x as u32).unwrap_or(to);
                    let days = slice_days(&cache, lf, lt);
                    match run_config(days, &cfg, false) {
                        Ok((outs, gates)) => {
                            let rows = day_rows(&outs);
                            let (m, bd) = compute(&rows, &gates);
                            let mut v = json!({"id": id, "status": "SUCCESS", "summary_metrics": m, "monthly_pnl": bd.monthly, "dte_breakdown": bd.dte});
                            if with_daily {
                                let tmap: HashMap<u32, u8> = days.iter().map(|d| (d.trade_date, d.tdte)).collect();
                                v["daily"] = json!(outs.iter().map(|d| [d.result.trade_date as f64, (d.result.net_rupees * 100.0).round() / 100.0, *tmap.get(&d.result.trade_date).unwrap_or(&0) as f64, d.result.n_stops as f64, d.result.last_exit_minute as f64, d.result.peak_margin.round(), d.result.max_lots as f64, if d.result.traded {1.0} else {0.0}]).collect::<Vec<_>>());
                                v["daily_exit"] = json!(outs.iter().map(|d| d.result.exit_reason.clone()).collect::<Vec<_>>());
                            }
                            v
                        }
                        Err(e) => json!({"id": id, "status": "ERROR", "error": e}),
                    }
                })
                .collect();
            let rep = json!({"status": "SUCCESS", "runs": res.len(), "load_ms": t1.duration_since(t0).as_millis() as u64,
                             "execution_time_ms": t1.elapsed().as_secs_f64() * 1000.0, "results": res});
            std::fs::write(a.req("out"), serde_json::to_string(&rep).unwrap()).expect("write");
            println!("{}", json!({"status": "SUCCESS", "runs": rep["runs"], "execution_time_ms": rep["execution_time_ms"]}));
        }
        _ => {
            eprintln!("usage: opt_engine <build-cache|info|backtest|batch-sweep|settle-study|lead-study|flow-study|pcr-study|arb-study|regime-study|europe-study|cas-study|rebal-study|cross-study|calendar-study> ...");
            std::process::exit(2);
        }
    }
}
