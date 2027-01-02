//! Native WebRTC ADM for LiveKit SFU calls. No audio is simulated.
use crate::{
    AppAudioIntent, AppAudioListenPermit, AppAudioListenStop, AppAudioPermit, IntentSignal,
    MediaError, OutputIntent, OutputSignal, ScreenEncoder, ScreenGeometry, ScreenIntent,
    ScreenPermit, ScreenPlan, ScreenProfile, UnmutePermit, VoiceGate, validate_credentials,
};
use crate::{ParticipantMix, validate_app_audio_pcm};
use futures_util::{FutureExt, StreamExt};
use livekit::{
    prelude::*,
    webrtc::{
        audio_frame::AudioFrame,
        audio_source::native::NativeAudioSource,
        native::yuv_helper::{argb_to_i420, i420_to_argb},
        rtp_sender::VideoEncoderBackend,
        video_frame::{I420Buffer, VideoFrame, VideoRotation},
        video_source::{RtcVideoSource, VideoResolution, native::NativeVideoSource},
        video_stream::native::{NativeVideoStream, NativeVideoStreamOptions},
    },
};
use std::sync::{
    Arc, Mutex, Weak,
    atomic::{AtomicBool, Ordering},
};
use std::time::{Duration, Instant};
use tokio::task::JoinHandle;

// PlatformAudio manages the process-global native ADM. Restrict Relayhush to one session.
static ACTIVE: AtomicBool = AtomicBool::new(false);
pub(crate) struct Lease;
impl Lease {
    pub(crate) fn acquire() -> Result<Self, MediaError> {
        ACTIVE
            .compare_exchange(false, true, Ordering::AcqRel, Ordering::Acquire)
            .map(|_| Self)
            .map_err(|_| MediaError::Busy)
    }
}
impl Drop for Lease {
    fn drop(&mut self) {
        ACTIVE.store(false, Ordering::Release);
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AudioDevice {
    pub id: String,
    pub name: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct LocalVoiceState {
    pub muted: bool,
    pub deafened: bool,
    pub awaiting_hearing: bool,
}

struct GuardGeneration(u64);
impl Default for GuardGeneration {
    fn default() -> Self {
        Self(crate::INTENT_EPOCH.fetch_add(1, Ordering::Relaxed))
    }
}
#[derive(Default)]
struct Signals {
    generation: GuardGeneration,
    microphone: IntentSignal,
    screen: IntentSignal,
    viewing: IntentSignal,
    app_audio: IntentSignal,
    receiving_app_audio: IntentSignal,
    output: OutputSignal,
    revoked: AtomicBool,
}
impl Signals {
    fn accepts_mic(&self, permit: UnmutePermit) -> bool {
        !self.output.blocked() && self.microphone.accepts(permit.0)
    }
    fn cancel_all(&self) {
        self.revoked.store(true, Ordering::SeqCst);
        self.microphone.cancel();
        self.screen.cancel();
        self.viewing.cancel();
        self.app_audio.cancel();
        self.receiving_app_audio.cancel();
    }
    fn revoked(&self) -> bool {
        self.revoked.load(Ordering::SeqCst)
    }
}
#[derive(Clone, PartialEq, Eq)]
struct ScreenSource {
    identity: ParticipantIdentity,
    participant_sid: ParticipantSid,
    track_sid: TrackSid,
}
impl ScreenSource {
    fn matches_participant(&self, identity: &ParticipantIdentity, sid: &ParticipantSid) -> bool {
        &self.identity == identity && &self.participant_sid == sid
    }
}
#[cfg(test)]
#[test]
fn same_account_rejoin_is_not_the_same_screen_source() {
    let source = ScreenSource {
        identity: ParticipantIdentity::from("synthetic-account".to_owned()),
        participant_sid: "PA_first".to_owned().try_into().unwrap(),
        track_sid: "TR_first".to_owned().try_into().unwrap(),
    };
    let mut replacement = source.clone();
    replacement.participant_sid = "PA_second".to_owned().try_into().unwrap();
    assert!(source != replacement);
    assert!(!source.matches_participant(&replacement.identity, &replacement.participant_sid));
    assert!(replacement.matches_participant(&replacement.identity, &replacement.participant_sid));
    replacement.participant_sid = source.participant_sid.clone();
    replacement.track_sid = "TR_second".to_owned().try_into().unwrap();
    assert!(source != replacement);
}
struct SelectedScreen {
    source: ScreenSource,
    permit: ScreenPermit,
    // A native subscription event must not undo the bounded recovery quiet period.
    repair_detached: bool,
}
#[derive(Default)]
struct State {
    signals: Arc<Signals>,
    gate: VoiceGate,
    awaiting_hearing: Option<OutputIntent>,
    track: Option<LocalAudioTrack>,
    diagnostic_mic: Option<(UnmutePermit, NativeAudioSource, Arc<AtomicBool>)>,
    screen: Option<ScreenState>,
    screen_intent: ScreenIntent,
    app_audio: Option<AppAudioState>,
    app_audio_intent: AppAudioIntent,
    listening_app_audio: Option<(TrackSid, AppAudioListenPermit)>,
    receiving_screen: Option<SelectedScreen>,
    last_screen_release: Option<(ScreenSource, Instant)>,
    participant_mix: std::collections::HashMap<ParticipantIdentity, ParticipantMix>,
    // Only IDs already admitted to the bounded preference map can enter this set.
    unapplied_mix: std::collections::HashSet<ParticipantIdentity>,
}
struct ScreenState {
    permit: ScreenPermit,
    geometry: ScreenGeometry,
    source: NativeVideoSource,
    track: LocalVideoTrack,
    started: Instant,
    last: Option<Instant>,
    active: bool,
}
struct AppAudioState {
    permit: AppAudioPermit,
    source: NativeAudioSource,
    track: LocalAudioTrack,
    active: bool,
    in_flight: Arc<AtomicBool>,
}
struct PcmFlight(Arc<AtomicBool>);
impl Drop for PcmFlight {
    fn drop(&mut self) {
        self.0.store(false, Ordering::Release);
    }
}
impl State {
    fn mic_muted(&self) -> bool {
        self.signals.revoked()
            || !self.gate.can_transmit()
            || !self
                .track
                .as_ref()
                .is_some_and(|t| t.is_enabled() && !t.is_muted())
    }
    fn stop_app_audio(&mut self) {
        self.revoke_app_audio();
        // Fixed external frames have no SDK queue to drain.
    }
    fn revoke_app_audio(&mut self) {
        self.signals.app_audio.cancel();
        self.app_audio_intent.stop();
        self.disable_app_audio();
    }
    fn retire_app_audio(&mut self, permit: AppAudioPermit) {
        self.signals.app_audio.cancel_if_current(permit.0);
        self.app_audio_intent.stop_if_current(permit);
        if self.app_audio.as_ref().is_some_and(|a| a.permit == permit) {
            self.disable_app_audio();
        }
    }
    fn disable_app_audio(&mut self) {
        if let Some(app_audio) = &mut self.app_audio {
            app_audio.active = false;
            app_audio.track.mute();
            app_audio.track.disable();
        }
    }
    fn stop_screen(&mut self) {
        self.signals.screen.cancel();
        self.screen_intent.stop();
        self.disable_screen();
    }
    fn disable_screen(&mut self) {
        if let Some(screen) = &mut self.screen {
            screen.active = false;
            screen.track.mute();
            screen.track.disable();
        }
    }
    fn disable_mic(&mut self) {
        self.gate.force_silent();
        if let Some(track) = &self.track {
            track.mute();
            track.disable();
        }
        // A diagnostic fixed-frame source also has no asynchronous SDK queue.
        self.diagnostic_mic.take();
    }
    fn silence(&mut self, audio: Option<&PlatformAudio>) -> Result<(), MediaError> {
        self.disable_mic();
        Self::stop_recording(audio)
    }
    fn stop_recording(audio: Option<&PlatformAudio>) -> Result<(), MediaError> {
        if let Some(audio) = audio
            && audio.is_recording_initialized()
        {
            audio
                .stop_recording()
                .map_err(|_| MediaError::DeviceOperation)?;
        }
        Ok(())
    }
}

// On the pinned SDK set_subscribed(true) always sends a new SFU request. A
// local fader edit or notification for an attached, wanted track is not a join.
use crate::participant_mix::needs_positive_subscription;

fn ensure_positive_subscription(publication: &RemoteTrackPublication) {
    if needs_positive_subscription(publication.is_desired(), publication.is_subscribed()) {
        publication.set_subscribed(true);
    }
}

fn mix_edits_source(
    old: ParticipantMix,
    new: ParticipantMix,
    kind: TrackKind,
    source: TrackSource,
    retry: bool,
) -> bool {
    let stream = match (kind, source) {
        (TrackKind::Audio, TrackSource::Microphone) => false,
        (TrackKind::Audio, TrackSource::ScreenshareAudio) => true,
        _ => return false,
    };
    retry || old.changed_lane(new, stream)
}

// Account-local mix persists across a new authenticated SFU lease identity.
// Unknown diagnostic identities retain their exact prior meaning.
fn mix_key(identity: &ParticipantIdentity) -> ParticipantIdentity {
    relayhush_core::sfu_member_identity(identity.as_str()).map_or_else(
        || identity.clone(),
        |(id, _)| ParticipantIdentity::from(format!("user-{id}")),
    )
}
#[cfg(test)]
#[test]
fn same_member_new_lease_preserves_local_mix_key() {
    let a = ParticipantIdentity::from("user-42.0123456789abcdef0123456789abcdef".to_owned());
    let b = ParticipantIdentity::from("user-42.dddddddddddddddddddddddddddddddd".to_owned());
    assert_eq!(mix_key(&a), mix_key(&b));
    assert_eq!(mix_key(&a).as_str(), "user-42");
    assert_ne!(
        mix_key(&a),
        mix_key(&ParticipantIdentity::from("user-43".to_owned()))
    );
}

fn apply_subscription(
    publication: &RemoteTrackPublication,
    identity: &ParticipantIdentity,
    state: &State,
) -> bool {
    apply_subscription_for(publication, identity, None, state, None)
}

fn apply_subscription_for(
    publication: &RemoteTrackPublication,
    identity: &ParticipantIdentity,
    participant_sid: Option<&ParticipantSid>,
    state: &State,
    hearing_resume: Option<OutputIntent>,
) -> bool {
    let mix = state
        .participant_mix
        .get(&mix_key(identity))
        .copied()
        .unwrap_or_default();
    let audio_kind = match (publication.kind(), publication.source()) {
        (TrackKind::Audio, TrackSource::Microphone) => Some(false),
        (TrackKind::Audio, TrackSource::ScreenshareAudio) => Some(true),
        _ => None,
    };
    if let Some(stream) = audio_kind {
        let gain = mix.effective(stream, !state.gate.can_receive() || state.signals.revoked());
        let selected = || {
            !state.signals.output.blocked()
                && (!stream
                    || state
                        .listening_app_audio
                        .as_ref()
                        .is_some_and(|(sid, permit)| {
                            sid == &publication.sid()
                                && state.signals.receiving_app_audio.accepts(permit.0)
                        }))
        };
        if gain == 0 || !selected() {
            if let Some(RemoteTrack::Audio(track)) = publication.track() {
                track.disable();
                let _ = crate::participant_mix::apply_remote_gain(&track.rtc_track(), 0);
            }
            publication.set_enabled(false);
            publication.set_subscribed(false);
            return true;
        }
        if let Some(RemoteTrack::Audio(track)) = publication.track() {
            // Apply bounded receiver-local gain before enabling an attached remote track.
            if !crate::participant_mix::apply_remote_gain(&track.rtc_track(), gain) {
                track.disable();
                publication.set_enabled(false);
                return false;
            }
            if selected() && !state.signals.revoked() {
                ensure_positive_subscription(publication);
                if selected() && !state.signals.revoked() {
                    publication.set_enabled(true);
                    track.enable();
                }
            }
            // Cancel during native dispatch cannot leave the old receiver audible.
            if !selected() || state.signals.revoked() {
                track.disable();
                let _ = crate::participant_mix::apply_remote_gain(&track.rtc_track(), 0);
                publication.set_enabled(false);
                publication.set_subscribed(false);
            }
        } else if selected() && !state.signals.revoked() {
            // Deafen turned BOTH desired subscription and SFU forwarding off. A
            // fresh subscribe does not reset that forwarding bit in this SDK.
            // Full-volume microphone only: a concurrent attachment is already
            // allowed to play at its native gain. All attenuated and stream
            // lanes still wait for the real track so their gain/permit is applied first.
            let eligible =
                hearing_resume.is_some() && publication.is_allowed() && !publication.is_muted();
            ensure_positive_subscription(publication);
            if selected()
                && !state.signals.revoked()
                && state.signals.output.prime_detached_mic(
                    hearing_resume,
                    gain,
                    !stream,
                    eligible && publication.is_allowed() && !publication.is_muted(),
                )
            {
                publication.set_enabled(true);
            }
            if !selected() || state.signals.revoked() {
                // A new stop can arrive while the SDK attaches. Close the local
                // track and forwarding as well as removing the old subscription.
                return disable_audio_receiver(publication).is_ok();
            }
        }
        return true;
    }
    // Video remains independent of the two audio lanes and global deafen.
    let receive = || {
        !state.signals.revoked()
            && publication.kind() == TrackKind::Video
            && publication.source() == TrackSource::Screenshare
            && state.receiving_screen.as_ref().is_some_and(|selected| {
                !selected.repair_detached
                    && selected.source.track_sid == publication.sid()
                    && participant_sid
                        .is_some_and(|sid| selected.source.matches_participant(identity, sid))
                    && state.signals.viewing.accepts(selected.permit.0)
            })
    };
    if receive() {
        ensure_positive_subscription(publication);
        if receive() {
            publication.set_enabled(true);
        }
        if !receive() {
            disable_screen_receiver(publication);
        }
    } else {
        disable_screen_receiver(publication);
    }
    true
}

fn disable_screen_receiver(publication: &RemoteTrackPublication) {
    publication.set_enabled(false);
    publication.set_subscribed(false);
}
/// Local receiver-only cleanup. The SDK's `set_subscribed(false)` removes the
/// local track synchronously and requests remote forwarding cancellation; the
/// receipt proves local disable/undesired subscription, not a server ACK.
fn disable_selected_app_audio(room: &Room, sid: &TrackSid) -> Result<(), MediaError> {
    for participant in room.remote_participants().into_values() {
        for publication in participant.track_publications().into_values() {
            if publication.sid() != *sid
                || publication.kind() != TrackKind::Audio
                || publication.source() != TrackSource::ScreenshareAudio
            {
                continue;
            }
            return disable_audio_receiver(&publication);
        }
    }
    // Already-unpublished source has no receiver to disable.
    Ok(())
}
/// Disable only audio owned by this receiving session; never mute the OS,
/// local control cues, another listener, captured application, or video.
fn disable_audio_receiver(publication: &RemoteTrackPublication) -> Result<(), MediaError> {
    let track = match publication.track() {
        Some(RemoteTrack::Audio(track)) => Some(track),
        _ => None,
    };
    if let Some(track) = &track {
        track.disable();
        let _ = crate::participant_mix::apply_remote_gain(&track.rtc_track(), 0);
    }
    publication.set_enabled(false);
    publication.set_subscribed(false);
    (!publication.is_desired()
        && !publication.is_enabled()
        && track.as_ref().is_none_or(|t| !t.is_enabled()))
    .then_some(())
    .ok_or(MediaError::DeviceOperation)
}
fn disable_all_audio_receivers(room: &Room) -> Result<(), MediaError> {
    // Visit every receiver even if a single SDK postcondition fails.
    let mut result = Ok(());
    for peer in room.remote_participants().into_values() {
        for p in peer
            .track_publications()
            .into_values()
            .filter(|p| p.kind() == TrackKind::Audio)
        {
            let stopped = disable_audio_receiver(&p);
            if stopped.is_err() {
                result = stopped;
            }
        }
    }
    result
}
/// A read-only native attachment hint for an explicit group hearing resume. Never
/// subscribes, changes volume, opens capture or claims audio reached the user's ears.
fn update_hearing_hint(room: &Room, state: &mut State) {
    let Some(edge) = state.awaiting_hearing else {
        return;
    };
    if state.signals.revoked()
        || !state.gate.can_receive()
        || !state.signals.output.is_current_resume(edge)
        || !room.remote_participants().into_iter().any(|(identity, p)| {
            let gain = state
                .participant_mix
                .get(&mix_key(&identity))
                .copied()
                .unwrap_or_default()
                .effective(false, false);
            p.track_publications().into_values().any(|item| {
                item.kind() == TrackKind::Audio
                    && item.source() == TrackSource::Microphone
                    && crate::waiting_for_mic(
                        gain,
                        item.is_desired(),
                        item.is_allowed(),
                        item.is_muted(),
                        item.is_subscribed(),
                    )
            })
        })
    {
        state.awaiting_hearing = None;
    }
}
fn sync_subscriptions(room: &Room, state: &State) {
    sync_subscriptions_for(room, state, None);
}
fn sync_subscriptions_for(room: &Room, state: &State, hearing_resume: Option<OutputIntent>) {
    for (identity, participant) in room.remote_participants() {
        for publication in participant.track_publications().values() {
            let _ = apply_subscription_for(
                publication,
                &identity,
                Some(&participant.sid()),
                state,
                hearing_resume,
            );
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct AudioProcessingCapabilities {
    pub hardware_aec: bool,
    pub hardware_ns: bool,
    pub hardware_agc: bool,
}
/// One explicitly selected screen and its bounded SDK queue (one latest frame).
pub struct ScreenReceiver {
    stream: NativeVideoStream,
    selection: ScreenSelection,
    track_id: String,
}
struct ScreenSelection {
    state: Weak<Mutex<State>>,
    room: Weak<Room>,
    source: ScreenSource,
    participant: RemoteParticipant,
    publication: RemoteTrackPublication,
    permit: ScreenPermit,
}
#[derive(Debug)]
pub struct DecodedScreenFrame {
    pub width: u32,
    pub height: u32,
    pub bgra: Vec<u8>,
}
impl DecodedScreenFrame {
    pub fn into_rgba(mut self) -> Vec<u8> {
        for offset in (0..self.bgra.len().saturating_sub(3)).step_by(4) {
            self.bgra.swap(offset, offset + 2);
        }
        self.bgra
    }
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RemoteScreen {
    pub track_sid: String,
    pub participant: String,
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RemoteAppAudio {
    pub track_sid: String,
    pub participant: String,
}
impl ScreenSelection {
    fn matches_state(&self, state: &State) -> bool {
        !state.signals.revoked()
            && state.signals.viewing.accepts(self.permit.0)
            && state.receiving_screen.as_ref().is_some_and(|selected| {
                selected.source == self.source && selected.permit == self.permit
            })
    }
    /// A SID alone is not consent. Resolve the current publication under the
    /// exact session/participant and verify type and source on every wait or
    /// native transition. A disappeared source cannot be silently reselected.
    fn resolve_publication(&self) -> Option<RemoteTrackPublication> {
        // The exact selected participant handle is retained, not a room-wide
        // HashMap clone per decoded frame. Disconnect/unpublish events revoke
        // this source; a new lease with the same account identity is distinct.
        if !self
            .source
            .matches_participant(&self.participant.identity(), &self.participant.sid())
        {
            return None;
        }
        self.participant
            .get_track_publication(&self.source.track_sid)
            .filter(|p| {
                p.kind() == TrackKind::Video
                    && p.source() == TrackSource::Screenshare
                    && p.sid() == self.source.track_sid
            })
    }
    fn room_has_exact_participant(&self) -> bool {
        self.room.upgrade().is_some_and(|room| {
            room.remote_participants()
                .get(&self.source.identity)
                .is_some_and(|p| self.source.matches_participant(&p.identity(), &p.sid()))
        })
    }
    fn current(&self) -> bool {
        self.state.upgrade().is_some_and(|state| {
            let state = state.lock().unwrap_or_else(|e| e.into_inner());
            self.matches_state(&state)
                && self.resolve_publication().is_some()
                && self.matches_state(&state)
        })
    }
    fn attached_track(&self) -> Option<RemoteVideoTrack> {
        let state = self.state.upgrade()?;
        let state = state.lock().unwrap_or_else(|e| e.into_inner());
        if !self.matches_state(&state) {
            return None;
        }
        let publication = self.resolve_publication()?;
        if !publication.is_desired() {
            return None;
        }
        if state.receiving_screen.as_ref()?.repair_detached {
            return None;
        }
        match publication.track() {
            Some(RemoteTrack::Video(track))
                if self.matches_state(&state) && publication.is_desired() && track.is_enabled() =>
            {
                Some(track)
            }
            _ => None,
        }
    }
    fn live_track_is(&self, id: &str) -> bool {
        self.attached_track()
            .is_some_and(|track| track.rtc_track().id() == id)
    }
    fn repair(&self, action: crate::screen_wait::RepairAction) -> Result<bool, MediaError> {
        use crate::screen_wait::RepairAction;
        let state = self.state.upgrade().ok_or(MediaError::ScreenUnavailable)?;
        let mut state = state.lock().unwrap_or_else(|e| e.into_inner());
        if !self.matches_state(&state) || !self.room_has_exact_participant() {
            return Err(MediaError::ScreenUnavailable);
        }
        let publication = self
            .resolve_publication()
            .ok_or(MediaError::ScreenUnavailable)?;
        if !self.matches_state(&state) {
            return Err(MediaError::ScreenUnavailable);
        }
        if action != RepairAction::Resume
            && publication.is_desired()
            && let Some(RemoteTrack::Video(track)) = publication.track()
        {
            // A real attachment won the race. Never detach or resubscribe it.
            // It can still carry the previous forwarding bit locally.
            if !track.is_enabled() && self.matches_state(&state) {
                publication.set_enabled(true);
            }
            if !self.matches_state(&state)
                || !self.room_has_exact_participant()
                || self.resolve_publication().is_none()
            {
                disable_screen_receiver(&publication);
                return Err(MediaError::ScreenUnavailable);
            }
            return Ok(false);
        }
        if action == RepairAction::Detach {
            if let Some(selected) = state.receiving_screen.as_mut() {
                selected.repair_detached = true;
            }
            disable_screen_receiver(&publication);
        } else {
            if action == RepairAction::Resume
                && let Some(selected) = state.receiving_screen.as_mut()
            {
                selected.repair_detached = false;
            }
            // Deliberately reassert the single desired subscription: 0.15's
            // local desired bit does not acknowledge the asynchronous signal.
            publication.set_subscribed(true);
            if self.matches_state(&state) {
                publication.set_enabled(true);
            }
        }
        if !self.matches_state(&state)
            || !self.room_has_exact_participant()
            || self.resolve_publication().is_none()
        {
            disable_screen_receiver(&publication);
            return Err(MediaError::ScreenUnavailable);
        }
        Ok(true)
    }
}
impl ScreenReceiver {
    pub async fn latest_remote_screen_frame(
        &mut self,
    ) -> Result<Option<DecodedScreenFrame>, MediaError> {
        self.next_frame().await
    }
    pub async fn next_frame(&mut self) -> Result<Option<DecodedScreenFrame>, MediaError> {
        if !self.selection.live_track_is(&self.track_id) {
            return Ok(None);
        }
        let frame = match tokio::time::timeout(Duration::from_secs(2), self.stream.next()).await {
            Ok(Some(frame)) => frame,
            Ok(None) => return Ok(None),
            Err(_) => return Err(MediaError::ScreenUnavailable),
        };
        if !self.selection.live_track_is(&self.track_id) {
            return Ok(None);
        }
        let width = frame.buffer.width();
        let height = frame.buffer.height();
        ScreenGeometry::new(width, height, 1)?;
        let buffer = frame
            .buffer
            .as_i420()
            .ok_or(MediaError::ScreenUnavailable)?;
        let (sy, su, sv) = buffer.strides();
        let (y, u, v) = buffer.data();
        let mut bgra = vec![0; width as usize * height as usize * 4];
        // libyuv ARGB corresponds to little-endian BGRA bytes.
        i420_to_argb(
            y,
            sy,
            u,
            su,
            v,
            sv,
            &mut bgra,
            width * 4,
            width as i32,
            height as i32,
        );
        if !self.selection.live_track_is(&self.track_id) {
            return Ok(None);
        }
        Ok(Some(DecodedScreenFrame {
            width,
            height,
            bgra,
        }))
    }
}
impl Drop for ScreenReceiver {
    fn drop(&mut self) {
        self.stream.close();
    }
}
impl Drop for ScreenSelection {
    fn drop(&mut self) {
        if let Some(state) = self.state.upgrade() {
            let mut state = state.lock().unwrap_or_else(|e| e.into_inner());
            if state.receiving_screen.as_ref().is_some_and(|selected| {
                selected.source == self.source && selected.permit == self.permit
            }) {
                // A replacement may already have published a fresh view permit.
                // Dropping this old subscription must not revoke the new one.
                state.signals.viewing.cancel_if_current(self.permit.0);
                state.receiving_screen = None;
                state.last_screen_release = Some((self.source.clone(), Instant::now()));
                // Release the exact current publication if it still exists,
                // otherwise discard the retired object's local subscription.
                let publication = self
                    .resolve_publication()
                    .unwrap_or_else(|| self.publication.clone());
                disable_screen_receiver(&publication);
            }
        }
    }
}

/// Cloneable guard for fail-closed intent cancellation on the UI/controller side.
/// It does not own the audio session. `silence` may briefly call native device APIs;
/// invoke on a real-time-independent control thread, not in the rendering callback.
#[derive(Clone)]
pub struct MuteHandle {
    state: Weak<Mutex<State>>,
    audio: Option<Weak<PlatformAudio>>,
    room: Weak<Room>,
    signals: Arc<Signals>,
    runtime: tokio::runtime::Handle,
}
impl MuteHandle {
    pub fn output_intent(&self, deafened: bool) -> Result<OutputIntent, MediaError> {
        if self.signals.revoked() {
            return Err(MediaError::NotConnected);
        }
        let intent = self.signals.output.intent(deafened);
        if deafened {
            self.signals.microphone.cancel();
        }
        Ok(intent)
    }
    /// No async command queue or HTTP operation required to silence local
    /// playout and the microphone. Only this guard's audio session is touched.
    /// A delayed cleanup from before an explicit resume is a harmless no-op.
    pub fn silence_output_now(&self, intent: OutputIntent) -> Result<(), MediaError> {
        if !intent.deafened {
            return Err(MediaError::PlaybackIntentSuperseded);
        }
        let _runtime = self.runtime.enter();
        let (Some(state), Some(room)) = (self.state.upgrade(), self.room.upgrade()) else {
            return Ok(());
        };
        // Isolated diagnostics intentionally have no physical endpoint. The
        // receiver and microphone track must still close synchronously.
        let audio = self.audio.as_ref().and_then(Weak::upgrade);
        let mut state = state.lock().unwrap_or_else(|e| e.into_inner());
        if !self.signals.output.apply(intent) {
            return Ok(());
        }
        state.gate.set_deafened(true);
        state.disable_mic();
        let output = disable_all_audio_receivers(&room);
        let mic = State::stop_recording(audio.as_deref());
        output.and(mic)
    }
    pub fn request_unmute(&self) -> Result<UnmutePermit, MediaError> {
        let state = self.state.upgrade().ok_or(MediaError::NotConnected)?;
        let mut state = state.lock().unwrap_or_else(|e| e.into_inner());
        if state.signals.revoked() {
            return Err(MediaError::NotConnected);
        }
        if self.signals.output.blocked() {
            return Err(MediaError::MicrophoneBlocked);
        }
        let permit = state.gate.issue_unmute_permit();
        self.signals.microphone.publish(permit.0);
        Ok(permit)
    }
    pub fn request_screen_share(&self) -> Result<ScreenPermit, MediaError> {
        let _runtime = self.runtime.enter();
        let state = self.state.upgrade().ok_or(MediaError::NotConnected)?;
        let mut state = state.lock().unwrap_or_else(|e| e.into_inner());
        if state.signals.revoked() {
            return Err(MediaError::NotConnected);
        }
        state.disable_screen();
        let permit = state.screen_intent.request();
        self.signals.screen.publish(permit.0);
        Ok(permit)
    }
    /// Lock-free intent cancellation. Follow with native cleanup on the control worker.
    pub fn cancel_unmute_now(&self) {
        self.signals.microphone.cancel();
    }
    pub fn cancel_screen_now(&self) {
        self.signals.screen.cancel();
    }
    pub fn cancel_viewing_now(&self) {
        self.signals.viewing.cancel();
    }
    pub fn request_app_audio(&self) -> Result<AppAudioPermit, MediaError> {
        let _runtime = self.runtime.enter();
        let state = self.state.upgrade().ok_or(MediaError::NotConnected)?;
        let mut state = state.lock().unwrap_or_else(|e| e.into_inner());
        if state.signals.revoked() {
            return Err(MediaError::NotConnected);
        }
        state.disable_app_audio();
        let permit = state.app_audio_intent.request();
        self.signals.app_audio.publish(permit.0);
        Ok(permit)
    }
    pub fn cancel_app_audio_now(&self) {
        self.signals.app_audio.cancel();
    }
    pub fn stop_app_audio_now(&self) -> Result<(), MediaError> {
        let _runtime = self.runtime.enter();
        self.cancel_app_audio_now();
        let state = self.state.upgrade().ok_or(MediaError::NotConnected)?;
        state
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .stop_app_audio();
        Ok(())
    }
    /// Identity of this session's monotonic receiver authorization domain.
    pub fn session_generation(&self) -> u64 {
        self.signals.generation.0
    }
    pub fn same_receiver_session(&self, other: &Self) -> bool {
        Arc::ptr_eq(&self.signals, &other.signals)
    }
    /// Issue only from a new explicit user action; no SDK locks in the UI.
    pub fn request_app_audio_listening(&self) -> Result<AppAudioListenPermit, MediaError> {
        if self.signals.revoked() {
            return Err(MediaError::NotConnected);
        }
        let permit = AppAudioListenPermit::fresh();
        self.signals.receiving_app_audio.publish(permit.0);
        if self.signals.revoked() {
            return Err(MediaError::NotConnected);
        }
        Ok(permit)
    }
    /// Cancel immediately without native work on the rendering callback.
    pub fn cancel_app_audio_listening_now(&self) -> AppAudioListenStop {
        let stop = AppAudioListenStop::fresh();
        self.signals.receiving_app_audio.publish(stop.0);
        stop
    }
    /// Receipt-bound native cleanup, safe on an independent safety worker even
    /// while the normal RTC command worker is stalled in an unrelated publish.
    pub fn stop_app_audio_listening_now(&self, stop: AppAudioListenStop) -> Result<(), MediaError> {
        let _runtime = self.runtime.enter();
        let (Some(state), Some(room)) = (self.state.upgrade(), self.room.upgrade()) else {
            return Ok(());
        };
        let mut state = state.lock().unwrap_or_else(|e| e.into_inner());
        if let Some((sid, permit)) = state.listening_app_audio.as_ref()
            && stop.cancels(*permit)
        {
            disable_selected_app_audio(&room, sid)?;
            state.listening_app_audio = None;
        }
        Ok(())
    }
    /// Permanently revoke this session's authorization. Safe for the UI/watchdog thread.
    pub fn cancel_all_now(&self) {
        self.signals.cancel_all();
    }
    /// Native cleanup after cancellation, independent of the serialized async worker.
    /// Stops mic, outgoing screen, and all subscriptions before returning.
    pub fn stop_all_now(&self) -> Result<(), MediaError> {
        let _runtime = self.runtime.enter();
        self.cancel_all_now();
        let state = self.state.upgrade().ok_or(MediaError::NotConnected)?;
        let audio = self
            .audio
            .as_ref()
            .map(|weak| weak.upgrade().ok_or(MediaError::NotConnected))
            .transpose()?;
        let room = self.room.upgrade().ok_or(MediaError::NotConnected)?;
        let mut state = state.lock().unwrap_or_else(|e| e.into_inner());
        state.gate.disconnected();
        state.stop_screen();
        state.revoke_app_audio();
        state.listening_app_audio = None;
        state.receiving_screen = None;
        state.last_screen_release = None;
        // Disable all sources and subscriptions before native device cleanup.
        state.disable_mic();
        sync_subscriptions(&room, &state);
        State::stop_recording(audio.as_deref())
    }
    pub fn request_screen_view(&self) -> ScreenPermit {
        let permit = ScreenPermit::fresh();
        if !self.signals.revoked() {
            self.signals.viewing.publish(permit.0);
        }
        permit
    }
    pub fn stop_viewing_now(&self) -> Result<(), MediaError> {
        self.cancel_viewing_now();
        self.cleanup_cancelled_view_now()
    }
    /// Clean up a previously revoked view without cancelling a later explicit
    /// selection. The UI cancels the intent synchronously before enqueuing this.
    pub fn cleanup_cancelled_view_now(&self) -> Result<(), MediaError> {
        let _runtime = self.runtime.enter();
        let state = self.state.upgrade().ok_or(MediaError::NotConnected)?;
        let room = self.room.upgrade().ok_or(MediaError::NotConnected)?;
        let mut state = state.lock().unwrap_or_else(|e| e.into_inner());
        if state
            .receiving_screen
            .as_ref()
            .is_some_and(|selected| !state.signals.viewing.accepts(selected.permit.0))
        {
            if let Some(selected) = state.receiving_screen.take() {
                state.last_screen_release = Some((selected.source, Instant::now()));
            }
            sync_subscriptions(&room, &state);
        }
        Ok(())
    }
    pub fn stop_screen_now(&self) -> Result<(), MediaError> {
        let _runtime = self.runtime.enter();
        self.cancel_screen_now();
        let state = self.state.upgrade().ok_or(MediaError::NotConnected)?;
        state
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .stop_screen();
        Ok(())
    }
    pub fn silence(&self) -> Result<(), MediaError> {
        let _runtime = self.runtime.enter();
        self.cancel_unmute_now();
        let state = self.state.upgrade().ok_or(MediaError::NotConnected)?;
        let audio = self
            .audio
            .as_ref()
            .map(|weak| weak.upgrade().ok_or(MediaError::NotConnected))
            .transpose()?;
        let mut state = state.lock().unwrap_or_else(|e| e.into_inner());
        state.gate.mute();
        state.silence(audio.as_deref())
    }
}

/// Call on an owned background Tokio runtime. Successful connect starts receive-only;
/// microphone cannot be opened until explicitly requested, and reconnect requires reactivation.
pub struct VoiceSession {
    room: Arc<Room>,
    audio: Option<Arc<PlatformAudio>>,
    state: Arc<Mutex<State>>,
    signals: Arc<Signals>,
    health_sampler: Mutex<sfu_health_read::History>,
    health_read: sfu_health_read::Slot,
    // Pinned SDK publication callbacks call tokio::spawn; independent safety
    // threads must enter the session's owning runtime, never create another one.
    runtime: tokio::runtime::Handle,
    events: JoinHandle<()>,
    closed: bool,
    _lease: Lease,
}
pub enum ConnectStage {
    Audio,
    Signaling,
}

impl VoiceSession {
    pub async fn connect(endpoint: &str, token: &str) -> Result<Self, MediaError> {
        Self::connect_with_participant_mix(endpoint, token, Vec::new()).await
    }
    pub async fn connect_with_participant_mix(
        endpoint: &str,
        token: &str,
        initial: Vec<(String, ParticipantMix)>,
    ) -> Result<Self, MediaError> {
        Self::connect_with_progress(endpoint, token, initial, |_| {}).await
    }
    pub async fn connect_with_progress(
        endpoint: &str,
        token: &str,
        initial: Vec<(String, ParticipantMix)>,
        progress: impl FnMut(ConnectStage),
    ) -> Result<Self, MediaError> {
        Self::connect_inner(endpoint, token, initial, false, progress).await
    }
    #[cfg(feature = "isolated-media-evidence")]
    pub async fn connect_isolated_diagnostic(
        endpoint: &str,
        token: &str,
        isolation: &crate::diagnostic::LocalIsolation,
    ) -> Result<Self, MediaError> {
        isolation.recheck()?;
        crate::diagnostic::require_local_endpoint(endpoint, "ws")?;
        isolation.enable_loopback_if_needed()?;
        Self::connect_inner(endpoint, token, Vec::new(), true, |_| {}).await
    }
    async fn connect_inner(
        endpoint: &str,
        token: &str,
        initial: Vec<(String, ParticipantMix)>,
        diagnostic: bool,
        mut progress: impl FnMut(ConnectStage),
    ) -> Result<Self, MediaError> {
        if initial.len() > 512
            || initial
                .iter()
                .any(|(id, _)| id.is_empty() || id.len() > 128)
        {
            return Err(MediaError::InvalidCredentials);
        }
        validate_credentials(endpoint, token)?;
        let runtime =
            tokio::runtime::Handle::try_current().map_err(|_| MediaError::ConnectionFailed)?;
        let lease = Lease::acquire()?;
        progress(ConnectStage::Audio);
        let audio = if diagnostic {
            None
        } else {
            Some(Arc::new(
                PlatformAudio::new().map_err(|_| MediaError::DeviceUnavailable)?,
            ))
        };
        progress(ConnectStage::Signaling);
        let mut options = RoomOptions::default();
        options.auto_subscribe = false;
        options.join_retries = 1;
        options.connect_timeout = std::time::Duration::from_secs(10);
        let (room, mut events) = tokio::time::timeout(
            Duration::from_secs(15),
            Room::connect(endpoint, token, options),
        )
        .await
        .map_err(|_| MediaError::ConnectionFailed)?
        .map_err(|_| MediaError::ConnectionFailed)?;
        let room = Arc::new(room);
        let state = Arc::new(Mutex::new(State {
            participant_mix: initial
                .into_iter()
                .map(|(id, mix)| (mix_key(&ParticipantIdentity::from(id)), mix.checked()))
                .collect(),
            ..State::default()
        }));
        state
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .gate
            .connected();
        sync_subscriptions(&room, &state.lock().unwrap_or_else(|e| e.into_inner()));
        let signals = state
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .signals
            .clone();
        let event_room = room.clone();
        let event_audio = audio.clone();
        let event_state = state.clone();
        let events =
            tokio::spawn(async move {
                while let Some(event) = events.recv().await {
                    let mut state = event_state.lock().unwrap_or_else(|e| e.into_inner());
                    if state.signals.revoked() {
                        state.gate.disconnected();
                        state.stop_screen();
                        state.stop_app_audio();
                        state.signals.receiving_app_audio.cancel();
                        state.listening_app_audio = None;
                        state.receiving_screen = None;
                        state.last_screen_release = None;
                        let _ = state.silence(event_audio.as_deref());
                        sync_subscriptions(&event_room, &state);
                        return;
                    }
                    // Recheck local SDK attachment state only on relevant events while a
                    // real resume is still waiting. Never poll publications per paint.
                    let attachment_event = state.awaiting_hearing.is_some()
                        && matches!(
                            &event,
                            RoomEvent::TrackPublished { .. }
                                | RoomEvent::TrackSubscribed { .. }
                                | RoomEvent::TrackUnsubscribed { .. }
                                | RoomEvent::TrackUnpublished { .. }
                                | RoomEvent::TrackSubscriptionFailed { .. }
                                | RoomEvent::TrackMuted { .. }
                                | RoomEvent::TrackUnmuted { .. }
                                | RoomEvent::ParticipantPermissionChanged { .. }
                                | RoomEvent::ParticipantDisconnected(_)
                                | RoomEvent::Reconnecting
                                | RoomEvent::Reconnected
                        );
                    match event {
                        RoomEvent::TrackPublished {
                            publication,
                            participant,
                            ..
                        }
                        | RoomEvent::TrackSubscribed {
                            publication,
                            participant,
                            ..
                        } => {
                            let _ = apply_subscription_for(
                                &publication,
                                &participant.identity(),
                                Some(&participant.sid()),
                                &state,
                                None,
                            );
                        }
                        RoomEvent::ParticipantDisconnected(participant) => {
                            // Do not retain obsolete lease identities indefinitely.
                            // Account-local mix intent remains keyed by stable user.
                            state.unapplied_mix.remove(&participant.identity());
                            let identity = participant.identity();
                            let participant_sid = participant.sid();
                            if let Some(selected) = state.receiving_screen.as_ref()
                                && selected
                                    .source
                                    .matches_participant(&identity, &participant_sid)
                            {
                                state.signals.viewing.cancel_if_current(selected.permit.0);
                                state.receiving_screen = None;
                            }
                            if state
                                .last_screen_release
                                .as_ref()
                                .is_some_and(|(source, _)| {
                                    source.matches_participant(&identity, &participant_sid)
                                })
                            {
                                state.last_screen_release = None;
                            }
                        }
                        RoomEvent::TrackUnpublished {
                            publication,
                            participant,
                        } => {
                            if let Some((sid, permit)) = state.listening_app_audio.as_ref()
                                && *sid == publication.sid()
                            {
                                // A later explicit request must not be revoked by an old track's event.
                                state
                                    .signals
                                    .receiving_app_audio
                                    .cancel_if_current(permit.0);
                                state.listening_app_audio = None;
                            }
                            if publication.kind() == TrackKind::Video
                                && publication.source() == TrackSource::Screenshare
                            {
                                let sid = publication.sid();
                                let identity = participant.identity();
                                let participant_sid = participant.sid();
                                if participant.get_track_publication(&sid).is_none() {
                                    if let Some(selected) = state.receiving_screen.as_ref()
                                        && selected
                                            .source
                                            .matches_participant(&identity, &participant_sid)
                                        && selected.source.track_sid == sid
                                    {
                                        state.signals.viewing.cancel_if_current(selected.permit.0);
                                        state.receiving_screen = None;
                                        disable_screen_receiver(&publication);
                                    }
                                    if state.last_screen_release.as_ref().is_some_and(
                                        |(source, _)| {
                                            source.matches_participant(&identity, &participant_sid)
                                                && source.track_sid == sid
                                        },
                                    ) {
                                        state.last_screen_release = None;
                                    }
                                }
                            }
                        }
                        RoomEvent::Reconnecting => {
                            state.awaiting_hearing = None;
                            state.gate.disconnected();
                            state.stop_screen();
                            state.stop_app_audio();
                            state.signals.receiving_app_audio.cancel();
                            state.listening_app_audio = None;
                            state.signals.viewing.cancel();
                            state.signals.microphone.cancel();
                            state.receiving_screen = None;
                            state.last_screen_release = None;
                            let _ = state.silence(event_audio.as_deref());
                            sync_subscriptions(&event_room, &state);
                        }
                        RoomEvent::Reconnected => {
                            state.gate.connected();
                            state.stop_screen();
                            state.stop_app_audio();
                            state.signals.receiving_app_audio.cancel();
                            state.listening_app_audio = None;
                            state.signals.viewing.cancel();
                            state.signals.microphone.cancel();
                            state.receiving_screen = None;
                            state.last_screen_release = None;
                            let _ = state.silence(event_audio.as_deref());
                            sync_subscriptions(&event_room, &state);
                        }
                        RoomEvent::Disconnected { .. } => {
                            state.gate.disconnected();
                            state.stop_screen();
                            state.stop_app_audio();
                            state.signals.receiving_app_audio.cancel();
                            state.listening_app_audio = None;
                            state.signals.viewing.cancel();
                            state.signals.microphone.cancel();
                            state.receiving_screen = None;
                            state.last_screen_release = None;
                            let _ = state.silence(event_audio.as_deref());
                            sync_subscriptions(&event_room, &state);
                            return;
                        }
                        _ => {}
                    }
                    if attachment_event {
                        update_hearing_hint(&event_room, &mut state);
                    }
                }
                let mut state = event_state.lock().unwrap_or_else(|e| e.into_inner());
                state.gate.disconnected();
                state.stop_screen();
                state.stop_app_audio();
                state.signals.receiving_app_audio.cancel();
                state.listening_app_audio = None;
                state.signals.viewing.cancel();
                state.signals.microphone.cancel();
                state.receiving_screen = None;
                state.last_screen_release = None;
                let _ = state.silence(event_audio.as_deref());
            });
        Ok(Self {
            room,
            audio,
            state,
            signals,
            health_sampler: Default::default(),
            health_read: Default::default(),
            runtime,
            events,
            closed: false,
            _lease: lease,
        })
    }

    pub fn local_voice_state(&self) -> LocalVoiceState {
        let state = self.state.lock().unwrap_or_else(|e| e.into_inner());
        LocalVoiceState {
            muted: state.mic_muted(),
            deafened: state.gate.is_deafened(),
            awaiting_hearing: state.gate.can_receive()
                && !state.signals.revoked()
                && state
                    .awaiting_hearing
                    .is_some_and(|edge| state.signals.output.is_current_resume(edge)),
        }
    }
    pub fn is_muted(&self) -> bool {
        self.state
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .mic_muted()
    }
    pub fn is_deafened(&self) -> bool {
        self.state
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .gate
            .is_deafened()
    }
    pub fn is_connected(&self) -> bool {
        !self.signals.revoked() && self.room.connection_state() == ConnectionState::Connected
    }

    pub fn mute_handle(&self) -> MuteHandle {
        MuteHandle {
            state: Arc::downgrade(&self.state),
            audio: self.audio.as_ref().map(Arc::downgrade),
            room: Arc::downgrade(&self.room),
            signals: self.signals.clone(),
            runtime: self.runtime.clone(),
        }
    }
    pub async fn set_muted(&mut self, muted: bool) -> Result<(), MediaError> {
        if muted {
            let stop = self.mute_handle().silence();
            let cleanup = self.set_muted_inner_cleanup().await;
            return stop.and(cleanup);
        }
        let permit = self.mute_handle().request_unmute()?;
        self.unmute_with_permit(permit).await
    }
    pub async fn unmute_with_permit(&mut self, permit: UnmutePermit) -> Result<(), MediaError> {
        {
            let state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            if !state.signals.accepts_mic(permit) || !state.gate.permit_is_current(permit) {
                return Err(MediaError::MicrophoneBlocked);
            }
        }
        if !self.is_connected() {
            return Err(MediaError::NotConnected);
        }
        if self
            .audio
            .as_ref()
            .is_some_and(|audio| audio.recording_devices().next().is_none())
        {
            return Err(MediaError::DeviceUnavailable);
        }
        if !self.is_muted() {
            return Ok(());
        }
        // Clear an old disabled publication left by reconnect before publishing a new one.
        self.set_muted_inner_cleanup().await?;
        let track = {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            if !state.signals.accepts_mic(permit) || !state.gate.activate_permit(permit) {
                return Err(MediaError::MicrophoneBlocked);
            }
            let source = if let Some(audio) = self.audio.as_ref() {
                audio.rtc_source()
            } else {
                let source = crate::fixed_pcm::source::<1>();
                state.diagnostic_mic =
                    Some((permit, source.clone(), Arc::new(AtomicBool::new(false))));
                RtcAudioSource::Native(source)
            };
            let track = LocalAudioTrack::create_audio_track("relayhush-microphone", source);
            track.mute();
            state.track = Some(track.clone());
            track
        };
        let participant = self.room.local_participant();
        let published = tokio::time::timeout(
            Duration::from_secs(10),
            participant.publish_track(
                LocalTrack::Audio(track.clone()),
                TrackPublishOptions {
                    source: TrackSource::Microphone,
                    dtx: true,
                    red: true,
                    ..Default::default()
                },
            ),
        )
        .await;
        if !matches!(published, Ok(Ok(_))) {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            state.gate.mute();
            let _ = state.silence(self.audio.as_deref());
            // The timeout can race server publication. Keep the disabled handle for
            // best-effort explicit cleanup; it must never be permitted to send audio.
            return Err(MediaError::PublishFailed);
        }
        let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
        if !state.gate.can_transmit()
            || !state.gate.permit_is_current(permit)
            || !state.signals.accepts_mic(permit)
            || !self.is_connected()
        {
            let _ = state.silence(self.audio.as_deref());
            return Err(MediaError::MicrophoneBlocked);
        }
        if self.audio.is_some()
            && crate::participant_gain_supported()
            && !crate::headset_processing::apply_headset_processing(
                livekit::rtc_engine::lk_runtime::LkRuntime::instance().pc_factory(),
            )
        {
            state.gate.mute();
            let _ = state.silence(self.audio.as_deref());
            return Err(MediaError::DeviceOperation);
        }
        if self
            .audio
            .as_ref()
            .is_some_and(|audio| audio.start_recording().is_err())
        {
            state.gate.mute();
            let _ = state.silence(self.audio.as_deref());
            return Err(MediaError::DeviceOperation);
        }
        if self.audio.is_some()
            && crate::participant_gain_supported()
            && !crate::headset_processing::headset_processing_verified(
                livekit::rtc_engine::lk_runtime::LkRuntime::instance().pc_factory(),
            )
        {
            state.gate.mute();
            let _ = state.silence(self.audio.as_deref());
            return Err(MediaError::DeviceOperation);
        }
        track.unmute();
        if self.audio.is_some()
            && crate::participant_gain_supported()
            && !crate::headset_processing::headset_processing_verified(
                livekit::rtc_engine::lk_runtime::LkRuntime::instance().pc_factory(),
            )
        {
            state.gate.mute();
            let _ = state.silence(self.audio.as_deref());
            return Err(MediaError::DeviceOperation);
        }
        if !state.signals.accepts_mic(permit) {
            state.gate.mute();
            let _ = state.silence(self.audio.as_deref());
            return Err(MediaError::MicrophoneBlocked);
        }
        Ok(())
    }

    async fn set_muted_inner_cleanup(&mut self) -> Result<(), MediaError> {
        let (previous, stop) = {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            let stop = state.silence(self.audio.as_deref());
            (state.track.take(), stop)
        };
        if let Some(previous) = previous {
            let removal = bounded_unpublish(&self.room, previous.sid()).await;
            stop?;
            removal?;
        } else {
            stop?;
        }
        Ok(())
    }
    pub async fn set_deafened(&mut self, deafened: bool) -> Result<(), MediaError> {
        let intent = self.mute_handle().output_intent(deafened)?;
        self.set_deafened_with_intent(intent).await
    }
    pub async fn set_deafened_with_intent(
        &mut self,
        intent: OutputIntent,
    ) -> Result<(), MediaError> {
        {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            if self.signals.revoked() || !self.signals.output.apply(intent) {
                return Err(MediaError::PlaybackIntentSuperseded);
            }
            state.gate.set_deafened(intent.deafened);
            if intent.deafened {
                state.awaiting_hearing = None;
                state.disable_mic();
                // Always attempt both independent stops, even if one fails.
                let output = disable_all_audio_receivers(&self.room);
                let mic = State::stop_recording(self.audio.as_deref());
                output.and(mic)?;
            } else {
                sync_subscriptions_for(&self.room, &state, Some(intent));
                state.awaiting_hearing = Some(intent);
                update_hearing_hint(&self.room, &mut state);
            }
        }
        if intent.deafened {
            self.set_muted_inner_cleanup().await?;
        }
        Ok(())
    }

    pub fn recording_devices(&self) -> Vec<AudioDevice> {
        let Some(audio) = self.audio.as_ref() else {
            return Vec::new();
        };
        audio
            .recording_devices()
            .map(|d| AudioDevice {
                id: d.id.as_str().to_string(),
                name: d.name,
            })
            .collect()
    }
    pub fn playout_devices(&self) -> Vec<AudioDevice> {
        let Some(audio) = self.audio.as_ref() else {
            return Vec::new();
        };
        audio
            .playout_devices()
            .map(|d| AudioDevice {
                id: d.id.as_str().to_string(),
                name: d.name,
            })
            .collect()
    }
    /// A device change always closes the microphone first. The user must explicitly reopen it.
    pub async fn select_recording_device(&mut self, id: &str) -> Result<(), MediaError> {
        self.mute_handle().silence()?;
        self.set_muted_inner_cleanup().await?;
        let audio = self.audio.as_ref().ok_or(MediaError::DeviceUnavailable)?;
        let device = audio
            .recording_devices()
            .find(|d| d.id.as_str() == id)
            .ok_or(MediaError::DeviceUnavailable)?;
        audio
            .switch_recording_device(&device.id)
            .map_err(|_| MediaError::DeviceOperation)
    }
    pub fn select_playout_device(&self, id: &str) -> Result<(), MediaError> {
        let audio = self.audio.as_ref().ok_or(MediaError::DeviceUnavailable)?;
        let device = audio
            .playout_devices()
            .find(|d| d.id.as_str() == id)
            .ok_or(MediaError::DeviceUnavailable)?;
        audio
            .switch_playout_device(&device.id)
            .map_err(|_| MediaError::DeviceOperation)
    }

    /// Current remote SFU identities (excludes the local participant).
    /// Use the SFU voice activity notifications. No new track or subscription.
    pub fn speaking(&self) -> (bool, Vec<String>) {
        if !self.is_connected() {
            return (false, Vec::new());
        }
        let local = !self.is_muted() && self.room.local_participant().is_speaking();
        let remote = self
            .room
            .remote_participants()
            .into_iter()
            .filter(|(_, participant)| participant.is_speaking())
            .map(|(id, _)| id.as_str().to_owned())
            .take(100)
            .collect();
        (local, remote)
    }
    pub fn participants(&self) -> Vec<String> {
        let mut identities: Vec<_> = self
            .room
            .remote_participants()
            .into_keys()
            .map(|id| id.as_str().to_string())
            .collect();
        identities.sort();
        identities
    }
    pub fn set_participant_mix(
        &mut self,
        identity: &str,
        mix: ParticipantMix,
    ) -> Result<(), MediaError> {
        let (identity, participant) = self
            .room
            .remote_participants()
            .into_iter()
            .find(|(id, _)| id.as_str() == identity)
            .ok_or(MediaError::NotConnected)?;
        let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
        if state.signals.revoked() {
            return Err(MediaError::NotConnected);
        }
        let mix = mix.checked();
        if !mix.supported() {
            return Err(MediaError::DeviceUnavailable);
        }
        let key = mix_key(&identity);
        if state.participant_mix.len() >= 512 && !state.participant_mix.contains_key(&key) {
            return Err(MediaError::DeviceUnavailable);
        }
        // Save the requested choice before dispatch so racing arrivals and a
        // new publication use the same local (possibly more restrictive) intent.
        let prior = state.participant_mix.insert(key, mix).unwrap_or_default();
        let retry = state.unapplied_mix.remove(&identity);
        let mut applied = true;
        for publication in participant.track_publications().values() {
            if mix_edits_source(prior, mix, publication.kind(), publication.source(), retry) {
                applied &= apply_subscription(publication, &identity, &state);
            }
        }
        if !applied {
            // Do not restore an earlier, more permissive intent. A subsequent
            // request must genuinely reapply both audio lanes, never video.
            state.unapplied_mix.insert(identity);
        }
        update_hearing_hint(&self.room, &mut state);
        applied.then_some(()).ok_or(MediaError::DeviceOperation)
    }
    /// Compatibility with old combined local mute; new UI uses separate lanes.
    pub fn set_participant_muted(&mut self, identity: &str, muted: bool) -> Result<(), MediaError> {
        let prior = self
            .state
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .participant_mix
            .get(&mix_key(&ParticipantIdentity::from(identity.to_owned())))
            .copied()
            .unwrap_or_default();
        self.set_participant_mix(
            identity,
            ParticipantMix {
                voice_muted: muted,
                stream_muted: muted,
                ..prior
            },
        )
    }
    pub fn available_screens(&self) -> Vec<RemoteScreen> {
        let mut screens = Vec::new();
        for (identity, participant) in self.room.remote_participants() {
            for publication in participant.track_publications().values() {
                if publication.kind() == TrackKind::Video
                    && publication.source() == TrackSource::Screenshare
                {
                    screens.push(RemoteScreen {
                        track_sid: publication.sid().as_str().to_string(),
                        participant: identity.as_str().to_string(),
                    });
                }
            }
        }
        screens
    }
    /// Explicitly subscribe to one screen; dropping the receiver unsubscribes it.
    pub async fn open_screen_receiver(
        &mut self,
        track_sid: &str,
    ) -> Result<ScreenReceiver, MediaError> {
        let permit = self.mute_handle().request_screen_view();
        self.open_screen_receiver_with_permit(track_sid, permit)
            .await
    }
    pub async fn open_screen_receiver_with_permit(
        &mut self,
        track_sid: &str,
        permit: ScreenPermit,
    ) -> Result<ScreenReceiver, MediaError> {
        let (identity, participant, publication) = self
            .room
            .remote_participants()
            .into_iter()
            .find_map(|(identity, participant)| {
                participant
                    .track_publications()
                    .into_values()
                    .find(|publication| {
                        publication.kind() == TrackKind::Video
                            && publication.source() == TrackSource::Screenshare
                            && publication.sid().as_str() == track_sid
                    })
                    .map(|p| (identity, participant, p))
            })
            .ok_or(MediaError::ScreenUnavailable)?;
        let source = ScreenSource {
            identity,
            participant_sid: participant.sid(),
            track_sid: publication.sid(),
        };
        let recover_recent = {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            if state.signals.revoked() || !state.signals.viewing.accepts(permit.0) {
                return Err(MediaError::ScreenUnavailable);
            }
            if state.receiving_screen.is_some() {
                return Err(MediaError::Busy);
            }
            let recover = crate::screen_wait::recent_same_source(
                state
                    .last_screen_release
                    .as_ref()
                    .map(|(released, at)| (released, *at)),
                &source,
                Instant::now(),
            );
            state.last_screen_release = None;
            state.receiving_screen = Some(SelectedScreen {
                source: source.clone(),
                permit,
                repair_detached: false,
            });
            sync_subscriptions(&self.room, &state);
            recover
        };
        let selection = ScreenSelection {
            state: Arc::downgrade(&self.state),
            room: Arc::downgrade(&self.room),
            source,
            participant,
            publication,
            permit,
        };
        let track = tokio::time::timeout(Duration::from_secs(10), async {
            if recover_recent {
                crate::screen_wait::wait_for_track_with_repair(
                    || selection.current(),
                    || selection.attached_track(),
                    |action| selection.repair(action),
                )
                .await
            } else {
                crate::screen_wait::wait_for_track(
                    || selection.current(),
                    || selection.attached_track(),
                )
                .await
            }
        })
        .await
        .map_err(|_| MediaError::ScreenUnavailable)??;
        let track_id = track.rtc_track().id();
        if !selection.live_track_is(&track_id) {
            return Err(MediaError::ScreenUnavailable);
        }
        let mut stream = NativeVideoStream::with_options(
            track.rtc_track(),
            NativeVideoStreamOptions {
                queue_size_frames: Some(1),
            },
        );
        if selection.live_track_is(&track_id) {
            Ok(ScreenReceiver {
                stream,
                selection,
                track_id,
            })
        } else {
            stream.close();
            Err(MediaError::ScreenUnavailable)
        }
    }

    /// SDK backend list reflects runtime capability checks, not actual negotiated use.
    /// A VP8-only policy does not even probe the SDK hardware backend list.
    pub fn hardware_video_available(&self) -> bool {
        #[cfg(feature = "vp8-only-screen")]
        {
            false
        }
        #[cfg(not(feature = "vp8-only-screen"))]
        {
            VideoEncoderBackend::list_available()
                .into_iter()
                .any(|backend| {
                    matches!(
                        backend,
                        VideoEncoderBackend::Hardware
                            | VideoEncoderBackend::Nvenc
                            | VideoEncoderBackend::Vaapi
                            | VideoEncoderBackend::VideoToolbox
                    )
                })
        }
    }
    pub fn screen_plan(&self, profile: ScreenProfile) -> ScreenPlan {
        ScreenPlan::resolve(profile, self.hardware_video_available())
    }
    /// Publish raw BGRA frames of the caller's explicitly selected capture target.
    /// A target picker/capture implementation is intentionally external; never call
    /// this with a fallback target on denial or closure. Software encoder preferred.
    pub async fn start_screen_share(
        &mut self,
        geometry: ScreenGeometry,
    ) -> Result<ScreenPermit, MediaError> {
        let permit = self.mute_handle().request_screen_share()?;
        self.start_screen_share_with_permit(geometry, permit).await
    }
    pub async fn start_screen_share_with_permit(
        &mut self,
        geometry: ScreenGeometry,
        permit: ScreenPermit,
    ) -> Result<ScreenPermit, MediaError> {
        let plan = ScreenPlan::for_geometry(geometry, self.hardware_video_available())
            .ok_or(MediaError::InvalidScreenFrame)?;
        self.start_screen_share_with_plan(plan, permit).await
    }
    /// Bounded publish/republish transition. Caller must reconfigure the very same
    /// explicitly selected capture target to plan.geometry(); no fallback target.
    pub async fn start_screen_share_with_plan(
        &mut self,
        plan: ScreenPlan,
        permit: ScreenPermit,
    ) -> Result<ScreenPermit, MediaError> {
        let geometry = plan.geometry();
        let hardware_available = plan.hardware_preferred() && self.hardware_video_available();
        let (video_codec, video_encoder) = screen_publication_options(plan, hardware_available)?;
        if !self
            .state
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .screen_intent
            .accepts(permit)
        {
            return Err(MediaError::ScreenUnavailable);
        }
        self.cleanup_screen().await?;
        if !self.is_connected() {
            return Err(MediaError::NotConnected);
        }
        let source = NativeVideoSource::new(
            VideoResolution {
                width: geometry.width(),
                height: geometry.height(),
            },
            true,
        );
        let track = LocalVideoTrack::create_video_track(
            "relayhush-screen",
            RtcVideoSource::Native(source.clone()),
        );
        track.mute();
        {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            if state.signals.revoked()
                || !state.signals.screen.accepts(permit.0)
                || !state.screen_intent.accepts(permit)
            {
                return Err(MediaError::ScreenUnavailable);
            }
            state.screen = Some(ScreenState {
                permit,
                geometry,
                source,
                track: track.clone(),
                started: Instant::now(),
                last: None,
                active: false,
            });
        }
        let options = TrackPublishOptions {
            source: TrackSource::Screenshare,
            // These are SDK requests, not proof of actual negotiated encoder implementation.
            video_codec,
            video_encoder,
            video_encoding: Some(livekit::options::VideoEncoding {
                max_bitrate: plan.bitrate_bps(),
                max_framerate: f64::from(geometry.fps()),
            }),
            simulcast: false,
            ..Default::default()
        };
        let participant = self.room.local_participant();
        let result = tokio::time::timeout(
            Duration::from_secs(10),
            participant.publish_track(LocalTrack::Video(track.clone()), options),
        )
        .await;
        let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
        if !matches!(result, Ok(Ok(_))) {
            state.stop_screen();
            return Err(MediaError::PublishFailed);
        }
        if !self.is_connected()
            || !state.signals.screen.accepts(permit.0)
            || !state.screen_intent.accepts(permit)
            || !state.screen.as_ref().is_some_and(|s| s.permit == permit)
        {
            state.stop_screen();
            return Err(MediaError::ScreenUnavailable);
        }
        if let Some(screen) = &mut state.screen {
            screen.active = true;
        }
        track.unmute();
        if !state.signals.screen.accepts(permit.0) {
            state.stop_screen();
            return Err(MediaError::ScreenUnavailable);
        }
        Ok(permit)
    }
    /// Consume one BGRA frame on a capture worker. No unbounded queue is introduced.
    /// Ok(false) means the frame was dropped by rate limiting or WebRTC backpressure.
    pub fn push_screen_bgra(
        &self,
        permit: ScreenPermit,
        bytes: &[u8],
        stride: u32,
    ) -> Result<bool, MediaError> {
        let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
        if state.signals.revoked()
            || !state.signals.screen.accepts(permit.0)
            || !state.screen_intent.accepts(permit)
        {
            return Err(MediaError::ScreenUnavailable);
        }
        let signals = state.signals.clone();
        let screen = state
            .screen
            .as_mut()
            .filter(|s| s.active && s.permit == permit)
            .ok_or(MediaError::ScreenUnavailable)?;
        if screen.geometry.validate_bgra(stride, bytes.len()).is_err() {
            state.stop_screen();
            return Err(MediaError::InvalidScreenFrame);
        }
        let now = Instant::now();
        let interval = Duration::from_secs_f64(1.0 / f64::from(screen.geometry.fps()));
        if screen
            .last
            .is_some_and(|last| now.duration_since(last) < interval)
        {
            return Ok(false);
        }
        let mut buffer = I420Buffer::new(screen.geometry.width(), screen.geometry.height());
        let (sy, su, sv) = buffer.strides();
        let (y, u, v) = buffer.data_mut();
        // libyuv's ARGB naming denotes registers; on little-endian hosts its byte order is BGRA.
        argb_to_i420(
            bytes,
            stride,
            y,
            sy,
            u,
            su,
            v,
            sv,
            screen.geometry.width() as i32,
            screen.geometry.height() as i32,
        );
        let mut frame = VideoFrame::new(VideoRotation::VideoRotation0, buffer);
        frame.timestamp_us = now
            .duration_since(screen.started)
            .as_micros()
            .min(i64::MAX as u128) as i64;
        if signals.revoked() || !signals.screen.accepts(permit.0) {
            state.stop_screen();
            return Err(MediaError::ScreenUnavailable);
        }
        screen.last = Some(now);
        Ok(screen.source.capture_frame(&frame))
    }
    pub async fn stop_screen_share(&mut self) -> Result<(), MediaError> {
        let immediate = self.mute_handle().stop_screen_now();
        immediate.and(self.cleanup_screen().await)
    }
    async fn cleanup_screen(&mut self) -> Result<(), MediaError> {
        let prior = {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            state.disable_screen();
            state.screen.take()
        };
        if let Some(screen) = prior {
            bounded_unpublish(&self.room, screen.track.sid()).await?;
        }
        Ok(())
    }
    pub fn audio_processing_capabilities(&self) -> AudioProcessingCapabilities {
        AudioProcessingCapabilities {
            hardware_aec: false, // Headset-only member profile; no AEC toggle.
            hardware_ns: self
                .audio
                .as_ref()
                .is_some_and(|a| a.is_hardware_ns_available()),
            hardware_agc: false, // Keep fixed system mic gain; no automatic gain toggle.
        }
    }
    /// Request hardware processing only where the SDK reports capability. This is
    /// a preference request, not a software NS/AEC/AGC toggle or physical proof.
    pub fn request_hardware_audio_processing(
        &self,
        aec: bool,
        ns: bool,
        agc: bool,
    ) -> Result<(), MediaError> {
        let available = self.audio_processing_capabilities();
        if aec || agc || !available.hardware_ns {
            return Err(MediaError::DeviceOperation);
        }
        self.audio
            .as_ref()
            .ok_or(MediaError::DeviceUnavailable)?
            .configure_audio_processing(AudioProcessingOptions {
                echo_cancellation: false,
                noise_suppression: ns,
                auto_gain_control: false,
                prefer_hardware_processing: ns,
            })
            .map_err(|_| MediaError::DeviceOperation)
    }
    pub fn hardware_noise_suppression_available(&self) -> bool {
        self.audio
            .as_ref()
            .is_some_and(|a| a.is_hardware_ns_available())
    }
    pub fn active_noise_processing(&self) -> String {
        self.audio.as_ref().map_or_else(
            || "Synthetic diagnostic".into(),
            |a| format!("{:?}", a.active_ns_type()),
        )
    }

    /// Publish only externally supplied, process-scoped PCM. No system or mic fallback.
    pub async fn start_app_audio_with_permit(
        &mut self,
        permit: AppAudioPermit,
    ) -> Result<AppAudioPermit, MediaError> {
        if !self.is_connected() {
            return Err(MediaError::NotConnected);
        }
        {
            let state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            if !state.signals.app_audio.accepts(permit.0) || !state.app_audio_intent.accepts(permit)
            {
                return Err(MediaError::AppAudioUnavailable);
            }
        }
        self.cleanup_app_audio().await?;
        // SDK supports NativeAudioSource alongside platform ADM. Do not apply voice NS/AGC to app output.
        let source = crate::fixed_pcm::source::<2>();
        let track = LocalAudioTrack::create_audio_track(
            "relayhush-app-audio",
            RtcAudioSource::Native(source.clone()),
        );
        track.mute();
        {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            if state.signals.revoked()
                || !state.signals.app_audio.accepts(permit.0)
                || !state.app_audio_intent.accepts(permit)
            {
                return Err(MediaError::AppAudioUnavailable);
            }
            state.app_audio = Some(AppAudioState {
                permit,
                source,
                track: track.clone(),
                active: false,
                in_flight: Arc::new(AtomicBool::new(false)),
            });
        }
        let participant = self.room.local_participant();
        let options = TrackPublishOptions {
            source: TrackSource::ScreenshareAudio,
            audio_encoding: Some(livekit::options::AudioEncoding {
                max_bitrate: 128_000,
            }),
            dtx: false,
            red: true,
            ..Default::default()
        };
        let result = tokio::time::timeout(
            Duration::from_secs(10),
            participant.publish_track(LocalTrack::Audio(track.clone()), options),
        )
        .await;
        let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
        if !matches!(result, Ok(Ok(_))) {
            state.retire_app_audio(permit);
            return Err(MediaError::PublishFailed);
        }
        if !self.is_connected()
            || !state.signals.app_audio.accepts(permit.0)
            || !state.app_audio_intent.accepts(permit)
        {
            state.retire_app_audio(permit);
            return Err(MediaError::AppAudioUnavailable);
        }
        if let Some(audio) = &mut state.app_audio {
            audio.active = true;
        }
        track.unmute();
        if state.signals.revoked() || !state.signals.app_audio.accepts(permit.0) {
            state.retire_app_audio(permit);
            return Err(MediaError::AppAudioUnavailable);
        }
        Ok(permit)
    }
    /// Externally paced producer with no deferred OS queue. Each frame has 480 stereo samples/channel.
    pub async fn push_app_audio_pcm(
        &self,
        permit: AppAudioPermit,
        samples: &[i16],
    ) -> Result<bool, MediaError> {
        self.submit_app_audio_pcm(permit, std::borrow::Cow::Borrowed(samples), None, || true)
            .await
    }
    /// Move the selected OS input's storage, original deadline and live stop gate to the sink.
    /// Ok(false) means the input was too old or another submission was still in flight.
    pub async fn push_selected_app_audio_pcm(
        &self,
        permit: AppAudioPermit,
        samples: Vec<i16>,
        latest_start: Instant,
        source_is_running: impl Fn() -> bool + Send + 'static,
    ) -> Result<bool, MediaError> {
        self.submit_app_audio_pcm(
            permit,
            std::borrow::Cow::Owned(samples),
            Some(latest_start),
            source_is_running,
        )
        .await
    }
    async fn submit_app_audio_pcm(
        &self,
        permit: AppAudioPermit,
        samples: std::borrow::Cow<'_, [i16]>,
        latest_start: Option<Instant>,
        source_is_running: impl Fn() -> bool + Send + 'static,
    ) -> Result<bool, MediaError> {
        let (source, flight) = {
            let state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            if state.signals.revoked()
                || !state.signals.app_audio.accepts(permit.0)
                || !state.app_audio_intent.accepts(permit)
            {
                return Err(MediaError::AppAudioUnavailable);
            }
            let audio = state
                .app_audio
                .as_ref()
                .filter(|audio| audio.active && audio.permit == permit)
                .ok_or(MediaError::AppAudioUnavailable)?;
            if validate_app_audio_pcm(samples.as_ref()).is_err() {
                drop(state);
                self.fail_app_audio_input(permit);
                return Err(MediaError::InvalidAppAudioFrame);
            }
            if audio
                .in_flight
                .compare_exchange(false, true, Ordering::AcqRel, Ordering::Acquire)
                .is_err()
            {
                return Ok(false);
            }
            (audio.source.clone(), PcmFlight(audio.in_flight.clone()))
        };
        let signals = self.signals.clone();
        let data = samples.into_owned(); // Move the existing 1,920-byte OS allocation.
        let result = crate::pcm_delivery::deliver(
            Duration::from_millis(200),
            latest_start,
            move || {
                !signals.revoked() && signals.app_audio.accepts(permit.0) && source_is_running()
            },
            move || {
                let _flight = flight;
                let frame = AudioFrame {
                    data: std::borrow::Cow::Owned(data),
                    sample_rate: 48_000,
                    num_channels: 2,
                    samples_per_channel: 480,
                };
                // The pinned zero-buffer mode delivers a complete frame directly.
                // Unexpected asynchronous behavior is not a reason to resend it.
                source
                    .capture_frame(&frame)
                    .now_or_never()
                    .is_some_and(|r| r.is_ok())
            },
        )
        .await;
        match result {
            crate::pcm_delivery::Receipt::Delivered
                if !self.signals.revoked() && self.signals.app_audio.accepts(permit.0) =>
            {
                Ok(true)
            }
            crate::pcm_delivery::Receipt::Expired
                if !self.signals.revoked() && self.signals.app_audio.accepts(permit.0) =>
            {
                Ok(false)
            }
            crate::pcm_delivery::Receipt::Revoked | crate::pcm_delivery::Receipt::Unavailable => {
                self.fail_app_audio_input(permit);
                Err(MediaError::AppAudioUnavailable)
            }
            _ => Err(MediaError::AppAudioUnavailable),
        }
    }

    fn fail_app_audio_input(&self, permit: AppAudioPermit) {
        // A late failure is not an instruction to cancel a newer user choice.
        self.state
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .retire_app_audio(permit);
    }
    /// Automatic completion belongs only to its original OS input and track.
    /// Explicit Stop/Deafen still revoke the entire currently selected source.
    pub async fn stop_app_audio_with_permit(
        &mut self,
        permit: AppAudioPermit,
    ) -> Result<(), MediaError> {
        let previous = {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            state.retire_app_audio(permit);
            if state.app_audio.as_ref().is_some_and(|a| a.permit == permit) {
                state.app_audio.take()
            } else {
                None
            }
        };
        if let Some(previous) = previous {
            bounded_unpublish(&self.room, previous.track.sid()).await?;
        }
        Ok(())
    }
    pub async fn stop_app_audio(&mut self) -> Result<(), MediaError> {
        let immediate = self.mute_handle().stop_app_audio_now();
        immediate.and(self.cleanup_app_audio().await)
    }
    async fn cleanup_app_audio(&mut self) -> Result<(), MediaError> {
        let previous = {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            state.disable_app_audio();
            state.app_audio.take()
        };
        if let Some(previous) = previous {
            bounded_unpublish(&self.room, previous.track.sid()).await?;
        }
        Ok(())
    }
    pub fn available_app_audio(&self) -> Vec<RemoteAppAudio> {
        let mut list = Vec::new();
        for (identity, participant) in self.room.remote_participants() {
            for publication in participant.track_publications().values() {
                if publication.kind() == TrackKind::Audio
                    && publication.source() == TrackSource::ScreenshareAudio
                {
                    list.push(RemoteAppAudio {
                        track_sid: publication.sid().as_str().to_string(),
                        participant: identity.as_str().to_string(),
                    });
                }
            }
        }
        list
    }
    /// Current authorized selected remote app audio (not proof of physical sound).
    pub fn listening_app_audio(&self) -> Option<String> {
        let state = self.state.lock().unwrap_or_else(|e| e.into_inner());
        state
            .listening_app_audio
            .as_ref()
            .filter(|(_, permit)| {
                state.signals.receiving_app_audio.accepts(permit.0) && !state.signals.revoked()
            })
            .map(|(sid, _)| sid.as_str().to_string())
    }
    /// Apply a previously requested explicit receiver consent. Rejected if a
    /// stop/reconnect/new selection superseded it before or during activation.
    pub fn set_app_audio_listening_with_permit(
        &mut self,
        track_sid: &str,
        permit: AppAudioListenPermit,
    ) -> Result<(), MediaError> {
        let (identity, publication) = self
            .room
            .remote_participants()
            .into_iter()
            .find_map(|(identity, participant)| {
                participant
                    .track_publications()
                    .into_values()
                    .find(|publication| {
                        publication.kind() == TrackKind::Audio
                            && publication.source() == TrackSource::ScreenshareAudio
                            && publication.sid().as_str() == track_sid
                    })
                    .map(|p| (identity, p))
            })
            .ok_or(MediaError::AppAudioUnavailable)?;
        let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
        if state.signals.revoked() || !state.signals.receiving_app_audio.accepts(permit.0) {
            return Err(MediaError::AppAudioUnavailable);
        }
        if let Some((old, _)) = state.listening_app_audio.as_ref()
            && *old != publication.sid()
        {
            disable_selected_app_audio(&self.room, old)?;
        }
        state.listening_app_audio = Some((publication.sid(), permit));
        let applied = apply_subscription(&publication, &identity, &state);
        if !applied
            || !state.signals.receiving_app_audio.accepts(permit.0)
            || state.signals.revoked()
        {
            disable_selected_app_audio(&self.room, &publication.sid())?;
            state.listening_app_audio = None;
            return Err(MediaError::AppAudioUnavailable);
        }
        Ok(())
    }
    /// Compatibility for synchronous callers; queued UI activation must pass
    /// its separately issued permit and receiver stop uses the safety worker.
    pub fn set_app_audio_listening(
        &mut self,
        track_sid: &str,
        enabled: bool,
    ) -> Result<(), MediaError> {
        let guard = self.mute_handle();
        if enabled {
            let permit = guard.request_app_audio_listening()?;
            self.set_app_audio_listening_with_permit(track_sid, permit)
        } else {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            if let Some((sid, permit)) = state.listening_app_audio.as_ref()
                && sid.as_str() == track_sid
            {
                state
                    .signals
                    .receiving_app_audio
                    .cancel_if_current(permit.0);
                disable_selected_app_audio(&self.room, sid)?;
                state.listening_app_audio = None;
            }
            Ok(())
        }
    }
    pub async fn disconnect(mut self) -> Result<(), MediaError> {
        self.health_read.cancel();
        // Authorization and every local source/subscription stop BEFORE any network await.
        let local = self.shutdown_local();
        let (mic, screen, app_audio) = {
            let mut state = self.state.lock().unwrap_or_else(|e| e.into_inner());
            (
                state.track.take().map(|track| track.sid()),
                state.screen.take().map(|screen| screen.track.sid()),
                state.app_audio.take().map(|audio| audio.track.sid()),
            )
        };
        let (mic_result, screen_result, app_audio_result) = tokio::join!(
            async {
                if let Some(sid) = mic {
                    bounded_unpublish(&self.room, sid).await
                } else {
                    Ok(())
                }
            },
            async {
                if let Some(sid) = screen {
                    bounded_unpublish(&self.room, sid).await
                } else {
                    Ok(())
                }
            },
            async {
                if let Some(sid) = app_audio {
                    bounded_unpublish(&self.room, sid).await
                } else {
                    Ok(())
                }
            }
        );
        let result = match tokio::time::timeout(Duration::from_secs(10), self.room.close()).await {
            Ok(Ok(())) => Ok(()),
            _ => Err(MediaError::DisconnectFailed),
        };
        self.closed = result.is_ok();
        local
            .and(mic_result)
            .and(screen_result)
            .and(app_audio_result)
            .and(result)
    }
    fn shutdown_local(&mut self) -> Result<(), MediaError> {
        let result = self.mute_handle().stop_all_now();
        self.events.abort();
        result
    }
}
async fn bounded_unpublish(room: &Room, sid: TrackSid) -> Result<(), MediaError> {
    match tokio::time::timeout(
        Duration::from_secs(5),
        room.local_participant().unpublish_track(&sid),
    )
    .await
    {
        Ok(Ok(_)) => Ok(()),
        _ => Err(MediaError::PublishFailed),
    }
}
impl Drop for VoiceSession {
    fn drop(&mut self) {
        self.health_read.cancel();
        if self.closed {
            return;
        }
        let _ = self.shutdown_local();
        let room = self.room.clone();
        if let Ok(handle) = tokio::runtime::Handle::try_current() {
            handle.spawn(async move {
                let _ = tokio::time::timeout(Duration::from_secs(10), room.close()).await;
            });
        }
    }
}

/// The application must never request the H264/hardware branch in the opt-in policy.
fn screen_publication_options(
    plan: ScreenPlan,
    hardware_available: bool,
) -> Result<(livekit::options::VideoCodec, VideoEncoderBackend), MediaError> {
    use livekit::options::VideoCodec;
    let selected = plan
        .publication_encoder(hardware_available)
        .ok_or(MediaError::ScreenUnavailable)?;
    #[cfg(feature = "vp8-only-screen")]
    {
        if selected != ScreenEncoder::SoftwareVp8 {
            return Err(MediaError::ScreenUnavailable);
        }
        Ok((VideoCodec::VP8, VideoEncoderBackend::Software))
    }
    #[cfg(not(feature = "vp8-only-screen"))]
    {
        Ok(match selected {
            ScreenEncoder::SoftwareVp8 => (VideoCodec::VP8, VideoEncoderBackend::Software),
            ScreenEncoder::HardwareH264 => (VideoCodec::H264, VideoEncoderBackend::Hardware),
        })
    }
}
#[path = "sfu_health_read.rs"]
mod sfu_health_read;

#[cfg(test)]
mod screen_codec_policy_tests {
    use super::*;
    #[test]
    fn actual_sdk_publish_option_mapping_respects_feature() {
        let plan = ScreenPlan::resolve(ScreenProfile::P1080_30, true);
        let options = screen_publication_options(plan, true).unwrap();
        #[cfg(feature = "vp8-only-screen")]
        assert_eq!(
            options,
            (
                livekit::options::VideoCodec::VP8,
                VideoEncoderBackend::Software
            )
        );
        #[cfg(not(feature = "vp8-only-screen"))]
        assert_eq!(
            options,
            (
                livekit::options::VideoCodec::H264,
                VideoEncoderBackend::Hardware
            )
        );
        let software = ScreenPlan::resolve(ScreenProfile::Auto, false);
        assert_eq!(
            screen_publication_options(software, false).unwrap(),
            (
                livekit::options::VideoCodec::VP8,
                VideoEncoderBackend::Software
            )
        );
    }
}

#[cfg(feature = "isolated-media-evidence")]
#[path = "diagnostic_sfu.rs"]
mod diagnostic_sfu;
#[cfg(feature = "isolated-media-evidence")]
pub use diagnostic_sfu::{DiagnosticMicReceiver, DiagnosticTransportProof};

// Only the private library test harness can inspect these counters. No added
// interface, handler or environment switch exists in the member executable.
#[cfg(all(test, target_os = "linux"))]
#[path = "gui_fixture_witness_test.rs"]
mod gui_fixture_witness;

#[cfg(test)]
mod mixer_subscription_scope_tests {
    use super::*;
    #[test]
    fn editing_one_local_lane_does_not_signal_other_sfu_publications() {
        let before = ParticipantMix::default();
        let voice = ParticipantMix {
            voice_gain: 40,
            ..before
        };
        let both = ParticipantMix {
            stream_muted: true,
            ..voice
        };
        let applies = |old, next, kind, src, retry| mix_edits_source(old, next, kind, src, retry);
        assert!(applies(
            before,
            voice,
            TrackKind::Audio,
            TrackSource::Microphone,
            false
        ));
        assert!(!applies(
            before,
            voice,
            TrackKind::Audio,
            TrackSource::ScreenshareAudio,
            false
        ));
        assert!(!applies(
            voice,
            both,
            TrackKind::Audio,
            TrackSource::Microphone,
            false
        ));
        assert!(applies(
            voice,
            both,
            TrackKind::Audio,
            TrackSource::ScreenshareAudio,
            false
        ));
        assert!(!applies(
            both,
            both,
            TrackKind::Audio,
            TrackSource::Microphone,
            false
        ));
        // A failed native application is genuinely retried even when the intent is unchanged.
        for src in [TrackSource::Microphone, TrackSource::ScreenshareAudio] {
            assert!(applies(both, both, TrackKind::Audio, src, true));
        }
        for retry in [false, true] {
            assert!(!applies(
                before,
                both,
                TrackKind::Video,
                TrackSource::Screenshare,
                retry
            ));
            assert!(!applies(
                before,
                both,
                TrackKind::Audio,
                TrackSource::Unknown,
                retry
            ));
        }
    }
    #[test]
    fn already_wanted_and_attached_only_updates_local_playout() {
        assert!(!needs_positive_subscription(true, true));
        for (wanted, attached) in [(false, false), (true, false), (false, true)] {
            assert!(needs_positive_subscription(wanted, attached));
        }
    }
}
