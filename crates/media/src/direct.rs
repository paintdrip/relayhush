//! Native one-to-one audio, authenticated signaling transport owned by the caller.
use crate::direct_policy::{
    AuthorizationWindow, IntentEpoch, Route, Snapshot, sanitize_candidate, sanitize_sdp,
};
use crate::{MediaError, VoiceGate};
use livekit::webrtc::{
    MediaType,
    audio_track::RtcAudioTrack,
    ice_candidate::IceCandidate,
    media_stream_track::MediaStreamTrack,
    peer_connection::{AnswerOptions, OfferOptions, PeerConnection, PeerConnectionState},
    peer_connection_factory::{
        ContinualGatheringPolicy, IceServer, IceTransportsType, PeerConnectionFactory,
        RtcConfiguration, native::PeerConnectionFactoryExt,
    },
    rtp_sender::RtpSender,
    rtp_transceiver::{RtpTransceiverDirection, RtpTransceiverInit},
    session_description::{SdpType, SessionDescription},
};
use std::{
    sync::{
        Arc, Mutex,
        atomic::{AtomicBool, Ordering},
    },
    time::{Duration, Instant},
};
use tokio::sync::mpsc;

// Chromium MediaStreamTrack::set_enabled returns whether state changed, NOT
// whether the requested state is now true. Repeated mute/selection must be
// idempotent and verify the actual state without treating false as failure.
fn set_track_enabled_checked(track: &RtcAudioTrack, enabled: bool) -> bool {
    track.set_enabled(enabled);
    track.enabled() == enabled
}

/// The HTTP layer supplies unique request nonces. Never log payloads, ICE credentials or lease.
pub struct Signal {
    pub kind: &'static str,
    pub payload: String,
}
#[derive(Copy, Clone, PartialEq, Eq)]
enum Phase {
    Waiting,
    Offered,
    Established,
    Closed,
}
struct Adm(PeerConnectionFactory);
impl Drop for Adm {
    fn drop(&mut self) {
        self.0.set_adm_recording_enabled(false);
        self.0.set_adm_playout_enabled(false);
        let _ = self.0.stop_recording();
        let _ = self.0.stop_playout();
        self.0.release_platform_adm();
    }
}
/// A route is immutable throughout this session. Poll authenticated route at least once per second;
/// call `check_authorization(None)` on a failed poll/lease expiry/remote leave, not after a retry loop.
/// No automatic reconnection or route fallback; create a new session only on a fresh route snapshot.
#[derive(Default)]
pub(crate) struct MicIntent {
    epoch: IntentEpoch,
    auth: AuthorizationWindow,
    track: Mutex<Option<(u64, RtcAudioTrack)>>,
}
impl MicIntent {
    pub(crate) fn advance(&self) -> u64 {
        self.epoch.advance()
    }
    pub(crate) fn stop(&self) {
        self.epoch.stop()
    }
    pub(crate) fn stopped(&self) -> bool {
        self.epoch.stopped()
    }
    pub(crate) fn current(&self, epoch: u64) -> bool {
        self.epoch.current(epoch) && !self.auth.expired(Instant::now())
    }
    pub(crate) fn authorize(&self) -> bool {
        let ok = self.auth.refresh(Instant::now());
        if !ok {
            self.stop()
        }
        ok && !self.stopped()
    }
    pub(crate) fn silence_if_stale(&self) {
        if self.auth.expired(Instant::now()) {
            self.stop()
        }
        if let Ok(mut slot) = self.track.lock()
            && slot.as_ref().is_some_and(|(e, _)| !self.current(*e))
            && let Some((_, track)) = slot.take()
            && !set_track_enabled_checked(&track, false)
        {
            self.stop();
        }
    }
    fn register(&self, epoch: u64, track: RtcAudioTrack) -> bool {
        let Ok(mut slot) = self.track.lock() else {
            return false;
        };
        if !self.current(epoch) {
            return false;
        };
        *slot = Some((epoch, track));
        true
    }
    fn activate(&self, epoch: u64) -> bool {
        let Ok(slot) = self.track.lock() else {
            return false;
        };
        self.current(epoch)
            && slot
                .as_ref()
                .is_some_and(|(e, t)| *e == epoch && set_track_enabled_checked(t, true))
    }
}

pub struct PeerSession {
    participant_mix: crate::ParticipantMix,
    mix_applied_track: Option<String>,
    snapshot: Snapshot,
    pc: PeerConnection,
    adm: Adm,
    sender: Option<RtpSender>,
    gate: VoiceGate,
    // Negotiated device track, always disabled while no explicit permit is active.
    // Kept attached to avoid changing source type and the pinned null-detach bug.
    device_track: Option<RtcAudioTrack>,
    mic: Option<RtcAudioTrack>,
    phase: Phase,
    candidates: mpsc::Receiver<String>,
    callback_failed: Arc<AtomicBool>,
    pending: Vec<String>,
    intent: Arc<MicIntent>,
}
impl PeerSession {
    pub fn new(
        snapshot: Snapshot,
        ice_servers: Vec<IceServer>,
        deafened: bool,
    ) -> Result<Self, MediaError> {
        Self::new_with_participant_mix(
            snapshot,
            ice_servers,
            deafened,
            crate::ParticipantMix::default(),
        )
    }
    pub(crate) fn new_with_participant_mix(
        snapshot: Snapshot,
        ice_servers: Vec<IceServer>,
        deafened: bool,
        mix: crate::ParticipantMix,
    ) -> Result<Self, MediaError> {
        let mix = mix.checked();
        if snapshot.route() == Route::Relay
            && !ice_servers.iter().any(|x| {
                x.urls
                    .iter()
                    .any(|u| u.starts_with("turn:") || u.starts_with("turns:"))
            })
        {
            return Err(MediaError::InvalidCredentials);
        }
        let factory = PeerConnectionFactory::default();
        if !factory.acquire_platform_adm() {
            return Err(MediaError::DeviceUnavailable);
        }
        let adm = Adm(factory);
        adm.0.set_adm_recording_enabled(false);
        if adm.0.adm_recording_enabled() {
            return Err(MediaError::DeviceOperation);
        }
        adm.0
            .set_adm_playout_enabled(!deafened && mix.effective(false, false) == 100);
        if adm.0.playout_devices() <= 0 {
            return Err(MediaError::DeviceUnavailable);
        }
        let mut cfg = RtcConfiguration::default();
        cfg.ice_servers = ice_servers;
        cfg.ice_transport_type = if snapshot.route() == Route::Relay {
            IceTransportsType::Relay
        } else {
            IceTransportsType::All
        };
        cfg.continual_gathering_policy = ContinualGatheringPolicy::GatherOnce;
        let pc = adm
            .0
            .create_peer_connection(cfg)
            .map_err(|_| MediaError::ConnectionFailed)?;
        // Only the offerer creates a transceiver before SDP negotiation. Creating
        // one independently on the answerer can leave its sender unassociated
        // with the single negotiated audio m-line in Unified Plan.
        if snapshot.initiator()
            && pc
                .add_transceiver_for_media(
                    MediaType::Audio,
                    RtpTransceiverInit {
                        direction: RtpTransceiverDirection::SendRecv,
                        stream_ids: vec!["relayhush-peer".into()],
                        send_encodings: vec![],
                    },
                )
                .is_err()
        {
            pc.close();
            return Err(MediaError::ConnectionFailed);
        }
        let (tx, candidates) = mpsc::channel(128);
        let callback_failed = Arc::new(AtomicBool::new(false));
        let failure = callback_failed.clone();
        let route = snapshot.route();
        pc.on_ice_candidate(Some(Box::new(move |candidate| {
            if candidate.sdp_mline_index() != 0 || candidate.sdp_mid() != "0" {
                failure.store(true, Ordering::Release);
                return;
            }
            match sanitize_candidate(route, &candidate.candidate()) {
                Ok(s) => {
                    if tx.try_send(s).is_err() {
                        failure.store(true, Ordering::Release);
                    }
                }
                _ => failure.store(true, Ordering::Release),
            }
        })));
        Ok(Self {
            participant_mix: mix,
            mix_applied_track: None,
            snapshot,
            pc,
            adm,
            sender: None,
            gate: crate::direct_policy::fresh_voice_gate(deafened),
            device_track: None,
            mic: None,
            phase: Phase::Waiting,
            candidates,
            callback_failed,
            pending: Vec::new(),
            intent: Arc::new(MicIntent::default()),
        })
    }
    pub(crate) fn with_intent(mut self, intent: Arc<MicIntent>) -> Self {
        self.intent = intent;
        self
    }
    pub fn is_authorized(&self, snapshot: Option<&Snapshot>) -> bool {
        snapshot.is_some_and(|s| self.snapshot.still_authorized(s))
    }
    pub fn recipient(&self) -> i64 {
        self.snapshot.peer()
    }
    pub fn lease(&self) -> &str {
        self.snapshot.lease()
    }
    pub fn epoch(&self) -> &str {
        self.snapshot.epoch()
    }
    pub fn connection_state(&self) -> PeerConnectionState {
        self.pc.connection_state()
    }
    pub fn check_authorization(&mut self, snapshot: Option<&Snapshot>) -> Result<(), MediaError> {
        if snapshot.is_none_or(|s| !self.snapshot.still_authorized(s)) {
            self.close();
            return Err(MediaError::ConnectionFailed);
        }
        self.tick()
    }
    pub fn tick(&mut self) -> Result<(), MediaError> {
        if self.phase == Phase::Closed
            || self.intent.stopped()
            || self.callback_failed.load(Ordering::Acquire)
            || matches!(
                self.connection_state(),
                PeerConnectionState::Failed
                    | PeerConnectionState::Disconnected
                    | PeerConnectionState::Closed
            )
        {
            self.close();
            return Err(MediaError::ConnectionFailed);
        }
        if self.connection_state() == PeerConnectionState::Connected
            && !self.gate.can_receive()
            && !self.gate.is_deafened()
        {
            self.gate.connected();
            // Raw peer mode does not have the Room track-subscription lifecycle.
            // Native desktop playout must be running once an authorized RTC connection exists.
            let applied = self.apply_participant_mix()?;
            if cfg!(any(target_os = "windows", target_os = "linux"))
                && (applied || self.participant_mix == crate::ParticipantMix::default())
            {
                self.start_playout()?;
            }
        } else if self.gate.can_receive()
            && self.mix_applied_track.is_none()
            && self.apply_participant_mix()?
            && cfg!(any(target_os = "windows", target_os = "linux"))
        {
            self.start_playout()?;
        }
        Ok(())
    }
    fn apply_participant_mix(&mut self) -> Result<bool, MediaError> {
        let gain = self
            .participant_mix
            .effective(false, !self.gate.can_receive());
        let mut applied = false;
        for receiver in self.pc.receivers() {
            if let Some(MediaStreamTrack::Audio(track)) = receiver.track() {
                if !crate::participant_mix::apply_remote_gain(&track, gain)
                    || !set_track_enabled_checked(&track, gain > 0)
                {
                    let _ = set_track_enabled_checked(&track, false);
                    let _ = self.stop_playout();
                    return Err(MediaError::DeviceOperation);
                }
                self.mix_applied_track = Some(track.id());
                applied = true;
            }
        }
        Ok(applied)
    }
    pub fn set_participant_mix(&mut self, mix: crate::ParticipantMix) -> Result<(), MediaError> {
        let mix = mix.checked();
        if !crate::participant_gain_supported() && !matches!(mix.voice_gain, 0 | 100) {
            return Err(MediaError::DeviceUnavailable);
        }
        self.participant_mix = mix;
        self.mix_applied_track = None;
        self.apply_participant_mix()?
            .then_some(())
            .ok_or(MediaError::NotConnected)
    }
    /// Call once after both endpoints joined. Lower authenticated user ID offers; higher waits.
    pub async fn start(&mut self) -> Result<Option<Signal>, MediaError> {
        self.tick()?;
        if self.phase != Phase::Waiting || !self.snapshot.initiator() {
            return Ok(None);
        }
        let res = tokio::time::timeout(
            Duration::from_secs(8),
            self.pc.create_offer(OfferOptions {
                offer_to_receive_audio: None,
                offer_to_receive_video: None,
                ..Default::default()
            }),
        )
        .await;
        let desc = res
            .ok()
            .and_then(Result::ok)
            .ok_or(MediaError::ConnectionFailed)?;
        let payload = sanitize_sdp(self.snapshot.route(), &desc.to_string())
            .map_err(|_| MediaError::ConnectionFailed)?;
        self.pc
            .set_local_description(desc)
            .await
            .map_err(|_| MediaError::ConnectionFailed)?;
        self.phase = Phase::Offered;
        Ok(Some(Signal {
            kind: "offer",
            payload,
        }))
    }
    /// Poll after the initial offer/answer is posted. The single audio m-line fixes ICE mid/index to 0.
    pub fn drain_candidates(&mut self) -> Result<Vec<Signal>, MediaError> {
        self.tick()?;
        if self.phase == Phase::Waiting {
            return Ok(vec![]);
        }
        let mut out = Vec::new();
        while let Ok(payload) = self.candidates.try_recv() {
            out.push(Signal {
                kind: "candidate",
                payload,
            });
        }
        Ok(out)
    }
    /// Only call with ordered, deduplicated authenticated server events after a current route check.
    pub async fn receive(
        &mut self,
        sender: i64,
        kind: &str,
        payload: &str,
    ) -> Result<Option<Signal>, MediaError> {
        self.tick()?;
        if sender != self.snapshot.peer() {
            return Ok(None);
        }
        if kind == "candidate" {
            let data = sanitize_candidate(self.snapshot.route(), payload)
                .map_err(|_| MediaError::ConnectionFailed)?;
            if self.phase == Phase::Established {
                self.add_candidate(&data).await?;
            } else if self.pending.len() < 128 {
                self.pending.push(data);
            } else {
                self.close();
                return Err(MediaError::ConnectionFailed);
            }
            return Ok(None);
        }
        let ty = match (kind, self.phase, self.snapshot.initiator()) {
            ("offer", Phase::Waiting, false) => SdpType::Offer,
            ("answer", Phase::Offered, true) => SdpType::Answer,
            _ => return Ok(None),
        };
        let text = sanitize_sdp(self.snapshot.route(), payload)
            .map_err(|_| MediaError::ConnectionFailed)?;
        let desc =
            SessionDescription::parse(&text, ty).map_err(|_| MediaError::ConnectionFailed)?;
        self.pc
            .set_remote_description(desc)
            .await
            .map_err(|_| MediaError::ConnectionFailed)?;
        let answer = if ty == SdpType::Offer {
            // libwebrtc 0.5.2 does not expose transceiver.set_direction(). Use
            // the standard addTrack sender-reuse procedure on the one remote-
            // created audio transceiver. Reserve a disabled device track while
            // ADM recording is explicitly false. Pinned AdmProxy::RecordingAdm()
            // is null in this state; Init/StartRecording are no-ops, so preparing
            // the negotiated track cannot start physical/virtual microphone capture.
            // Do not change source type after answer: later explicit unmute reuses it.
            let initial = self.pc.transceivers();
            if initial.len() != 1
                || initial[0].mid().as_deref() != Some("0")
                || initial[0].sender().track().is_some()
            {
                return Err(MediaError::ConnectionFailed);
            }
            if self.adm.0.adm_recording_enabled() {
                return Err(MediaError::MicrophoneBlocked);
            }
            let track = self
                .adm
                .0
                .create_device_audio_track("relayhush-peer-device");
            if !set_track_enabled_checked(&track, false) || self.adm.0.adm_recording_enabled() {
                return Err(MediaError::MicrophoneBlocked);
            }
            let expected_id = track.id();
            self.pc
                .add_track(MediaStreamTrack::Audio(track.clone()), &["relayhush-peer"])
                .map_err(|_| MediaError::ConnectionFailed)?;
            let negotiated = self.pc.transceivers();
            if negotiated.len() != 1
                || negotiated[0].mid().as_deref() != Some("0")
                || negotiated[0].direction() != RtpTransceiverDirection::SendRecv
                || !negotiated[0]
                    .sender()
                    .track()
                    .is_some_and(|track| track.id() == expected_id && !track.enabled())
            {
                return Err(MediaError::ConnectionFailed);
            }
            if self.adm.0.adm_recording_enabled() || track.enabled() {
                return Err(MediaError::MicrophoneBlocked);
            }
            self.device_track = Some(track);
            let desc = self
                .pc
                .create_answer(AnswerOptions::default())
                .await
                .map_err(|_| MediaError::ConnectionFailed)?;
            let payload = sanitize_sdp(self.snapshot.route(), &desc.to_string())
                .map_err(|_| MediaError::ConnectionFailed)?;
            self.pc
                .set_local_description(desc)
                .await
                .map_err(|_| MediaError::ConnectionFailed)?;
            Some(Signal {
                kind: "answer",
                payload,
            })
        } else {
            None
        };
        // Acquire the actual negotiated sender on both sides, never a speculative
        // transceiver. A receive-only or extra m-line is not a duplex DM session.
        let negotiated = self.pc.transceivers();
        if negotiated.len() != 1
            || negotiated[0].mid().as_deref() != Some("0")
            || negotiated[0].current_direction() != Some(RtpTransceiverDirection::SendRecv)
        {
            self.close();
            return Err(MediaError::ConnectionFailed);
        }
        self.sender = Some(negotiated[0].sender());
        self.phase = Phase::Established;
        for data in std::mem::take(&mut self.pending) {
            self.add_candidate(&data).await?;
        }
        Ok(answer)
    }
    async fn add_candidate(&self, data: &str) -> Result<(), MediaError> {
        let c = IceCandidate::parse("0", 0, data).map_err(|_| MediaError::ConnectionFailed)?;
        self.pc
            .add_ice_candidate(c)
            .await
            .map_err(|_| MediaError::ConnectionFailed)
    }
    pub fn set_muted(&mut self, muted: bool) -> Result<(), MediaError> {
        let epoch = self.intent.advance();
        if muted {
            return self.mute();
        }
        self.unmute_with_epoch(epoch)
    }
    pub(crate) fn unmute_with_epoch(&mut self, epoch: u64) -> Result<(), MediaError> {
        if !self.intent.current(epoch) {
            return Err(MediaError::MicrophoneBlocked);
        }
        self.tick()?;
        if self.connection_state() != PeerConnectionState::Connected || !self.gate.request_unmute()
        {
            return Err(MediaError::MicrophoneBlocked);
        }
        if self.mic.is_some() {
            self.mute()?;
            return Err(MediaError::MicrophoneBlocked);
        }
        if self.adm.0.recording_devices() <= 0 {
            self.gate.mute();
            return Err(MediaError::DeviceUnavailable);
        }
        let Some(sender) = self.sender.clone() else {
            self.gate.mute();
            return Err(MediaError::ConnectionFailed);
        };
        if self.adm.0.adm_recording_enabled() {
            let _ = self.mute();
            return Err(MediaError::MicrophoneBlocked);
        }
        let track = if let Some(track) = self.device_track.clone() {
            // The answerer and subsequent explicit unmute operations must keep
            // the same negotiated device track; replacing a native synthetic
            // source with a device source can leave its sender silent.
            if track.enabled()
                || !sender
                    .track()
                    .is_some_and(|attached| attached.id() == track.id())
            {
                let _ = self.mute();
                return Err(MediaError::ConnectionFailed);
            }
            track
        } else {
            // The initiator did not need a prepared track before negotiating.
            // Create and attach it disabled, while ADM capture is still off.
            let track = self
                .adm
                .0
                .create_device_audio_track("relayhush-peer-device");
            if !set_track_enabled_checked(&track, false) || self.adm.0.adm_recording_enabled() {
                let _ = self.mute();
                return Err(MediaError::MicrophoneBlocked);
            }
            if sender
                .set_track(Some(MediaStreamTrack::Audio(track.clone())))
                .is_err()
            {
                self.gate.mute();
                return Err(MediaError::DeviceOperation);
            }
            self.device_track = Some(track.clone());
            track
        };
        if !self.intent.register(epoch, track.clone()) {
            self.gate.mute();
            return Err(MediaError::MicrophoneBlocked);
        }
        self.adm.0.set_adm_recording_enabled(true);
        self.mic = Some(track.clone());
        if !self.adm.0.adm_recording_enabled()
            || (!self.adm.0.recording_is_initialized() && !self.adm.0.init_recording())
            || !self.adm.0.start_recording()
        {
            let _ = self.mute();
            return Err(MediaError::DeviceOperation);
        }
        if self.connection_state() != PeerConnectionState::Connected || !self.intent.activate(epoch)
        {
            let _ = self.mute();
            return Err(MediaError::MicrophoneBlocked);
        }
        Ok(())
    }
    fn mute(&mut self) -> Result<(), MediaError> {
        self.intent.advance();
        self.intent.silence_if_stale();
        self.gate.mute();
        // The pinned libwebrtc 0.5.2 binding passes a null SharedPtr for None;
        // webrtc-sys 0.4.2 RtpSender::set_track dereferences that pointer. Never
        // detach via set_track(None). Keep the negotiated track disabled, even
        // if no active mic permit exists, and stop/disable native capture independently.
        // Subsequent explicit unmute reuses the same track and must start ADM anew.
        self.mic = None;
        let disabled = self
            .device_track
            .as_ref()
            .is_none_or(|t| set_track_enabled_checked(t, false));
        let stop = !self.adm.0.recording_is_initialized() || self.adm.0.stop_recording();
        self.adm.0.set_adm_recording_enabled(false);
        if stop && disabled && !self.adm.0.adm_recording_enabled() {
            Ok(())
        } else {
            Err(MediaError::DeviceOperation)
        }
    }
    pub fn recording_devices(&self) -> Vec<crate::AudioDevice> {
        let count = self.adm.0.recording_devices().max(0) as u16;
        (0..count)
            .filter_map(|i| {
                let id = self.adm.0.recording_device_guid(i);
                if id.is_empty() {
                    return None;
                }
                Some(crate::AudioDevice {
                    id,
                    name: self.adm.0.recording_device_name(i),
                })
            })
            .collect()
    }
    /// A physical input switch always leaves the microphone entirely disabled.
    pub fn select_recording_device(&mut self, id: &str) -> Result<(), MediaError> {
        self.mute()?;
        if !self.recording_devices().iter().any(|d| d.id == id) {
            return Err(MediaError::DeviceUnavailable);
        }
        if !self.adm.0.set_recording_device_by_guid(id) {
            return Err(MediaError::DeviceOperation);
        }
        Ok(())
    }
    pub fn playout_devices(&self) -> Vec<crate::AudioDevice> {
        let count = self.adm.0.playout_devices().max(0) as u16;
        (0..count)
            .filter_map(|i| {
                let id = self.adm.0.playout_device_guid(i);
                (!id.is_empty()).then(|| crate::AudioDevice {
                    id,
                    name: self.adm.0.playout_device_name(i),
                })
            })
            .collect()
    }
    fn stop_playout(&self) -> Result<(), MediaError> {
        let stopped = self.adm.0.stop_playout();
        self.adm.0.set_adm_playout_enabled(false);
        stopped.then_some(()).ok_or(MediaError::DeviceOperation)
    }
    fn start_playout(&self) -> Result<(), MediaError> {
        self.adm.0.set_adm_playout_enabled(true);
        if (!self.adm.0.playout_is_initialized() && !self.adm.0.init_playout())
            || !self.adm.0.start_playout()
        {
            let _ = self.stop_playout();
            return Err(MediaError::DeviceOperation);
        }
        Ok(())
    }
    /// Hot-switch only the explicitly selected output. Never change microphone intent;
    /// while deafened, leave all playout stopped after selection.
    pub fn select_playout_device(&self, id: &str) -> Result<(), MediaError> {
        if !self.playout_devices().iter().any(|d| d.id == id) {
            return Err(MediaError::DeviceUnavailable);
        }
        let was_initialized = self.adm.0.playout_is_initialized();
        self.stop_playout()?;
        if !self.adm.0.set_playout_device_by_guid(id) {
            return Err(MediaError::DeviceOperation);
        }
        if !self.gate.is_deafened() {
            if was_initialized
                || (cfg!(any(target_os = "windows", target_os = "linux"))
                    && self.connection_state() == PeerConnectionState::Connected)
            {
                self.start_playout()?;
            } else {
                self.adm.0.set_adm_playout_enabled(true);
            }
        }
        Ok(())
    }
    pub fn is_muted(&self) -> bool {
        !self.gate.can_transmit() || self.mic.as_ref().is_none_or(|t| !t.enabled())
    }
    pub fn set_deafened(&mut self, deafened: bool) -> Result<(), MediaError> {
        self.tick()?;
        self.gate.set_deafened(deafened);
        self.mix_applied_track = None;
        if deafened {
            let silence = self.mute();
            let playout = self.stop_playout();
            let gain = self.apply_participant_mix();
            silence.and(playout)?;
            gain?;
        } else {
            let applied = self.apply_participant_mix()?;
            if cfg!(any(target_os = "windows", target_os = "linux"))
                && self.connection_state() == PeerConnectionState::Connected
                && (applied || self.participant_mix == crate::ParticipantMix::default())
            {
                self.start_playout()?;
            } else if self.participant_mix == crate::ParticipantMix::default() {
                self.adm.0.set_adm_playout_enabled(true);
            }
        }
        Ok(())
    }
    pub fn close(&mut self) {
        if self.phase == Phase::Closed {
            return;
        }
        self.gate.disconnected();
        let _ = self.mute();
        self.adm.0.set_adm_playout_enabled(false);
        let _ = self.adm.0.stop_playout();
        self.pc.on_ice_candidate(None);
        self.pc.close();
        self.pending.clear();
        self.candidates.close();
        self.phase = Phase::Closed;
    }
}
impl Drop for PeerSession {
    fn drop(&mut self) {
        self.close()
    }
}

#[cfg(test)]
mod track_state_tests {
    use super::*;
    use livekit::webrtc::audio_source::{AudioSourceOptions, native::NativeAudioSource};

    #[tokio::test]
    async fn repeated_native_track_disable_verifies_state_not_change_return() {
        // No physical/default audio device: isolated un-fed synthetic native source.
        let factory = PeerConnectionFactory::default();
        let track = factory.create_audio_track(
            "relayhush-state-test",
            NativeAudioSource::new(AudioSourceOptions::default(), 48_000, 1, 20),
        );
        assert!(set_track_enabled_checked(&track, false));
        assert!(!track.enabled());
        // Upstream returns false because already disabled. Desired safety state is still true.
        assert!(!track.set_enabled(false));
        assert!(set_track_enabled_checked(&track, false));
        assert!(!track.enabled());
    }
}
