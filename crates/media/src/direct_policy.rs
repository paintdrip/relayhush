//! Fail-closed policy for one audio-only peer connection.
use std::{fmt, net::IpAddr};
#[derive(Copy, Clone, Debug, Eq, PartialEq)]
pub enum Route {
    Relay,
    Direct,
}
#[derive(Copy, Clone, Debug, Eq, PartialEq)]
pub struct Member {
    pub id: i64,
    pub direct: bool,
}
#[derive(Clone, Eq, PartialEq)]
pub struct Snapshot {
    local: i64,
    remote: i64,
    route: Route,
    lease: String,
    epoch: String,
}
#[derive(Copy, Clone, Debug, Eq, PartialEq)]
pub struct PolicyError;
impl fmt::Display for PolicyError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("invalid or unauthorized peer signaling")
    }
}
impl std::error::Error for PolicyError {}
/// Silencing output is immediate. Resuming requires both the current UI action and fresh
/// authoritative room membership; a failed check never falls back to a cached route.
pub fn authorize_playout_change<E>(
    deafen: bool,
    current: bool,
    refresh: impl FnOnce() -> Result<(), E>,
) -> Result<bool, E> {
    if deafen {
        return Ok(true);
    }
    if !current {
        return Ok(false);
    }
    refresh()?;
    Ok(true)
}

impl Snapshot {
    /// `route`, `lease`, and `members` must come from the authenticated route response; `local_consent` must come from this client's explicit current action.
    pub fn new(
        local: i64,
        route: &str,
        lease: &str,
        epoch: &str,
        members: &[Member],
        local_consent: bool,
    ) -> Result<Self, PolicyError> {
        if members.len() != 2
            || local <= 0
            || lease.is_empty()
            || epoch.is_empty()
            || members.iter().any(|m| m.id <= 0)
            || members.iter().filter(|m| m.id == local).count() != 1
        {
            return Err(PolicyError);
        }
        let remote = members
            .iter()
            .find(|m| m.id != local)
            .ok_or(PolicyError)?
            .id;
        let route = match route {
            "relay" => Route::Relay,
            "direct" if local_consent && members.iter().all(|m| m.direct) => Route::Direct,
            _ => return Err(PolicyError),
        };
        Ok(Self {
            local,
            remote,
            route,
            lease: lease.to_owned(),
            epoch: epoch.to_owned(),
        })
    }
    pub fn route(&self) -> Route {
        self.route
    }
    pub fn peer(&self) -> i64 {
        self.remote
    }
    pub fn lease(&self) -> &str {
        &self.lease
    }
    pub fn epoch(&self) -> &str {
        &self.epoch
    }
    pub fn initiator(&self) -> bool {
        self.local < self.remote
    }
    pub fn still_authorized(&self, current: &Self) -> bool {
        self == current
    }
}
/// A relay candidate may include a non-public related address from its STUN base. Redact it before sending.
pub fn sanitize_candidate(route: Route, text: &str) -> Result<String, PolicyError> {
    if text.contains(['\n', '\r']) || text.len() > 2048 {
        return Err(PolicyError);
    }
    let text = text.strip_prefix("a=").unwrap_or(text);
    let mut p: Vec<_> = text.split_ascii_whitespace().map(str::to_owned).collect();
    if p.len() < 8
        || p.len() % 2 != 0
        || !p[0].starts_with("candidate:")
        || p[1] != "1"
        || !p[2].eq_ignore_ascii_case("udp") && !p[2].eq_ignore_ascii_case("tcp")
        || p[3].parse::<u32>().is_err()
        || !p[5].parse::<u16>().is_ok_and(|v| v > 0)
        || p[6] != "typ"
        || !matches!(p[7].as_str(), "relay" | "host" | "srflx" | "prflx")
    {
        return Err(PolicyError);
    }
    if route == Route::Direct {
        return Ok(p.join(" "));
    }
    if p[7] != "relay"
        || p[4].parse::<IpAddr>().is_err()
        || !p[0][10..]
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, b'+' | b'/'))
    {
        return Err(PolicyError);
    }
    for i in (8..p.len()).step_by(2) {
        match p[i].as_str() {
            "raddr" => {
                p[i + 1] = if p[4].contains(':') { "::" } else { "0.0.0.0" }.into();
            }
            "rport" => p[i + 1] = "0".into(),
            "generation" | "network-id" | "network-cost" if p[i + 1].parse::<u32>().is_ok() => {}
            "tcptype" if matches!(p[i + 1].as_str(), "active" | "passive" | "so") => {}
            "ufrag"
                if p[i + 1]
                    .bytes()
                    .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'+' | b'/')) => {}
            _ => return Err(PolicyError),
        }
    }
    Ok(p.join(" "))
}
/// Restrict this transport to one audio section and RTCP mux. Prevent relay-mode SDP address disclosure.
pub fn sanitize_sdp(route: Route, sdp: &str) -> Result<String, PolicyError> {
    if sdp.len() > 16000
        || !sdp.starts_with("v=0")
        || sdp.lines().filter(|l| l.starts_with("m=")).count() != 1
        || !sdp.lines().any(|l| l.starts_with("m=audio "))
        || !sdp.lines().any(|l| l == "a=mid:0")
        || !sdp.lines().any(|l| l == "a=rtcp-mux")
    {
        return Err(PolicyError);
    }
    let mut out = String::new();
    for l in sdp.lines() {
        if l.starts_with("a=candidate:") {
            out.push_str("a=");
            out.push_str(&sanitize_candidate(route, l)?);
        } else if route == Route::Relay && l.starts_with("a=rtcp:") {
            continue;
        } else if route == Route::Relay && l.starts_with("o=") && l.ends_with(" IN IP4 127.0.0.1") {
            // libwebrtc emits this standard, non-routing origin placeholder. Normalize
            // only the exact anonymous numeric SDP origin; all arbitrary addresses remain rejected.
            let fields: Vec<_> = l.split_ascii_whitespace().collect();
            if fields.len() != 6
                || fields[0] != "o=-"
                || fields[1].parse::<u64>().is_err()
                || fields[2].parse::<u64>().is_err()
                || fields[3..] != ["IN", "IP4", "127.0.0.1"]
            {
                return Err(PolicyError);
            }
            out.push_str(&format!("o=- {} {} IN IP4 0.0.0.0", fields[1], fields[2]));
        } else if route == Route::Relay
            && (l.starts_with("a=remote-candidates:")
                || ((l.starts_with("o=") || l.starts_with("c="))
                    && !l
                        .split_ascii_whitespace()
                        .last()
                        .is_some_and(|x| matches!(x, "0.0.0.0" | "::"))))
        {
            return Err(PolicyError);
        } else {
            out.push_str(l);
        }
        out.push_str("\r\n");
    }
    Ok(out)
}

/// Generation gate independent of media and HTTP threads. An unsafe command invalidates all older permits.
#[derive(Default)]
pub struct IntentEpoch {
    epoch: std::sync::atomic::AtomicU64,
    stopped: std::sync::atomic::AtomicBool,
}
impl IntentEpoch {
    pub fn advance(&self) -> u64 {
        self.epoch.fetch_add(1, std::sync::atomic::Ordering::AcqRel) + 1
    }
    pub fn stop(&self) {
        self.stopped
            .store(true, std::sync::atomic::Ordering::Release);
        self.advance();
    }
    pub fn stopped(&self) -> bool {
        self.stopped.load(std::sync::atomic::Ordering::Acquire)
    }
    pub fn current(&self, epoch: u64) -> bool {
        !self.stopped() && self.epoch.load(std::sync::atomic::Ordering::Acquire) == epoch
    }
}

/// Listener privacy is latched when the safety command is issued, before the
/// serialized signaling worker can wait for HTTP. Only an authenticated,
/// current restore epoch can clear the latch. A later mute/stop/deafen cannot
/// be overwritten by a stale deferred resume.
#[derive(Default)]
pub struct PriorityDeafen(std::sync::atomic::AtomicU64);
impl PriorityDeafen {
    pub fn request(&self, epochs: &IntentEpoch) -> u64 {
        use std::sync::atomic::Ordering;
        let epoch = epochs.advance();
        self.0.fetch_max(epoch, Ordering::SeqCst);
        epoch
    }
    pub fn blocked(&self, epochs: &IntentEpoch) -> bool {
        epochs.stopped() || self.0.load(std::sync::atomic::Ordering::SeqCst) != 0
    }
    pub fn restore_current(&self, epochs: &IntentEpoch, epoch: u64) -> bool {
        use std::sync::atomic::Ordering;
        if !epochs.current(epoch) {
            return false;
        }
        let prior = self.0.load(Ordering::SeqCst);
        if prior > epoch
            || self
                .0
                .compare_exchange(prior, 0, Ordering::SeqCst, Ordering::SeqCst)
                .is_err()
        {
            return false;
        }
        if !epochs.current(epoch) {
            self.0.fetch_max(prior, Ordering::SeqCst);
            return false;
        }
        true
    }
}

/// Bound access to a recently confirmed authenticated route (not the 90-second server lease).
/// Once a previously confirmed route has expired, a late reply cannot revive this worker.
#[derive(Default)]
pub struct AuthorizationWindow(std::sync::Mutex<Option<std::time::Instant>>);
impl AuthorizationWindow {
    pub const MAX_AGE: std::time::Duration = std::time::Duration::from_secs(5);
    pub fn refresh(&self, now: std::time::Instant) -> bool {
        let Ok(mut deadline) = self.0.lock() else {
            return false;
        };
        if deadline.is_some_and(|d| now >= d) {
            return false;
        }
        *deadline = Some(now + Self::MAX_AGE);
        true
    }
    pub fn expired(&self, now: std::time::Instant) -> bool {
        self.0
            .lock()
            .map_or(true, |deadline| deadline.is_some_and(|d| now >= d))
    }
}

/// Recreating a transport never clears the worker's deafen preference or opens microphone.
pub fn fresh_voice_gate(deafened: bool) -> crate::VoiceGate {
    let mut gate = crate::VoiceGate::default();
    gate.set_deafened(deafened);
    gate
}

/// The UI must return the generation attached to the exact peer/epoch it displayed.
/// No generation is valid in Waiting, and no generation is reused within a worker.
#[derive(Default)]
pub struct ConsentGeneration {
    next: u64,
    active: Option<u64>,
}
impl ConsentGeneration {
    pub fn activate(&mut self) -> Option<u64> {
        self.next = self.next.checked_add(1)?;
        self.active = Some(self.next);
        self.active
    }
    pub fn invalidate(&mut self) {
        self.active = None;
    }
    pub fn displayed(&self) -> Option<u64> {
        self.active
    }
    pub fn matches(&self, observed: u64) -> bool {
        self.active == Some(observed)
    }
}
