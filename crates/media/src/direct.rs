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
        {
            track.set_enabled(false);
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
                .is_some_and(|(e, t)| *e == epoch && t.set_enabled(true))
    }
}

pub struct PeerSession {
    snapshot: Snapshot,
    pc: PeerConnection,
    adm: Adm,
    sender: RtpSender,
    gate: VoiceGate,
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
        adm.0.set_adm_playout_enabled(!deafened);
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
        let t = match pc.add_transceiver_for_media(
            MediaType::Audio,
            RtpTransceiverInit {
                direction: RtpTransceiverDirection::SendRecv,
                stream_ids: vec!["relayhush-peer".into()],
                send_encodings: vec![],
            },
        ) {
            Ok(t) => t,
            Err(_) => {
                pc.close();
                return Err(MediaError::ConnectionFailed);
            }
        };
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
            snapshot,
            pc,
            adm,
            sender: t.sender(),
            gate: crate::direct_policy::fresh_voice_gate(deafened),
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
    // Diagnostic-only branch: fixed synthetic-lab RTC categories, not production telemetry.
    pub(crate) async fn lab_audio_stats(&self) {
        use livekit::webrtc::stats::RtcStats;
        let Ok(report) = self.pc.get_stats().await else {
            return;
        };
        let mut sent = 0u64;
        let mut received = 0u64;
        let mut source_level = false;
        for stat in report {
            match stat {
                RtcStats::OutboundRtp(r) if r.stream.kind == "audio" => {
                    sent = sent.saturating_add(r.sent.packets_sent)
                }
                RtcStats::InboundRtp(r) if r.stream.kind == "audio" => {
                    received = received.saturating_add(r.received.packets_received)
                }
                RtcStats::MediaSource(r) if r.source.kind == "audio" => {
                    source_level |= r.audio.audio_level > 0.001
                }
                _ => {}
            }
        }
        eprintln!("DM_LAB_RTP_SENT={sent};RECEIVED={received};SOURCE_LEVEL={source_level}");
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
        }
        Ok(())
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
        let track = self.adm.0.create_device_audio_track("relayhush-mic");
        track.set_enabled(false);
        if !self.intent.register(epoch, track.clone()) {
            self.gate.mute();
            return Err(MediaError::MicrophoneBlocked);
        }
        self.adm.0.set_adm_recording_enabled(true);
        self.mic = Some(track.clone());
        if self
            .sender
            .set_track(Some(MediaStreamTrack::Audio(track.clone())))
            .is_err()
            || !self.adm.0.recording_is_initialized() && !self.adm.0.init_recording()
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
        // detach via set_track(None). The sender may retain only a disabled old
        // track until explicit unmute replaces it with a new disabled track.
        // Stop/disable the native capture independently, even if disabling that
        // track reports failure; the caller will close on any failed safeguard.
        let disabled = self.mic.take().is_none_or(|t| t.set_enabled(false));
        let stop = !self.adm.0.recording_is_initialized() || self.adm.0.stop_recording();
        self.adm.0.set_adm_recording_enabled(false);
        if stop && disabled {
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
    pub fn is_muted(&self) -> bool {
        !self.gate.can_transmit() || self.mic.as_ref().is_none_or(|t| !t.enabled())
    }
    pub fn set_deafened(&mut self, deafened: bool) -> Result<(), MediaError> {
        self.tick()?;
        self.gate.set_deafened(deafened);
        self.adm.0.set_adm_playout_enabled(!deafened);
        if deafened {
            self.mute()?;
            if self.adm.0.playout_is_initialized() && !self.adm.0.stop_playout() {
                return Err(MediaError::DeviceOperation);
            }
        }
        for receiver in self.pc.receivers() {
            if let Some(track) = receiver.track() {
                track.set_enabled(!deafened);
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
