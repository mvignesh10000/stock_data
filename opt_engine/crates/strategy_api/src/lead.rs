//! Synthetic-forward lead (round 4, rules/microstructure).
//!
//! Every minute the options market quotes its own forward, F = K + C - P at the synthetic-ATM strike. The
//! cash index is computed from 50 (Nifty) or 30 (Sensex) last-traded prices, some of them stale, while the
//! ATM options trade every second. The basis b = F - S is slow (carry, dividends), so its deviation from its
//! own 30-minute median, d = b - median(b), is the part of the options' price that the index has not shown
//! yet, or quote noise. Options can only profit from d if the FORWARD itself keeps moving (follow) or snaps
//! back (fade) afterwards; the index catching up to F earns an option holder nothing. `lead-study` measures
//! both; this strategy trades the one the study picks.
//!
//! Entry: when |d| >= `thr_bps` (bps of spot) inside [`start`, `end`], buy one option the minute AFTER the
//! signal (the signal bar's own close is never the fill, so bid-ask bounce in that bar cannot pay us).
//! `mode = "follow"` buys a call when d > 0 (options above the index) and a put when d < 0; `"fade"` the
//! reverse. Exit after `hold` minutes, on a stop at `stop_pct` % of premium, a target at `target_pct` %, or EOD.
//! Margin is the premium only.

use crate::algotest::hhmm_to_idx;
use crate::{IntradayStrategy, MarketView};
use core_types::{DayMetadata, Side, TradingDayData, MINUTES};
use oms_simulator::VirtualOms;
use serde::{Deserialize, Serialize};

/// Synthetic forward K + C - P at the synthetic-ATM strike, only when both legs traded this minute.
pub fn forward_at(mk: &MarketView) -> Option<f64> {
    let k = mk.atm_by_synthetic();
    let c = mk.option_bar(k, true)?;
    let p = mk.option_bar(k, false)?;
    if c.volume == 0 || p.volume == 0 || c.close <= 0.0 || p.close <= 0.0 {
        return None;
    }
    Some(k as f64 + c.close as f64 - p.close as f64)
}

/// Forward for every minute of a day (study helper; the strategy builds the same series minute by minute).
pub fn forward_series(day: &TradingDayData) -> Vec<Option<f64>> {
    (0..MINUTES)
        .map(|m| forward_at(&MarketView::new(day, m)))
        .collect()
}

/// d at index `m` = b[m] - median(b[m-w..m]) using only valid values; None when b[m] is missing or fewer than
/// `min_valid` past values exist.
pub fn deviation(b: &[Option<f64>], m: usize, w: usize, min_valid: usize) -> Option<f64> {
    let now = b.get(m).copied().flatten()?;
    let lo = m.saturating_sub(w);
    let mut past: Vec<f64> = b[lo..m].iter().filter_map(|x| *x).collect();
    if past.len() < min_valid.max(1) {
        return None;
    }
    past.sort_by(|a, b| a.partial_cmp(b).unwrap());
    let n = past.len();
    let med = if n % 2 == 1 {
        past[n / 2]
    } else {
        0.5 * (past[n / 2 - 1] + past[n / 2])
    };
    Some(now - med)
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct LeadCfg {
    pub name: String,
    /// "follow" | "fade"
    pub mode: String,
    pub thr_bps: f64,
    /// optional upper bound on |d| (bps); larger deviations are treated as bad prints
    pub max_bps: f64,
    pub window: usize,
    pub min_valid: usize,
    /// first / last signal minute (AlgoTest times)
    pub start: String,
    pub end: String,
    pub hold: usize,
    /// 0 = ATM, 1 = one strike in the money, ...
    pub itm_steps: u32,
    pub stop_pct: f64,
    pub target_pct: f64,
    pub max_trades: u32,
    pub cooldown: usize,
    /// trading days to expiry allowed (empty = all)
    pub tdte_in: Vec<u8>,
    pub lots: u32,
}

impl Default for LeadCfg {
    fn default() -> Self {
        LeadCfg {
            name: "lead".into(),
            mode: "follow".into(),
            thr_bps: 4.0,
            max_bps: 40.0,
            window: 30,
            min_valid: 20,
            start: "09:45".into(),
            end: "15:00".into(),
            hold: 5,
            itm_steps: 0,
            stop_pct: 0.0,
            target_pct: 0.0,
            max_trades: 3,
            cooldown: 10,
            tdte_in: vec![],
            lots: 1,
        }
    }
}

pub struct LeadStrategy {
    pub cfg: LeadCfg,
    start_m: usize,
    end_m: usize,
    active: bool,
    b: Vec<Option<f64>>,
    pending: Option<i8>,
    open: Option<(usize, usize)>, // (position id, entry minute)
    trades: u32,
    free_from: usize,
}

impl LeadStrategy {
    pub fn from_value(v: serde_json::Value) -> Result<Self, String> {
        let cfg: LeadCfg = serde_json::from_value(v).map_err(|e| e.to_string())?;
        if !["follow", "fade"].contains(&cfg.mode.as_str()) {
            return Err(format!("unknown lead mode {}", cfg.mode));
        }
        if cfg.hold == 0 || cfg.thr_bps <= 0.0 {
            return Err("lead needs hold >= 1 and thr_bps > 0".into());
        }
        Ok(LeadStrategy {
            start_m: hhmm_to_idx(&cfg.start),
            end_m: hhmm_to_idx(&cfg.end),
            cfg,
            active: false,
            b: Vec::with_capacity(MINUTES),
            pending: None,
            open: None,
            trades: 0,
            free_from: 0,
        })
    }

    fn enter(&mut self, m: usize, dir: i8, mk: &MarketView, oms: &mut VirtualOms) {
        let is_call = dir > 0;
        let atm = mk.atm_by_synthetic() as i64;
        let off = self.cfg.itm_steps as i64 * mk.strike_step() as i64;
        let k = if is_call { atm - off } else { atm + off } as u32;
        let Ok(id) = oms.submit_market(k, is_call, Side::Buy, self.cfg.lots, "lead") else {
            return;
        };
        let px = oms.mark(k, is_call).unwrap_or(0.0);
        if self.cfg.stop_pct > 0.0 {
            oms.set_stop_loss(id, px * (1.0 - self.cfg.stop_pct / 100.0));
        }
        if self.cfg.target_pct > 0.0 {
            oms.set_target(id, px * (1.0 + self.cfg.target_pct / 100.0));
        }
        self.open = Some((id, m));
        self.trades += 1;
    }
}

impl IntradayStrategy for LeadStrategy {
    fn on_day_start(&mut self, meta: &DayMetadata) -> bool {
        self.b.clear();
        self.pending = None;
        self.open = None;
        self.trades = 0;
        self.free_from = 0;
        self.active = self.cfg.tdte_in.is_empty() || self.cfg.tdte_in.contains(&meta.tdte);
        self.active
    }

    fn on_minute(&mut self, m: usize, mk: &MarketView, oms: &mut VirtualOms) {
        if !self.active {
            return;
        }
        let s = mk.spot().close as f64;
        self.b.push(forward_at(mk).map(|f| f - s));
        // a stop or target may have closed the position this minute
        if let Some((id, em)) = self.open {
            if !oms.open_ids().contains(&id) {
                self.open = None;
                self.free_from = m + self.cfg.cooldown;
            } else if m >= em + self.cfg.hold {
                let _ = oms.close_position(id, "hold");
                self.open = None;
                self.free_from = m + self.cfg.cooldown;
            }
            return;
        }
        if let Some(dir) = self.pending.take() {
            self.enter(m, dir, mk, oms);
            return;
        }
        if m < self.start_m
            || m > self.end_m
            || m < self.free_from
            || self.trades >= self.cfg.max_trades
        {
            return;
        }
        let Some(d) = deviation(&self.b, m, self.cfg.window, self.cfg.min_valid) else {
            return;
        };
        let bps = d / s * 1e4;
        if bps.abs() < self.cfg.thr_bps || bps.abs() > self.cfg.max_bps {
            return;
        }
        let sign: i8 = if bps > 0.0 { 1 } else { -1 };
        self.pending = Some(if self.cfg.mode == "follow" {
            sign
        } else {
            -sign
        });
    }

    fn on_day_end(&mut self, oms: &mut VirtualOms) {
        oms.square_off_all("EOD");
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use core_types::{OhlcBar, SpotBar};
    use oms_simulator::ExecConfig;

    #[test]
    fn deviation_uses_past_median_only() {
        let mut b: Vec<Option<f64>> = (0..30).map(|i| Some(10.0 + (i % 3) as f64)).collect();
        b.push(Some(25.0));
        assert!((deviation(&b, 30, 30, 20).unwrap() - 14.0).abs() < 1e-9);
        b[30] = None;
        assert!(deviation(&b, 30, 30, 20).is_none());
        assert!(deviation(&b, 10, 30, 20).is_none());
    }

    /// Index flat at 26000; options quote a forward of 26000 until 11:00, when the forward jumps to 26020
    /// (about 7.7 bps) and stays there. Follow buys a call the minute after 11:00 and holds 5 minutes.
    #[test]
    fn follow_buys_the_minute_after_the_jump() {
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
                let f = if m >= jump { 26020.0 } else { 26000.0 };
                let tv = 60.0;
                let c = (f - k).max(0.0) + tv;
                let p = (k - f).max(0.0) + tv;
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
        let exec = ExecConfig::default();
        let mut st = LeadStrategy::from_value(
            serde_json::json!({"mode": "follow", "thr_bps": 4.0, "hold": 5, "max_trades": 1}),
        )
        .unwrap();
        let mut oms = VirtualOms::new(&day, &exec);
        assert!(st.on_day_start(&day.meta()));
        for m in 0..MINUTES {
            oms.minute = m;
            oms.process_triggers(m);
            st.on_minute(m, &MarketView::new(&day, m), &mut oms);
        }
        st.on_day_end(&mut oms);
        let r = oms.result();
        assert_eq!(r.n_orders, 2, "one round trip");
        let t = &oms.positions[0];
        assert!(
            t.is_call && t.entry_minute == jump + 1 && t.exit_minute == Some(jump + 6),
            "{:?}",
            t.entry_minute
        );
    }
}
