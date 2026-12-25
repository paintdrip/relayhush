//! Operator-selected capture ceilings and measurement-driven recommendations.
use crate::ScreenGeometry;

/// Opt-in app publication policy only. It does not prove which native codec libraries are linked.
pub const VP8_ONLY_SCREEN: bool = cfg!(feature = "vp8-only-screen");
fn policy_hardware_available(reported: bool) -> bool {
    reported && !VP8_ONLY_SCREEN
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ScreenEncoder {
    SoftwareVp8,
    HardwareH264,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ScreenProfile {
    P480_15,
    P720_30,
    P1080_30,
    Auto,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum QualityLevel {
    P480_15,
    P720_30,
    P1080_30,
}
impl QualityLevel {
    fn lower(self) -> Option<Self> {
        match self {
            Self::P480_15 => None,
            Self::P720_30 => Some(Self::P480_15),
            Self::P1080_30 => Some(Self::P720_30),
        }
    }
    fn higher(self) -> Option<Self> {
        match self {
            Self::P480_15 => Some(Self::P720_30),
            Self::P720_30 => Some(Self::P1080_30),
            Self::P1080_30 => None,
        }
    }
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ScreenPlan {
    profile: ScreenProfile,
    level: QualityLevel,
    geometry: ScreenGeometry,
    bitrate_bps: u64,
    hardware_preferred: bool,
}
impl ScreenPlan {
    pub fn resolve(profile: ScreenProfile, hardware_available: bool) -> Self {
        let hardware_available = policy_hardware_available(hardware_available);
        let level = match profile {
            ScreenProfile::P480_15 => QualityLevel::P480_15,
            ScreenProfile::P720_30 | ScreenProfile::Auto => QualityLevel::P720_30,
            ScreenProfile::P1080_30 if hardware_available => QualityLevel::P1080_30,
            ScreenProfile::P1080_30 => QualityLevel::P720_30,
        };
        Self::at_level(profile, level, hardware_available)
    }
    fn at_level(profile: ScreenProfile, level: QualityLevel, hardware_available: bool) -> Self {
        let hardware_available = policy_hardware_available(hardware_available);
        let level = if VP8_ONLY_SCREEN {
            level.min(QualityLevel::P720_30)
        } else {
            level
        };
        let (w, h, fps, bps) = match level {
            QualityLevel::P480_15 => (854, 480, 15, 650_000),
            QualityLevel::P720_30 => (1280, 720, 30, 1_600_000),
            QualityLevel::P1080_30 => (1920, 1080, 30, 3_200_000),
        };
        Self {
            profile,
            level,
            geometry: ScreenGeometry::new(w, h, fps).expect("preset is bounded"),
            bitrate_bps: bps,
            hardware_preferred: hardware_available,
        }
    }
    /// Legacy custom-geometry adapter. It preserves dimensions (no implicit scaling).
    /// Larger-than-720p software input is rejected rather than silently altered.
    #[cfg(any(feature = "sfu", all(test, feature = "vp8-only-screen")))]
    pub(crate) fn for_geometry(geometry: ScreenGeometry, hardware_available: bool) -> Option<Self> {
        let hardware_available = policy_hardware_available(hardware_available);
        let level = if geometry.height() <= 480 && geometry.width() <= 854 && geometry.fps() <= 15 {
            QualityLevel::P480_15
        } else if geometry.height() <= 720 && geometry.width() <= 1280 {
            QualityLevel::P720_30
        } else if hardware_available {
            QualityLevel::P1080_30
        } else {
            return None;
        };
        let profile = match level {
            QualityLevel::P480_15 => ScreenProfile::P480_15,
            QualityLevel::P720_30 => ScreenProfile::P720_30,
            QualityLevel::P1080_30 => ScreenProfile::P1080_30,
        };
        let mut plan = Self::at_level(profile, level, hardware_available);
        plan.geometry = geometry;
        Some(plan)
    }
    pub fn profile(self) -> ScreenProfile {
        self.profile
    }
    pub fn level(self) -> QualityLevel {
        self.level
    }
    pub fn geometry(self) -> ScreenGeometry {
        self.geometry
    }
    pub fn bitrate_bps(self) -> u64 {
        self.bitrate_bps
    }
    pub fn hardware_preferred(self) -> bool {
        self.hardware_preferred
    }
    /// Reject inconsistent/forbidden plans at the actual publication boundary; do not silently
    /// substitute VP8 for a hardware-preferred plan passed across a policy boundary.
    pub fn publication_encoder(self, hardware_available: bool) -> Option<ScreenEncoder> {
        if self.hardware_preferred {
            return policy_hardware_available(hardware_available)
                .then_some(ScreenEncoder::HardwareH264);
        }
        if self.geometry.width() > 1280
            || self.geometry.height() > 720
            || self.geometry.fps() > 30
            || self.level > QualityLevel::P720_30
            || self.bitrate_bps > 1_600_000
        {
            return None;
        }
        Some(ScreenEncoder::SoftwareVp8)
    }
}
/// All metrics are optional because a missing/default SDK report is not a measurement.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct TrackHealth {
    pub bitrate_bps: Option<u64>,
    pub bytes_sent: Option<u64>,
    pub packets_sent: Option<u64>,
    pub loss_fraction: Option<f64>,
    pub rtt_ms: Option<f64>,
    pub jitter_ms: Option<f64>,
    pub audio_level: Option<f64>,
    pub encoder_implementation: Option<String>,
    pub encoder_hardware: Option<bool>,
    pub encoder_power_efficient: Option<bool>,
    pub encoder_cpu_limited: Option<bool>,
    pub encoded_width: Option<u32>,
    pub encoded_height: Option<u32>,
    pub encoded_fps: Option<f64>,
}
#[derive(Debug, Clone, Default, PartialEq)]
pub struct MediaHealth {
    pub audio: TrackHealth,
    pub screen: TrackHealth,
    pub available_outgoing_bps: Option<u64>,
    pub transport_rtt_ms: Option<f64>,
}
/// Recommendations, not applied changes. The owner must explicitly replace the
/// same capture source with the new plan and call `commit_transition` on success.
/// Unknown/stale measurements do not count as good samples. Consecutive samples
/// must be spaced by the controller (recommended >=1s); the SDK reports snapshots.
pub struct ScreenQualityController {
    current: ScreenPlan,
    hardware_available: bool,
    pending: Option<ScreenPlan>,
    good: u8,
    bad: u8,
}
impl ScreenQualityController {
    pub fn new(profile: ScreenProfile, hardware_available: bool) -> Self {
        let hardware_available = policy_hardware_available(hardware_available);
        Self {
            current: ScreenPlan::resolve(profile, hardware_available),
            hardware_available,
            pending: None,
            good: 0,
            bad: 0,
        }
    }
    pub fn current(&self) -> ScreenPlan {
        self.current
    }
    fn ceiling(&self) -> QualityLevel {
        match self.current.profile {
            ScreenProfile::P480_15 => QualityLevel::P480_15,
            ScreenProfile::P720_30 => QualityLevel::P720_30,
            ScreenProfile::P1080_30 | ScreenProfile::Auto if self.hardware_available => {
                QualityLevel::P1080_30
            }
            _ => QualityLevel::P720_30,
        }
    }
    fn recommend(&mut self, level: QualityLevel) -> Option<ScreenPlan> {
        let plan = ScreenPlan::at_level(self.current.profile, level, self.hardware_available);
        if plan == self.current {
            return None;
        }
        self.pending = Some(plan);
        self.good = 0;
        self.bad = 0;
        Some(plan)
    }
    pub fn observe(&mut self, health: &MediaHealth) -> Option<ScreenPlan> {
        if self.pending.is_some() {
            return None;
        }
        // A known software encoder means capability preference did not materialize.
        if health.screen.encoder_hardware == Some(false) && self.hardware_available {
            self.hardware_available = false;
            return self.recommend(self.current.level.min(QualityLevel::P720_30));
        }
        let loss = health
            .audio
            .loss_fraction
            .filter(|v| v.is_finite() && (0.0..=1.0).contains(v));
        let rtt = health.audio.rtt_ms.filter(|v| v.is_finite() && *v > 0.0);
        let available = health.available_outgoing_bps.filter(|v| *v > 0);
        let severe = loss.is_some_and(|v| v >= 0.12) || rtt.is_some_and(|v| v >= 500.0);
        let poor = severe
            || loss.is_some_and(|v| v >= 0.06)
            || rtt.is_some_and(|v| v >= 300.0)
            || health.screen.encoder_cpu_limited == Some(true)
            || health
                .screen
                .loss_fraction
                .is_some_and(|v| v.is_finite() && (0.08..=1.0).contains(&v))
            || available.is_some_and(|v| v < self.current.bitrate_bps + 128_000);
        if poor {
            self.good = 0;
            self.bad = self.bad.saturating_add(1);
            if severe || self.bad >= 2 {
                return self
                    .current
                    .level
                    .lower()
                    .and_then(|next| self.recommend(next));
            }
            return None;
        }
        self.bad = 0;
        let Some(next) = self.current.level.higher().filter(|v| *v <= self.ceiling()) else {
            self.good = 0;
            return None;
        };
        let candidate = ScreenPlan::at_level(self.current.profile, next, self.hardware_available);
        let good = loss.is_some_and(|v| v <= 0.02)
            && rtt.is_some_and(|v| v <= 180.0)
            && available
                .is_some_and(|v| v >= candidate.bitrate_bps.saturating_mul(3) / 2 + 128_000)
            && (next != QualityLevel::P1080_30 || health.screen.encoder_hardware == Some(true));
        self.good = if good { self.good.saturating_add(1) } else { 0 };
        if self.good >= 5 {
            self.recommend(next)
        } else {
            None
        }
    }
    /// Commit only the exact pending plan after the adapter confirms a real republish.
    pub fn commit_transition(&mut self, plan: ScreenPlan) -> bool {
        if self.pending != Some(plan) {
            return false;
        }
        self.current = plan;
        self.pending = None;
        true
    }
    pub fn cancel_transition(&mut self) {
        self.pending = None;
        self.good = 0;
        self.bad = 0;
    }
}

#[cfg(all(test, feature = "vp8-only-screen"))]
mod vp8_tests {
    use super::*;
    #[test]
    fn hardware_preferred_and_oversize_forged_plans_are_rejected_at_publish_boundary() {
        let mut plan = ScreenPlan::resolve(ScreenProfile::Auto, true);
        plan.hardware_preferred = true;
        assert!(plan.publication_encoder(true).is_none());
        plan.hardware_preferred = false;
        plan.geometry = ScreenGeometry::new(1920, 1080, 30).unwrap();
        assert!(plan.publication_encoder(true).is_none());
    }
    #[test]
    fn legacy_custom_geometry_rejects_high_even_if_hardware_reported() {
        assert!(
            ScreenPlan::for_geometry(ScreenGeometry::new(1920, 1080, 30).unwrap(), true).is_none()
        );
        let plan =
            ScreenPlan::for_geometry(ScreenGeometry::new(1280, 720, 30).unwrap(), true).unwrap();
        assert_eq!(
            plan.publication_encoder(true),
            Some(ScreenEncoder::SoftwareVp8)
        );
    }
}
