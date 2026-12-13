//! Option order flow (round 5, rules/microstructure).
//!
//! Two intraday positioning measures over the last `window` minutes, on the strikes within `k_steps` of ATM:
//! - `vol`: signed option volume, a minute-bar version of Pan & Poteshman's (RFS 2006) buyer-initiated volume. Each
//!   minute's volume is signed by the tick rule on that contract's close (up = buyers, down = sellers, unchanged = the
//!   last sign). flow = (signed call volume - signed put volume) / total volume, in [-1, 1]; > 0 reads bullish.
//! - `oi`: open-interest repositioning, the retail "put writers support, call writers cap" reading.
//!   flow = (dOI puts - dOI calls) / (|dOI puts| + |dOI calls|), in [-1, 1]; > 0 reads bullish.
//! The strategy buys one option the minute after |flow| >= `thr` at a check minute: `follow` buys a call when the flow
//! reads bullish and a put when bearish, `fade` the reverse. Exit after `hold` minutes, at `exit` time, on a stop, or EOD.

use crate::algotest::hhmm_to_idx;
use crate::{IntradayStrategy, MarketView};
use core_types::{DayMetadata, Side};
use oms_simulator::VirtualOms;
use serde::{Deserialize, Serialize};

/// (vol flow, oi flow) at the current minute, from bars k in (m - window, m]. None when too little traded.
pub fn flow_at(mk: &MarketView, window: usize, k_steps: i64) -> (Option<f64>, Option<f64>) {
    let m = mk.minute();
    if m < window {
        return (None, None);
    }
    let atm = mk.atm_strike() as i64;
    let step = mk.strike_step() as i64;
    let (mut sv_c, mut sv_p, mut tot) = (0f64, 0f64, 0f64);
    let (mut doi_c, mut doi_p) = (0f64, 0f64);
    for j in -k_steps..=k_steps {
        let k = (atm + j * step) as u32;
        for is_call in [true, false] {
            let (mut last_px, mut last_sign, mut first_oi, mut last_oi) =
                (None::<f32>, 0f64, None::<u32>, None::<u32>);
            // seed the price from the bar before the window
            if let Some(b) = mk.option_bar_at(k, is_call, m - window) {
                if b.volume > 0 {
                    last_px = Some(b.close);
                }
                first_oi = Some(b.oi).filter(|x| *x > 0);
            }
            for t in (m - window + 1)..=m {
                let Some(b) = mk.option_bar_at(k, is_call, t) else {
                    continue;
                };
                if b.oi > 0 {
                    first_oi.get_or_insert(b.oi);
                    last_oi = Some(b.oi);
                }
                if b.volume == 0 {
                    continue;
                }
                if let Some(p) = last_px {
                    if b.close > p {
                        last_sign = 1.0;
                    } else if b.close < p {
                        last_sign = -1.0;
                    }
                }
                last_px = Some(b.close);
                let v = b.volume as f64;
                tot += v;
                if is_call {
                    sv_c += last_sign * v;
                } else {
                    sv_p += last_sign * v;
                }
            }
            if let (Some(a), Some(z)) = (first_oi, last_oi) {
                let d = z as f64 - a as f64;
                if is_call {
                    doi_c += d;
                } else {
                    doi_p += d;
                }
            }
        }
    }
    let vol = if tot > 0.0 {
        Some((sv_c - sv_p) / tot)
    } else {
        None
    };
    let den = doi_p.abs() + doi_c.abs();
    let oi = if den > 0.0 {
        Some((doi_p - doi_c) / den)
    } else {
        None
    };
    (vol, oi)
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct FlowCfg {
    pub name: String,
    /// "vol" | "oi"
    pub signal: String,
    /// "follow" | "fade"
    pub mode: String,
    pub thr: f64,
    pub window: usize,
    pub k_steps: i64,
    /// check minutes: every `every` minutes from `start` to `end` (AlgoTest times)
    pub start: String,
    pub end: String,
    pub every: usize,
    /// hold minutes (0 = until `exit`)
    pub hold: usize,
    pub exit: String,
    pub itm_steps: u32,
    pub stop_pct: f64,
    pub max_trades: u32,
    pub tdte_in: Vec<u8>,
    pub lots: u32,
}

impl Default for FlowCfg {
    fn default() -> Self {
        FlowCfg {
            name: "flow".into(),
            signal: "vol".into(),
            mode: "follow".into(),
            thr: 0.2,
            window: 30,
            k_steps: 3,
            start: "10:00".into(),
            end: "14:30".into(),
            every: 15,
            hold: 60,
            exit: "15:15".into(),
            itm_steps: 0,
            stop_pct: 0.0,
            max_trades: 2,
            tdte_in: vec![],
            lots: 1,
        }
    }
}

pub struct FlowStrategy {
    pub cfg: FlowCfg,
    start_m: usize,
    end_m: usize,
    exit_m: usize,
    active: bool,
    pending: Option<bool>, // is_call
    open: Option<(usize, usize)>,
    trades: u32,
}

impl FlowStrategy {
    pub fn from_value(v: serde_json::Value) -> Result<Self, String> {
        let cfg: FlowCfg = serde_json::from_value(v).map_err(|e| e.to_string())?;
        if !["vol", "oi"].contains(&cfg.signal.as_str())
            || !["follow", "fade"].contains(&cfg.mode.as_str())
        {
            return Err(format!(
                "flow: bad signal {} or mode {}",
                cfg.signal, cfg.mode
            ));
        }
        if cfg.every == 0 || cfg.window == 0 {
            return Err("flow needs every >= 1 and window >= 1".into());
        }
        Ok(FlowStrategy {
            start_m: hhmm_to_idx(&cfg.start),
            end_m: hhmm_to_idx(&cfg.end),
            exit_m: hhmm_to_idx(&cfg.exit),
            cfg,
            active: false,
            pending: None,
            open: None,
            trades: 0,
        })
    }
}

impl IntradayStrategy for FlowStrategy {
    fn on_day_start(&mut self, meta: &DayMetadata) -> bool {
        self.pending = None;
        self.open = None;
        self.trades = 0;
        self.active = self.cfg.tdte_in.is_empty() || self.cfg.tdte_in.contains(&meta.tdte);
        self.active
    }

    fn on_minute(&mut self, m: usize, mk: &MarketView, oms: &mut VirtualOms) {
        if !self.active {
            return;
        }
        if let Some((id, em)) = self.open {
            if !oms.open_ids().contains(&id) {
                self.open = None;
            } else if m >= self.exit_m || (self.cfg.hold > 0 && m >= em + self.cfg.hold) {
                let _ = oms.close_position(id, "exit");
                self.open = None;
            }
            return;
        }
        if let Some(is_call) = self.pending.take() {
            if m >= self.exit_m {
                return;
            }
            let atm = mk.atm_strike() as i64;
            let off = self.cfg.itm_steps as i64 * mk.strike_step() as i64;
            let k = if is_call { atm - off } else { atm + off } as u32;
            if let Ok(id) = oms.submit_market(k, is_call, Side::Buy, self.cfg.lots, "flow") {
                if self.cfg.stop_pct > 0.0 {
                    let px = oms.mark(k, is_call).unwrap_or(0.0);
                    oms.set_stop_loss(id, px * (1.0 - self.cfg.stop_pct / 100.0));
                }
                self.open = Some((id, m));
                self.trades += 1;
            }
            return;
        }
        if m < self.start_m
            || m > self.end_m
            || (m - self.start_m) % self.cfg.every != 0
            || self.trades >= self.cfg.max_trades
        {
            return;
        }
        let (v, o) = flow_at(mk, self.cfg.window, self.cfg.k_steps);
        let Some(f) = (if self.cfg.signal == "vol" { v } else { o }) else {
            return;
        };
        if f.abs() < self.cfg.thr {
            return;
        }
        let bull = (f > 0.0) == (self.cfg.mode == "follow");
        self.pending = Some(bull);
    }

    fn on_day_end(&mut self, oms: &mut VirtualOms) {
        oms.square_off_all("EOD");
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use core_types::{OhlcBar, SpotBar, TradingDayData, MINUTES};
    use oms_simulator::ExecConfig;

    /// Flat index; from 10:00 every call trades up a tick each minute (buyers) and every put trades down (sellers),
    /// and put OI grows while call OI is flat. Both flows read fully bullish, and `follow` buys a call.
    fn day() -> TradingDayData {
        let (step, k0, n) = (50u32, 25700u32, 13u32);
        let spot: Vec<SpotBar> = (0..MINUTES)
            .map(|_| SpotBar {
                open: 26000.0,
                high: 26000.0,
                low: 26000.0,
                close: 26000.0,
            })
            .collect();
        let t0 = hhmm_to_idx("10:00");
        let (mut calls, mut puts) = (
            vec![OhlcBar::default(); n as usize * MINUTES],
            vec![OhlcBar::default(); n as usize * MINUTES],
        );
        for i in 0..n as usize {
            for m in 0..MINUTES {
                let d = m.saturating_sub(t0) as f32 * 0.05;
                let (c, p) = (100.0 + d, 100.0 - d.min(90.0));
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
                    oi: 1000 + 10 * m.saturating_sub(t0) as u32,
                };
            }
        }
        TradingDayData {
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
        }
    }

    #[test]
    fn flows_read_bullish_and_follow_buys_a_call() {
        let d = day();
        let m = hhmm_to_idx("11:00");
        let (v, o) = flow_at(&MarketView::new(&d, m), 30, 3);
        assert!(
            (v.unwrap() - 1.0).abs() < 1e-9 && (o.unwrap() - 1.0).abs() < 1e-9,
            "{:?} {:?}",
            v,
            o
        );
        let exec = ExecConfig::default();
        let mut st = FlowStrategy::from_value(serde_json::json!({"signal": "oi", "mode": "follow", "thr": 0.5, "start": "10:45", "hold": 30, "max_trades": 1})).unwrap();
        let mut oms = VirtualOms::new(&d, &exec);
        assert!(st.on_day_start(&d.meta()));
        for m in 0..MINUTES {
            oms.minute = m;
            oms.process_triggers(m);
            st.on_minute(m, &MarketView::new(&d, m), &mut oms);
        }
        st.on_day_end(&mut oms);
        let p = &oms.positions[0];
        let e = hhmm_to_idx("10:45") + 1;
        assert!(p.is_call && p.entry_minute == e && p.exit_minute == Some(e + 30));
    }
}
