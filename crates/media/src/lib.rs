//! Fail-closed voice intent policy and optional native LiveKit transport.
#[cfg(feature = "isolated-media-evidence")]
pub mod diagnostic;
#[cfg(feature = "sfu")]
mod fixed_pcm;
#[cfg(feature = "sfu")]
mod headset_processing;
mod participant_mix;
#[cfg(feature = "sfu")]
mod pcm_delivery;
#[cfg(any(feature = "sfu", test))]
mod pending_health;
mod screen_delivery;
#[cfg(any(feature = "sfu", test))]
mod screen_wait;
pub use participant_mix::{ParticipantMix, participant_gain_supported};
/// Diagnostic build receipt reflects the media crate's actual selected graph.
#[cfg(feature = "synthetic-sender-stats")]
pub const fn synthetic_sender_stats_supported() -> bool {
    cfg!(all(
        target_os = "linux",
        not(feature = "isolated-media-evidence")
    ))
}

pub use screen_delivery::LatestScreenFrame;
use std::{
    fmt,
    sync::atomic::{AtomicU64, Ordering},
};

static INTENT_EPOCH: AtomicU64 = AtomicU64::new(1);

/// Monotonic atomic cancellation signals are independent of native SDK locks.
#[cfg(any(feature = "sfu", test))]
#[derive(Default)]
struct IntentSignal(AtomicU64);
#[cfg(any(feature = "sfu", test))]
impl IntentSignal {
    fn publish(&self, epoch: u64) {
        self.0.fetch_max(epoch, Ordering::SeqCst);
    }
    fn cancel(&self) {
        self.publish(INTENT_EPOCH.fetch_add(1, Ordering::Relaxed));
    }
    fn accepts(&self, epoch: u64) -> bool {
        self.0.load(Ordering::SeqCst) == epoch
    }
    fn cancel_if_current(&self, epoch: u64) {
        let next = INTENT_EPOCH.fetch_add(1, Ordering::Relaxed);
        let _ = self
            .0
            .compare_exchange(epoch, next, Ordering::SeqCst, Ordering::SeqCst);
    }
}

/// A queued output action belongs to one explicit, already-observed receive epoch.
/// Stopping is visible immediately. Resuming is applied only by the original
/// connected session's worker after checking that no newer stop superseded it.
#[cfg(any(feature = "sfu", test))]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct OutputIntent {
    stamp: u64,
    deafened: bool,
    sequence: u64,
}
#[cfg(any(feature = "sfu", test))]
impl OutputIntent {
    pub fn sequence(self) -> u64 {
        self.sequence
    }
}
#[cfg(any(feature = "sfu", test))]
#[derive(Default)]
struct OutputSignal(AtomicU64);
#[cfg(any(feature = "sfu", test))]
impl OutputSignal {
    fn blocked(&self) -> bool {
        self.0.load(Ordering::SeqCst) & 1 != 0
    }
    fn intent(&self, deafened: bool) -> OutputIntent {
        // Observe first: a resume queued before a concurrent stop may never
        // borrow the new stop's right to resume, even if enqueued later.
        let observed = self.0.load(Ordering::SeqCst);
        let sequence = INTENT_EPOCH.fetch_add(1, Ordering::Relaxed);
        let stamp = if deafened {
            let stop = (sequence << 1) | 1;
            self.0.fetch_max(stop, Ordering::SeqCst);
            stop
        } else {
            observed
        };
        OutputIntent {
            stamp,
            deafened,
            sequence,
        }
    }
    fn is_current_resume(&self, edge: OutputIntent) -> bool {
        !edge.deafened
            && edge.stamp & 1 == 1
            && edge.stamp.checked_add(1) == Some(self.0.load(Ordering::SeqCst))
    }
    /// Re-arm only forwarding for a missing, ordinary, full-volume microphone on the
    /// exact already-applied stopped→listening edge. No permission, source or gain is changed.
    fn prime_detached_mic(
        &self,
        resume: Option<OutputIntent>,
        gain: u8,
        microphone: bool,
        eligible: bool,
    ) -> bool {
        gain == 100
            && microphone
            && eligible
            && resume.is_some_and(|edge| self.is_current_resume(edge))
    }
    fn apply(&self, action: OutputIntent) -> bool {
        if action.deafened {
            return self.0.load(Ordering::SeqCst) == action.stamp;
        }
        let resumed = action.stamp + (action.stamp & 1);
        self.0
            .compare_exchange(action.stamp, resumed, Ordering::SeqCst, Ordering::SeqCst)
            .is_ok()
    }
}

#[cfg(any(feature = "sfu", test))]
fn waiting_for_mic(gain: u8, wanted: bool, allowed: bool, muted: bool, attached: bool) -> bool {
    gain > 0 && wanted && allowed && !muted && !attached
}

#[cfg(test)]
mod hearing_resume_edge_tests {
    use super::*;
    #[test]
    fn waiting_needs_an_actual_wanted_permitted_unmuted_detached_voice() {
        for gain in [0, 1, 40, 100] {
            for bits in 0u8..16 {
                let (wanted, allowed, muted, attached) =
                    (bits & 1 != 0, bits & 2 != 0, bits & 4 != 0, bits & 8 != 0);
                assert_eq!(
                    waiting_for_mic(gain, wanted, allowed, muted, attached),
                    gain > 0 && wanted && allowed && !muted && !attached
                );
            }
        }
    }
    #[test]
    fn only_a_current_explicit_hearing_resume_may_prime_one_full_plain_voice() {
        let signal = OutputSignal::default();
        let initial_resume = signal.intent(false);
        assert!(signal.apply(initial_resume));
        assert!(!signal.prime_detached_mic(Some(initial_resume), 100, true, true));
        let stop = signal.intent(true);
        assert!(signal.apply(stop));
        let resume = signal.intent(false);
        assert!(!signal.prime_detached_mic(Some(resume), 100, true, true));
        assert!(signal.apply(resume));
        assert!(signal.prime_detached_mic(Some(resume), 100, true, true));
        for gain in 0..100 {
            assert!(!signal.prime_detached_mic(Some(resume), gain, true, true));
        }
        for (intent, voice, allowed) in [
            (None, true, true),
            (Some(stop), true, true),
            (Some(resume), false, true),
            (Some(resume), true, false),
        ] {
            assert!(!signal.prime_detached_mic(intent, 100, voice, allowed));
        }
        let later_stop = signal.intent(true);
        assert!(!signal.prime_detached_mic(Some(resume), 100, true, true));
        assert!(signal.apply(later_stop));
        let later = signal.intent(false);
        assert!(signal.apply(later));
        assert!(!signal.prime_detached_mic(Some(resume), 100, true, true));
        assert!(signal.prime_detached_mic(Some(later), 100, true, true));
    }
}

/// Opaque user-intent ticket, revoked whenever a newer operation or disconnect occurs.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct UnmutePermit(u64);

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MediaError {
    InvalidCredentials,
    Busy,
    DeviceUnavailable,
    DeviceOperation,
    ConnectionFailed,
    NotConnected,
    MicrophoneBlocked,
    PlaybackIntentSuperseded,
    PublishFailed,
    DisconnectFailed,
    InvalidScreenFrame,
    ScreenUnavailable,
    InvalidAppAudioFrame,
    AppAudioUnavailable,
}

impl fmt::Display for MediaError {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        out.write_str(match self {
            Self::InvalidCredentials => "invalid media credentials or insecure endpoint",
            Self::Busy => "another native voice session is active",
            Self::DeviceUnavailable => "native audio devices unavailable",
            Self::DeviceOperation => "audio device operation failed",
            Self::ConnectionFailed => "media connection failed",
            Self::NotConnected => "media session is not connected",
            Self::MicrophoneBlocked => "microphone requires connected, undeafened session",
            Self::PlaybackIntentSuperseded => "playback request superseded by a newer action",
            Self::PublishFailed => "could not publish microphone",
            Self::DisconnectFailed => "could not close media session",
            Self::InvalidScreenFrame => "screen frame geometry or stride is invalid",
            Self::ScreenUnavailable => "screen source is not active or selected",
            Self::InvalidAppAudioFrame => {
                "app audio requires exactly 960 interleaved stereo PCM16 samples"
            }
            Self::AppAudioUnavailable => "app audio source is not active or selected",
        })
    }
}
impl std::error::Error for MediaError {}

/// Tokens are never echoed in errors. Cleartext is allowed solely for local development.
pub fn validate_credentials(endpoint: &str, token: &str) -> Result<(), MediaError> {
    let url = url::Url::parse(endpoint).map_err(|_| MediaError::InvalidCredentials)?;
    let local = match url.host() {
        Some(url::Host::Ipv4(ip)) => ip.is_loopback(),
        Some(url::Host::Ipv6(ip)) => ip.is_loopback(),
        Some(url::Host::Domain("localhost")) => true,
        _ => false,
    };
    if !(url.scheme() == "wss" || (url.scheme() == "ws" && local))
        || url.host().is_none()
        || !url.username().is_empty()
        || url.password().is_some()
        || url.fragment().is_some()
        || url.query().is_some()
        || token.is_empty()
        || token.chars().any(char::is_whitespace)
    {
        return Err(MediaError::InvalidCredentials);
    }
    Ok(())
}

#[derive(Debug, Default, PartialEq, Eq)]
pub struct VoiceGate {
    connected: bool,
    deafened: bool,
    unmuted: bool,
    epoch: u64,
}
impl VoiceGate {
    pub fn connected(&mut self) {
        self.connected = true;
        self.mute();
    }
    pub fn disconnected(&mut self) {
        self.connected = false;
        self.mute();
    }
    pub fn request_unmute(&mut self) -> bool {
        let permit = self.issue_unmute_permit();
        self.activate_permit(permit)
    }
    pub fn issue_unmute_permit(&mut self) -> UnmutePermit {
        self.epoch = INTENT_EPOCH.fetch_add(1, Ordering::Relaxed);
        UnmutePermit(self.epoch)
    }
    pub fn permit_is_current(&self, permit: UnmutePermit) -> bool {
        self.connected && !self.deafened && self.epoch == permit.0
    }
    pub fn activate_permit(&mut self, permit: UnmutePermit) -> bool {
        if !self.permit_is_current(permit) {
            return false;
        }
        self.unmuted = true;
        true
    }
    pub fn mute(&mut self) {
        self.epoch = INTENT_EPOCH.fetch_add(1, Ordering::Relaxed);
        self.force_silent();
    }
    fn force_silent(&mut self) {
        self.unmuted = false;
    }
    pub fn set_deafened(&mut self, deafened: bool) {
        self.deafened = deafened;
        if deafened {
            self.mute();
        }
    }
    pub fn can_transmit(&self) -> bool {
        self.connected && !self.deafened && self.unmuted
    }
    pub fn can_receive(&self) -> bool {
        self.connected && !self.deafened
    }
    pub fn is_deafened(&self) -> bool {
        self.deafened
    }
}

/// A unique source generation; invalidated when capture stops or reconnects.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ScreenPermit(u64);
impl ScreenPermit {
    fn fresh() -> Self {
        Self(INTENT_EPOCH.fetch_add(1, Ordering::Relaxed))
    }
}
#[derive(Debug, Default)]
pub struct ScreenIntent {
    current: Option<ScreenPermit>,
}
impl ScreenIntent {
    pub fn request(&mut self) -> ScreenPermit {
        let permit = ScreenPermit::fresh();
        self.current = Some(permit);
        permit
    }
    pub fn stop(&mut self) {
        self.current = None;
    }
    pub fn accepts(&self, permit: ScreenPermit) -> bool {
        self.current == Some(permit)
    }
}

/// Distinct permit for an externally selected, process-scoped app audio capture.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct AppAudioPermit(u64);
#[derive(Debug, Default)]
pub struct AppAudioIntent {
    current: Option<AppAudioPermit>,
}
impl AppAudioIntent {
    pub fn request(&mut self) -> AppAudioPermit {
        let permit = AppAudioPermit(INTENT_EPOCH.fetch_add(1, Ordering::Relaxed));
        self.current = Some(permit);
        permit
    }
    pub fn stop(&mut self) {
        self.current = None;
    }
    /// A delayed end-of-source is not a request to stop a newer selection.
    pub fn stop_if_current(&mut self, permit: AppAudioPermit) -> bool {
        if self.accepts(permit) {
            self.stop();
            true
        } else {
            false
        }
    }
    pub fn accepts(&self, permit: AppAudioPermit) -> bool {
        self.current == Some(permit)
    }
}
/// Unique receive-only application-audio activation. Never authorizes capture.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct AppAudioListenPermit(u64);
#[cfg(any(feature = "sfu", test))]
impl AppAudioListenPermit {
    fn fresh() -> Self {
        Self(INTENT_EPOCH.fetch_add(1, Ordering::Relaxed))
    }
}
/// Receipt for a receive-only stop. Native cleanup may affect only an older selection.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct AppAudioListenStop(u64);
#[cfg(any(feature = "sfu", test))]
impl AppAudioListenStop {
    pub fn sequence(self) -> u64 {
        self.0
    }
    fn fresh() -> Self {
        Self(INTENT_EPOCH.fetch_add(1, Ordering::Relaxed))
    }
    fn cancels(self, permit: AppAudioListenPermit) -> bool {
        permit.0 < self.0
    }
}
/// Exactly 10 ms of 48kHz interleaved stereo signed PCM, separate from microphone.
pub fn validate_app_audio_pcm(samples: &[i16]) -> Result<(), MediaError> {
    if samples.len() == 960 {
        Ok(())
    } else {
        Err(MediaError::InvalidAppAudioFrame)
    }
}

/// Bounded CPU raw-screen transport profile. It does not choose capture targets.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ScreenGeometry {
    width: u32,
    height: u32,
    fps: u32,
}
impl ScreenGeometry {
    pub fn new(width: u32, height: u32, fps: u32) -> Result<Self, MediaError> {
        if !(2..=1920).contains(&width)
            || !(2..=1080).contains(&height)
            || width % 2 != 0
            || height % 2 != 0
            || !(1..=30).contains(&fps)
        {
            return Err(MediaError::InvalidScreenFrame);
        }
        Ok(Self { width, height, fps })
    }
    pub fn width(self) -> u32 {
        self.width
    }
    pub fn height(self) -> u32 {
        self.height
    }
    pub fn fps(self) -> u32 {
        self.fps
    }
    pub fn validate_bgra(self, stride: u32, len: usize) -> Result<(), MediaError> {
        let min_stride = self.width * 4;
        let valid = stride >= min_stride
            && stride <= min_stride + 4096
            && (stride as usize).checked_mul(self.height as usize) == Some(len);
        if valid {
            Ok(())
        } else {
            Err(MediaError::InvalidScreenFrame)
        }
    }
}

#[cfg(feature = "sfu")]
mod sfu;
#[cfg(feature = "sfu")]
pub use sfu::{
    AudioDevice, AudioProcessingCapabilities, ConnectStage, DecodedScreenFrame, LocalVoiceState,
    MuteHandle, RemoteAppAudio, RemoteScreen, ScreenReceiver, VoiceSession,
};
#[cfg(feature = "isolated-media-evidence")]
pub use sfu::{DiagnosticMicReceiver, DiagnosticTransportProof};

#[cfg(test)]
mod intent_tests {
    use super::*;
    #[test]
    fn incoming_deafen_preempts_stale_resumes_without_reopening_a_microphone() {
        let output = OutputSignal::default();
        let mut mic = VoiceGate::default();
        mic.connected();
        assert!(mic.request_unmute());
        let stale_resume = output.intent(false);
        let first = output.intent(true);
        assert!(output.blocked());
        assert!(!output.apply(stale_resume));
        assert!(output.apply(first));
        mic.set_deafened(true);
        let before_newer_stop = output.intent(false);
        let second = output.intent(true);
        assert!(!output.apply(before_newer_stop));
        assert!(!output.apply(first));
        assert!(output.apply(second));
        let current = output.intent(false);
        assert!(
            output.blocked(),
            "requesting play is not an applied receiver acknowledgement"
        );
        assert!(output.apply(current));
        assert!(!output.blocked());
        assert!(
            !output.apply(second),
            "old stop cleanup cannot clobber resumed playback"
        );
        mic.set_deafened(false);
        assert!(!mic.can_transmit());
    }
    #[test]
    fn receiver_stream_stop_is_monotonic_and_independent() {
        let receiving = IntentSignal::default();
        let mic = IntentSignal::default();
        let outgoing = IntentSignal::default();
        let video = IntentSignal::default();
        let m = ScreenPermit::fresh().0;
        let o = ScreenPermit::fresh().0;
        let v = ScreenPermit::fresh().0;
        mic.publish(m);
        outgoing.publish(o);
        video.publish(v);
        let pending = AppAudioListenPermit::fresh();
        receiving.publish(pending.0);
        let stop = AppAudioListenStop::fresh();
        receiving.publish(stop.0);
        receiving.publish(pending.0);
        assert!(!receiving.accepts(pending.0));
        assert!(stop.cancels(pending));
        let later = AppAudioListenPermit::fresh();
        receiving.publish(later.0);
        receiving.publish(stop.0);
        assert!(receiving.accepts(later.0));
        receiving.cancel_if_current(pending.0);
        assert!(receiving.accepts(later.0));
        assert!(!stop.cancels(later));
        assert!(mic.accepts(m) && outgoing.accepts(o) && video.accepts(v));
    }
    #[test]
    fn screen_view_replacement_is_independent_of_old_drop_microphone_and_stream_sound() {
        let video = IntentSignal::default();
        let microphone = IntentSignal::default();
        let sound = IntentSignal::default();
        let voice = ScreenPermit::fresh().0;
        let listening = AppAudioListenPermit::fresh().0;
        microphone.publish(voice);
        sound.publish(listening);
        let old = ScreenPermit::fresh().0;
        video.publish(old);
        video.cancel();
        let replacement = ScreenPermit::fresh().0;
        video.publish(replacement);
        video.cancel_if_current(old);
        assert!(!video.accepts(old));
        assert!(video.accepts(replacement));
        assert!(microphone.accepts(voice));
        assert!(sound.accepts(listening));
        video.cancel_if_current(replacement);
        assert!(!video.accepts(replacement));
    }
    #[test]
    fn lock_free_cancel_cannot_be_overwritten_by_stale_queued_intent() {
        let signal = IntentSignal::default();
        let stale = INTENT_EPOCH.fetch_add(1, Ordering::Relaxed);
        signal.publish(stale);
        assert!(signal.accepts(stale));
        signal.cancel();
        signal.publish(stale);
        assert!(!signal.accepts(stale));
        let fresh = INTENT_EPOCH.fetch_add(1, Ordering::Relaxed);
        signal.publish(fresh);
        assert!(signal.accepts(fresh));
    }
}

mod quality;
pub use quality::{
    MediaHealth, QualityLevel, ScreenEncoder, ScreenPlan, ScreenProfile, ScreenQualityController,
    TrackHealth, VP8_ONLY_SCREEN,
};

#[cfg(feature = "sfu")]
mod health;

#[cfg(feature = "sfu")]
mod direct;
pub mod direct_policy;
#[cfg(feature = "sfu")]
pub mod direct_worker;
