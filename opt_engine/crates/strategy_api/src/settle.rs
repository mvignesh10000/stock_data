//! `SettleStrategy` — expiry-day vertical credit spreads built around the exchange settlement rule.
//!
//! Rule exploited: on expiry day, index options settle on the index value computed from the constituents'
//! VWAP over the last 30 minutes of continuous trading, 15:00-15:30 (SEBI circular
//! HO/47/11/11(3)2025-MRD-POD2/I/23843/2026 of 15-Oct-2026, para 4.9.1, from 7-Dec-2026; the same 30-minute
//! VWAP close was used before the closing auction went live on 3-Aug-2026). Expiring index options stop
//! trading at 15:30, so a position open at the last bar is settled, not squared off.
//!
//! From 15:00 part of the settlement value is already fixed. With n of the N = 30 window bars seen,
//! the projected settlement is P = (sum of seen typical prices + remaining bars x spot) / N, and its
//! remaining standard deviation shrinks roughly with (remaining minutes)^1.5. A quote priced off the live
//! spot with the usual time left over-states that uncertainty and can sit on the wrong side of P.
//!
//! Modes (one vertical spread = one short lot, so the expiry-day margin fits about Rs 1 lakh):
//! * `avg_credit`: sell the spread whose short strike is the first strike beyond P + z*sd (calls) or
//!   P - z*sd (puts); take the side with the larger edge (market credit - model value).
//! * `lag_credit`: only when the live spot has moved `lag_pts` away from the running window average;
//!   sell on the side of the move (calls if spot > average), short strike chosen as in `avg_credit` or at the
//!   spot (`short_ref = "spot"`).
//! * `mom_credit`: intraday move from 09:20 to the entry bar beyond `mom_thr_pct`; sell the spread on the
//!   opposite side of the move (`mom_dir = "with"`: a rise sells puts) or the same side (`"against"`).
//! * `pin_credit`: the strike with the largest call + put open interest near the money (K*) is within
//!   `pin_max_dist` points of spot; sell the spread on the far side of spot from K* (bet that the index
//!   settles at or toward K*).
//! Exit: hold to settlement at the window average (proxy: mean of 1-minute typical prices of the bars
//! 15:00-15:29), or `stop = "proj_cross"`: square off when P crosses the short strike by `stop_buf` points.
//! Run with `exec.eod_minute = 375`, otherwise the runner squares everything off at 15:25.

use crate::algotest::hhmm_to_idx;
use crate::{IntradayStrategy, MarketView};
use core_types::{DayMetadata, SpotBar, MINUTES};
use oms_simulator::VirtualOms;
use core_types::Side;
use serde::{Deserialize, Serialize};

/// First bar of the settlement window: the bar that starts at 15:00 (closes 15:01).
pub const WINDOW_START: usize = 345;
pub const WINDOW_BARS: usize = MINUTES - WINDOW_START;

#[inline]
pub fn typical(b: &SpotBar) -> f64 {
    (b.open + b.high + b.low + b.close) as f64 / 4.0
}

/// Proxy for the exchange settlement value: mean typical price of the 15:00-15:29 bars.
pub fn settlement_proxy(spot: &[SpotBar]) -> f64 {
    let w: Vec<f64> = spot[WINDOW_START..MINUTES].iter().filter(|b| b.close > 0.0).map(typical).collect();
    if w.is_empty() {
        spot.iter().rev().find(|b| b.close > 0.0).map(|b| b.close as f64).unwrap_or(0.0)
    } else {
        w.iter().sum::<f64>() / w.len() as f64
    }
}

/// Projection of the settlement value seen at the close of bar `m`: (projected value, sd in points,
/// running window average or NaN before the window). `sigma1` = 1-minute return volatility.
pub fn project(spot: &[SpotBar], m: usize, sigma1: f64) -> (f64, f64, f64) {
    let s = spot[m].close as f64;
    let n = WINDOW_BARS as f64;
    let seen: Vec<f64> = if m >= WINDOW_START { spot[WINDOW_START..=m].iter().map(typical).collect() } else { vec![] };
    let k_seen = seen.len();
    let fut = WINDOW_BARS - k_seen;
    let p = (seen.iter().sum::<f64>() + fut as f64 * s) / n;
    // future window bars sit d_i minutes after m; Var(sum S_t) = sigma^2 S^2 * sum_ij min(d_i, d_j)
    let first = if m >= WINDOW_START { m + 1 } else { WINDOW_START };
    let ds: Vec<f64> = (first..MINUTES).map(|t| (t - m) as f64).collect();
    let k = ds.len();
    let mut acc = 0.0;
    for (i, d) in ds.iter().enumerate() {
        acc += d * (2 * (k - i - 1) + 1) as f64;
    }
    let sd = sigma1 * s * acc.sqrt() / n;
    let avg = if k_seen > 0 { seen.iter().sum::<f64>() / k_seen as f64 } else { f64::NAN };
    (p, sd, avg)
}

/// Realised 1-minute log-return volatility of today's spot from bar 4 (09:20) to `m`.
pub fn sigma1(spot: &[SpotBar], m: usize) -> f64 {
    let r: Vec<f64> = (5..=m).filter(|&i| spot[i].close > 0.0 && spot[i - 1].close > 0.0).map(|i| (spot[i].close as f64 / spot[i - 1].close as f64).ln()).collect();
    if r.len() < 20 {
        return 0.0004;
    }
    let mu = r.iter().sum::<f64>() / r.len() as f64;
    (r.iter().map(|x| (x - mu) * (x - mu)).sum::<f64>() / (r.len() - 1) as f64).sqrt()
}

fn norm_cdf(x: f64) -> f64 {
    // Abramowitz-Stegun 7.1.26 on erf
    let z = x.abs() / std::f64::consts::SQRT_2;
    let t = 1.0 / (1.0 + 0.3275911 * z);
    let erf = 1.0 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * (-z * z).exp();
    if x >= 0.0 { 0.5 * (1.0 + erf) } else { 0.5 * (1.0 - erf) }
}

/// Expected payoff of an option when the settlement value is Normal(p, sd) (Bachelier).
pub fn bachelier(p: f64, sd: f64, k: f64, is_call: bool) -> f64 {
    let x = if is_call { p - k } else { k - p };
    if sd <= 1e-9 {
        return x.max(0.0);
    }
    let d = x / sd;
    x * norm_cdf(d) + sd * (-0.5 * d * d).exp() / (2.0 * std::f64::consts::PI).sqrt()
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct SettleCfg {
    pub name: String,
    /// "avg_credit" | "lag_credit" | "mom_credit" | "pin_credit"
    pub mode: String,
    /// first and last minute at which an entry may happen (AlgoTest times)
    pub entry_time: String,
    pub last_entry: String,
    /// "both" | "call" | "put" (sides allowed; the mode may restrict further)
    pub sides: String,
    pub width_steps: u32,
    pub z: f64,
    /// "proj" (beyond the projected settlement) | "spot" (nearest strike beyond the live spot)
    pub short_ref: String,
    pub min_credit: f64,
    /// skip unless market credit - model value >= min_edge points (negative = off)
    pub min_edge: f64,
    /// skip when (width - credit) * lot * lots exceeds this (Rs)
    pub max_loss: f64,
    /// skip when the what-if margin exceeds this (Rs)
    pub max_margin: f64,
    pub lag_pts: f64,
    pub lag_min_bars: usize,
    pub mom_thr_pct: f64,
    /// "with" | "against"
    pub mom_dir: String,
    pub pin_steps: i64,
    pub pin_max_dist: f64,
    /// "none" | "proj_cross"
    pub stop: String,
    pub stop_buf: f64,
    pub lots: u32,
}

impl Default for SettleCfg {
    fn default() -> Self {
        SettleCfg {
            name: "settle".into(),
            mode: "avg_credit".into(),
            entry_time: "15:10".into(),
            last_entry: "15:20".into(),
            sides: "both".into(),
            width_steps: 1,
            z: 1.0,
            short_ref: "proj".into(),
            min_credit: 2.0,
            min_edge: -1e9,
            max_loss: 1e12,
            max_margin: 100_000.0,
            lag_pts: 15.0,
            lag_min_bars: 5,
            mom_thr_pct: 0.5,
            mom_dir: "with".into(),
            pin_steps: 6,
            pin_max_dist: 75.0,
            stop: "none".into(),
            stop_buf: 0.0,
            lots: 1,
        }
    }
}

pub struct SettleStrategy {
    pub cfg: SettleCfg,
    entry_m: usize,
    last_m: usize,
    active: bool,
    done: bool,
    /// (short strike, is_call) once in a trade
    short: Option<(u32, bool)>,
    spot: Vec<SpotBar>,
}

impl SettleStrategy {
    pub fn from_value(v: serde_json::Value) -> Result<Self, String> {
        let cfg: SettleCfg = serde_json::from_value(v).map_err(|e| e.to_string())?;
        if !["avg_credit", "lag_credit", "mom_credit", "pin_credit"].contains(&cfg.mode.as_str()) {
            return Err(format!("unknown settle mode {}", cfg.mode));
        }
        Ok(SettleStrategy { entry_m: hhmm_to_idx(&cfg.entry_time), last_m: hhmm_to_idx(&cfg.last_entry), cfg, active: false, done: false, short: None, spot: vec![] })
    }

    fn side_ok(&self, is_call: bool) -> bool {
        match self.cfg.sides.as_str() {
            "call" => is_call,
            "put" => !is_call,
            _ => true,
        }
    }

    /// Candidate spread on one side: (short strike, long strike, market credit, model value).
    fn candidate(&self, mk: &MarketView, is_call: bool, p: f64, sd: f64) -> Option<(u32, u32, f64, f64)> {
        let step = mk.strike_step() as f64;
        let s = mk.spot().close as f64;
        let edge_px = match self.cfg.short_ref.as_str() {
            "spot" => s,
            _ => if is_call { p + self.cfg.z * sd } else { p - self.cfg.z * sd },
        };
        let ks = if is_call { (edge_px / step).ceil() * step } else { (edge_px / step).floor() * step };
        let w = self.cfg.width_steps.max(1) as f64 * step;
        let kl = if is_call { ks + w } else { ks - w };
        if kl <= 0.0 {
            return None;
        }
        let (bs, bl) = (mk.option_bar(ks as u32, is_call)?, mk.option_bar(kl as u32, is_call)?);
        if bs.volume == 0 || bl.volume == 0 {
            return None;
        }
        let credit = (bs.close - bl.close) as f64;
        let model = bachelier(p, sd, ks, is_call) - bachelier(p, sd, kl, is_call);
        Some((ks as u32, kl as u32, credit, model))
    }

    fn try_enter(&mut self, m: usize, mk: &MarketView, oms: &mut VirtualOms) {
        let spot = mk.spot_history();
        let s = spot[m].close as f64;
        let sig = sigma1(spot, m);
        let (p, sd, avg) = project(spot, m, sig);
        // which sides does the mode allow right now?
        let (mut call_ok, mut put_ok) = (self.side_ok(true), self.side_ok(false));
        match self.cfg.mode.as_str() {
            "lag_credit" => {
                if avg.is_nan() || m + 1 < WINDOW_START + self.cfg.lag_min_bars || (s - avg).abs() < self.cfg.lag_pts {
                    return;
                }
                if s > avg { put_ok = false } else { call_ok = false }
            }
            "mom_credit" => {
                let s0 = spot[4].close as f64;
                if s0 <= 0.0 {
                    return;
                }
                let r = (s / s0 - 1.0) * 100.0;
                if r.abs() < self.cfg.mom_thr_pct {
                    return;
                }
                // "with": expect the move to continue, so sell on the opposite side of it
                let sell_calls = (r < 0.0) == (self.cfg.mom_dir == "with");
                if sell_calls { put_ok = false } else { call_ok = false }
            }
            "pin_credit" => {
                let step = mk.strike_step() as i64;
                let atm = mk.atm_strike() as i64;
                let mut best: Option<(u64, i64)> = None;
                for j in -self.cfg.pin_steps..=self.cfg.pin_steps {
                    let k = atm + j * step;
                    if k <= 0 {
                        continue;
                    }
                    let oi = mk.option_bar(k as u32, true).map(|b| b.oi as u64).unwrap_or(0) + mk.option_bar(k as u32, false).map(|b| b.oi as u64).unwrap_or(0);
                    if best.map(|b| oi > b.0).unwrap_or(true) {
                        best = Some((oi, k));
                    }
                }
                let kstar = match best {
                    Some((oi, k)) if oi > 0 => k as f64,
                    _ => return,
                };
                if (s - kstar).abs() > self.cfg.pin_max_dist {
                    return;
                }
                // far side of spot from K*: spot below K* -> puts, above -> calls
                if s < kstar { call_ok = false } else { put_ok = false }
            }
            _ => {}
        }
        let mut best: Option<(u32, u32, bool, f64, f64)> = None;
        for &is_call in &[true, false] {
            if (is_call && !call_ok) || (!is_call && !put_ok) {
                continue;
            }
            if let Some((ks, kl, credit, model)) = self.candidate(mk, is_call, p, sd) {
                let edge = credit - model;
                let width = (ks as f64 - kl as f64).abs();
                let loss = (width - credit) * oms.cfg.lot_size * self.cfg.lots as f64;
                if credit < self.cfg.min_credit || edge < self.cfg.min_edge || loss > self.cfg.max_loss {
                    continue;
                }
                if best.map(|b| edge > b.3 - b.4).unwrap_or(true) {
                    best = Some((ks, kl, is_call, credit, model));
                }
            }
        }
        let (ks, kl, is_call, _, _) = match best {
            Some(b) => b,
            None => return,
        };
        let lots = self.cfg.lots.max(1);
        if oms.margin_with(&[(ks, is_call, Side::Sell, lots), (kl, is_call, Side::Buy, lots)]) > self.cfg.max_margin {
            return;
        }
        // hedge first, then the short (margin benefit order)
        if oms.submit_market(kl, is_call, Side::Buy, lots, "wing").is_err() {
            return;
        }
        if oms.submit_market(ks, is_call, Side::Sell, lots, "short").is_err() {
            oms.square_off_all("short rejected");
            self.done = true;
            return;
        }
        self.short = Some((ks, is_call));
        self.done = true;
    }
}

impl IntradayStrategy for SettleStrategy {
    fn on_day_start(&mut self, meta: &DayMetadata) -> bool {
        self.done = false;
        self.short = None;
        self.spot.clear();
        self.active = meta.tdte == 0;
        self.active
    }

    fn on_minute(&mut self, m: usize, mk: &MarketView, oms: &mut VirtualOms) {
        if !self.active {
            return;
        }
        if m == MINUTES - 1 {
            self.spot = mk.spot_history().to_vec();
        }
        if let Some((ks, is_call)) = self.short {
            if self.cfg.stop == "proj_cross" && m < MINUTES - 1 && !oms.open_ids().is_empty() {
                let spot = mk.spot_history();
                let (p, _, _) = project(spot, m, 0.0);
                let k = ks as f64;
                let crossed = if is_call { p >= k + self.cfg.stop_buf } else { p <= k - self.cfg.stop_buf };
                if crossed {
                    oms.square_off_all("proj_cross");
                }
            }
            return;
        }
        if self.done || m < self.entry_m || m > self.last_m {
            return;
        }
        self.try_enter(m, mk, oms);
    }

    fn on_day_end(&mut self, oms: &mut VirtualOms) {
        if oms.open_ids().is_empty() {
            return;
        }
        if self.active && self.spot.len() == MINUTES {
            let px = settlement_proxy(&self.spot);
            oms.settle_expiry(px, "settled");
        } else {
            oms.square_off_all("EOD");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn flat(level: f32) -> Vec<SpotBar> {
        (0..MINUTES).map(|_| SpotBar { open: level, high: level, low: level, close: level }).collect()
    }

    #[test]
    fn projection_shrinks_inside_the_window() {
        let sp = flat(26000.0);
        let (p0, sd0, _) = project(&sp, WINDOW_START - 1, 0.0005);
        let (p1, sd1, _) = project(&sp, WINDOW_START + 15, 0.0005);
        assert!((p0 - 26000.0).abs() < 1e-6 && (p1 - 26000.0).abs() < 1e-6);
        // at 15:00 the average has ~1/sqrt(3) of the sd of a 30-minute European payoff
        let euro = 0.0005 * 26000.0 * (30.0f64).sqrt();
        assert!((sd0 / euro - (1.0f64 / 3.0).sqrt()).abs() < 0.05, "sd0 {} euro {}", sd0, euro);
        // halfway through the window the sd is about (14/30)^1.5 = 0.32 of its 15:00 value
        assert!((sd1 / sd0 - 0.33).abs() < 0.03, "ratio {}", sd1 / sd0);
    }

    #[test]
    fn projection_weights_seen_bars() {
        let mut sp = flat(26000.0);
        for b in sp.iter_mut().skip(WINDOW_START).take(10) {
            *b = SpotBar { open: 26030.0, high: 26030.0, low: 26030.0, close: 26030.0 };
        }
        // 10 bars at 26030 seen, spot back at 26000 at bar WINDOW_START+10
        let (p, _, avg) = project(&sp, WINDOW_START + 10, 0.0005);
        assert!((avg - 26027.27).abs() < 0.1, "avg {}", avg); // 10 x 26030 + 1 x 26000
        assert!((p - (10.0 * 26030.0 + 20.0 * 26000.0) / 30.0).abs() < 0.1, "p {}", p);
        assert!((settlement_proxy(&sp) - 26010.0).abs() < 1e-6);
    }

    /// Flat index at 26000 all day; options quoted European-on-spot with 0.05 %/min vol (over-priced vs the
    /// average). The strategy should sell a call or put spread in the window and settle it at 26000 for a profit.
    #[test]
    fn enters_and_settles_on_a_synthetic_expiry() {
        use core_types::{OhlcBar, TradingDayData};
        use oms_simulator::ExecConfig;
        let (step, k0, n) = (50u32, 25500u32, 21u32);
        let spot = flat(26000.0);
        let (mut calls, mut puts) = (vec![OhlcBar::default(); (n as usize) * MINUTES], vec![OhlcBar::default(); (n as usize) * MINUTES]);
        for i in 0..n as usize {
            let k = (k0 + i as u32 * step) as f64;
            for m in 0..MINUTES {
                let sd = 0.0005 * 26000.0 * ((MINUTES - m) as f64).sqrt();
                let c = bachelier(26000.0, sd, k, true).max(0.05) as f32;
                let p = bachelier(26000.0, sd, k, false).max(0.05) as f32;
                calls[i * MINUTES + m] = OhlcBar { open: c, high: c, low: c, close: c, volume: 100, oi: 1000 };
                puts[i * MINUTES + m] = OhlcBar { open: p, high: p, low: p, close: p, volume: 100, oi: 1000 };
            }
        }
        let day = TradingDayData { trade_date: 20250805, expiry_date: 20250805, dte: 0, expiry_rank: 0, weekday: 2, tdte: 0, strike_step: step, min_strike: k0, n_strikes: n, spot, calls, puts };
        let exec = ExecConfig { eod_minute: 375, ..ExecConfig::default() };
        let mut st = SettleStrategy::from_value(serde_json::json!({"mode": "avg_credit", "entry_time": "15:10", "z": 0.0, "min_credit": 1.0})).unwrap();
        let mut oms = VirtualOms::new(&day, &exec);
        assert!(st.on_day_start(&day.meta()));
        for m in 0..MINUTES {
            oms.minute = m;
            oms.process_triggers(m);
            st.on_minute(m, &MarketView::new(&day, m), &mut oms);
        }
        st.on_day_end(&mut oms);
        let r = oms.result();
        assert_eq!(r.n_orders, 2, "one spread");
        assert_eq!(r.exit_reason, "settled");
        assert!(r.points > 0.0 && r.net_rupees > 0.0, "points {} net {}", r.points, r.net_rupees);
    }

    #[test]
    fn bachelier_limits() {
        assert!((bachelier(100.0, 0.0, 90.0, true) - 10.0).abs() < 1e-9);
        assert!((bachelier(100.0, 10.0, 100.0, true) - 10.0 / (2.0 * std::f64::consts::PI).sqrt()).abs() < 1e-6);
        assert!((bachelier(100.0, 5.0, 110.0, false) - (10.0 + bachelier(100.0, 5.0, 110.0, true))).abs() < 1e-3);
    }
}
