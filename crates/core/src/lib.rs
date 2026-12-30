//! Deterministic privacy and media control policies; no media is transmitted here.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Route {
    Relay,
    Direct,
    Sfu,
}
#[derive(Debug, Clone, Copy)]
pub struct CallPolicy {
    route: Route,
}
impl CallPolicy {
    pub fn for_members(count: usize, local_direct: bool, remote_direct: bool) -> Option<Self> {
        let route = match count {
            0..=1 => return None,
            2 if local_direct && remote_direct => Route::Direct,
            2 => Route::Relay,
            _ => Route::Sfu,
        };
        Some(Self { route })
    }
    pub fn route(self) -> Route {
        self.route
    }
    pub fn update_members(&mut self, count: usize, local_direct: bool, remote_direct: bool) {
        // Never silently change an established group into direct connectivity.
        if self.route == Route::Sfu {
            return;
        }
        if self.route == Route::Relay && count <= 2 {
            return;
        }
        self.route =
            Self::for_members(count, local_direct, remote_direct).map_or(Route::Relay, |p| p.route);
    }
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CaptureTarget {
    Window(u64),
    Monitor(u64),
}
#[derive(Debug, Default)]
pub struct CaptureSession {
    target: Option<CaptureTarget>,
    generation: u64,
}
impl CaptureSession {
    pub fn start(&mut self, target: CaptureTarget, approved: bool) -> bool {
        self.ended_by_os();
        if !approved {
            return false;
        }
        self.target = Some(target);
        true
    }
    pub fn ended_by_os(&mut self) {
        self.target = None;
        self.generation = self.generation.wrapping_add(1);
    }
    pub fn target(&self) -> Option<CaptureTarget> {
        self.target
    }
    pub fn generation(&self) -> u64 {
        self.generation
    }
    pub fn accepts_frame(&self, generation: u64) -> bool {
        self.target.is_some() && self.generation == generation
    }
}
#[derive(Debug)]
pub struct VoiceGate {
    connected: bool,
    muted: bool,
    deafened: bool,
    pressed: bool,
    vad_mode: bool,
    voice_active: bool,
}
impl Default for VoiceGate {
    fn default() -> Self {
        Self {
            connected: false,
            muted: true,
            deafened: false,
            pressed: false,
            vad_mode: false,
            voice_active: false,
        }
    }
}
impl VoiceGate {
    pub fn set_connected(&mut self, on: bool) {
        self.connected = on;
        if !on {
            self.clear();
        }
    }
    pub fn set_muted(&mut self, on: bool) {
        self.muted = on;
        if on {
            self.clear();
        }
    }
    pub fn set_deafened(&mut self, on: bool) {
        self.deafened = on;
        if on {
            self.clear();
        }
    }
    pub fn set_pressed(&mut self, on: bool) {
        self.pressed = on && self.connected && !self.muted && !self.deafened;
    }
    pub fn set_vad_mode(&mut self, on: bool) {
        self.clear();
        self.vad_mode = on;
    }
    pub fn set_voice_active(&mut self, on: bool) {
        self.voice_active = on && self.connected && !self.muted && !self.deafened;
    }
    pub fn clear(&mut self) {
        self.pressed = false;
        self.voice_active = false;
    }
    pub fn can_send(&self) -> bool {
        self.connected
            && !self.muted
            && !self.deafened
            && if self.vad_mode {
                self.voice_active
            } else {
                self.pressed
            }
    }
}
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum QualityProfile {
    P480_15,
    P720_30,
    P1080_30,
    P1080_60,
}
impl QualityProfile {
    /// Conservative starting budgets in kbit/s; the real encoder must listen to RTCP feedback too.
    pub fn adapt(self, uplink_kbps: u32, voice_healthy: bool, hardware: bool) -> Option<Self> {
        if !voice_healthy {
            return None;
        }
        let budget = uplink_kbps.saturating_sub(256);
        let ceiling = if hardware {
            self
        } else {
            self.min(Self::P720_30)
        };
        [Self::P1080_60, Self::P1080_30, Self::P720_30, Self::P480_15]
            .into_iter()
            .find(|p| *p <= ceiling && p.bitrate() <= budget)
    }
    pub const fn bitrate(self) -> u32 {
        match self {
            Self::P480_15 => 600,
            Self::P720_30 => 1800,
            Self::P1080_30 => 4000,
            Self::P1080_60 => 6500,
        }
    }
    pub const fn dimensions(self) -> (u32, u32, u32) {
        match self {
            Self::P480_15 => (854, 480, 15),
            Self::P720_30 => (1280, 720, 30),
            Self::P1080_30 => (1920, 1080, 30),
            Self::P1080_60 => (1920, 1080, 60),
        }
    }
}

/// An authenticated SFU participant has a stable account ID and an opaque,
/// per-lease fingerprint. Bare identities remain valid only for old isolated
/// developer fixtures; the member gateway always requires the suffix.
pub fn sfu_member_identity(identity: &str) -> Option<(i64, Option<&str>)> {
    let tail = identity.strip_prefix("user-")?;
    let (id, fingerprint) = match tail.split_once('.') {
        Some((id, session))
            if session.len() == 32
                && session
                    .bytes()
                    .all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)) =>
        {
            (id, Some(session))
        }
        Some(_) => return None,
        None => (tail, None),
    };
    let number: i64 = id.parse().ok()?;
    (number > 0 && id == number.to_string()).then_some((number, fingerprint))
}

#[cfg(test)]
mod sfu_identity_tests {
    use super::*;
    #[test]
    fn exact_canonical_account_and_session_suffix() {
        assert_eq!(
            sfu_member_identity("user-42.0123456789abcdef0123456789abcdef"),
            Some((42, Some("0123456789abcdef0123456789abcdef")))
        );
        assert_eq!(sfu_member_identity("user-42"), Some((42, None)));
        for bad in [
            "user-042",
            "user-0",
            "user--2",
            "user-1.",
            "user-5.0",
            "user-7.0123456789abcdef0123456789abcdEf",
            "user-2.0123456789abcdef0123456789abcdef.0",
        ] {
            assert!(sfu_member_identity(bad).is_none());
        }
    }
}
