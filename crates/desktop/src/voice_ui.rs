//! Explicit native SFU voice control. The worker owns the RTC session; mute invalidates queued activation.
use crate::appaudio_ui::AppAudioUi;
use crate::icons::{self, Icon};
use crate::key_settings::SharedPreferences;
use crate::participant_mix_ui::{self, Mix, MixScope, MixerView, ParticipantMixer, StreamAudio};
use crate::platform_ui::{PlatformUi, ScreenFeed};
use crate::safety_control::{
    ALL, APP_AUDIO, AUDIO, SCREEN, SafetyControl, StreamStopReceipt, StreamStopStatus, VIEW,
};
use crate::theme::{self, Palette};
use eframe::egui;
use relayhush_appaudio::{AppAudioSession, AppAudioStatus};
use relayhush_desktop::device_choice::{DeviceChoice, Direction};
use relayhush_desktop::{
    CaptureEpoch, HotkeyPoller, localized_error, localized_notice, tr, tr_format,
};
use relayhush_media::{
    AppAudioListenPermit, AppAudioPermit, AudioDevice, AudioProcessingCapabilities,
    DecodedScreenFrame, LatestScreenFrame, MediaHealth, MuteHandle, QualityLevel, RemoteAppAudio,
    RemoteScreen, ScreenPermit, ScreenPlan, ScreenProfile, ScreenQualityController, ScreenReceiver,
    UnmutePermit, VP8_ONLY_SCREEN, VoiceSession,
};
use relayhush_platform::call_cues::{CallCues, CallState, Confirmation};
use std::{
    collections::{BTreeMap, HashMap},
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};
use tokio::sync::mpsc;

fn screen_profile_label(profile: ScreenProfile) -> &'static str {
    match profile {
        ScreenProfile::Auto => tr("Automatic", "Автоматически"),
        ScreenProfile::P480_15 => tr("480p / 15 fps", "480p / 15 кадр/с"),
        ScreenProfile::P720_30 => tr("720p / 30 fps", "720p / 30 кадр/с"),
        ScreenProfile::P1080_30 => tr("1080p / 30 fps", "1080p / 30 кадр/с"),
    }
}

#[derive(Clone, Copy)]
struct OutputCommand {
    on: bool,
    before: CallState,
    session: u64,
    intent: relayhush_media::OutputIntent,
}
impl OutputCommand {
    fn stamp(self) -> (u64, u64) {
        (self.session, self.intent.sequence())
    }
    fn into_command(self) -> Command {
        Command::UserDeafen(self.on, self.before, self.session, self.intent)
    }
}
/// A full ordinary command queue must never turn deafen into leaving the call.
/// Keep the newest per-session output intent in a separate bounded wake slot.
#[derive(Clone)]
struct OutputCommands(tokio::sync::watch::Sender<Option<OutputCommand>>);
impl OutputCommands {
    fn send(&self, action: OutputCommand) -> bool {
        if self.0.is_closed() {
            return false;
        }
        self.0.send_if_modified(|out| {
            if out.is_some_and(|p| p.stamp() >= action.stamp()) {
                return false;
            }
            *out = Some(action);
            true
        });
        !self.0.is_closed()
    }
}
async fn next_call_command(
    rx: &mut mpsc::Receiver<Command>,
    output: &mut tokio::sync::watch::Receiver<Option<OutputCommand>>,
) -> Option<Command> {
    tokio::select! {biased;
        changed=output.changed()=>{if changed.is_ok(){output.borrow_and_update().as_ref().copied().map(OutputCommand::into_command)}else{rx.recv().await}},
        other=rx.recv()=>other,
    }
}
enum Command {
    Connect(
        String,
        String,
        u64,
        Vec<(String, relayhush_media::ParticipantMix)>,
        crate::Attempt,
    ),
    Unmute(UnmutePermit),
    Mute,
    UserMute(CallState, u64),
    UserUnmute(UnmutePermit, CallState, u64),
    UserDeafen(bool, CallState, u64, relayhush_media::OutputIntent),
    Device(Direction, String, u64),
    Share(ScreenFeed, ScreenProfile, bool, ScreenPermit),
    AppAudio(AppAudioSession, AppAudioPermit),
    StopAppAudio,
    AppListen(String, AppAudioListenPermit, u64),
    AudioProcessing(bool, bool, bool),
    StopShare,
    Watch(String, ScreenPermit, u64),
    StopWatch,
    ParticipantMix(String, Mix, u64),
    Stop,
}
#[derive(Default, Clone)]
struct State {
    connected: bool,
    muted: bool,
    deafened: bool,
    awaiting_hearing: bool,
    pending: bool,
    error: Option<String>,
    inputs: Vec<AudioDevice>,
    outputs: Vec<AudioDevice>,
    device_choice: DeviceChoice,
    guard: Option<MuteHandle>,
    session_epoch: Option<u64>,
    sharing: bool,
    screens: Vec<RemoteScreen>,
    watching: bool,
    view_outcome: Option<(u64, bool)>,
    participants: Vec<String>,
    speakers: std::collections::BTreeMap<Option<i64>, Instant>,
    mix_acks: Vec<(String, Mix, bool, u64)>,
    noise: String,
    hardware_video: bool,
    plan: Option<ScreenPlan>,
    health: MediaHealth,
    app_tracks: Vec<RemoteAppAudio>,
    app_listening: Option<String>,
    app_listen_ack: Option<(AppAudioListenPermit, bool, u64)>,
    app_sharing: bool,
    app_source: Option<relayhush_appaudio::PcmSource>,
    screen_feed: Option<ScreenFeed>,
    processing: Option<AudioProcessingCapabilities>,
}
struct ActiveShare {
    feed: ScreenFeed,
    permit: ScreenPermit,
    controller: ScreenQualityController,
    started: bool,
    require_hardware: bool,
    frames: LatestScreenFrame<relayhush_platform::Frame>,
}
impl ActiveShare {
    fn plan(&self) -> ScreenPlan {
        self.controller.current()
    }
}
enum PendingStreamAction {
    Starting {
        sid: String,
        permit: AppAudioListenPermit,
        epoch: u64,
    },
    Stopping {
        sid: String,
        receipt: StreamStopReceipt,
        epoch: u64,
    },
}
pub struct VoiceUi {
    output_commands: OutputCommands,
    tx: mpsc::Sender<Command>,
    state: Arc<Mutex<State>>,
    epoch: Arc<CaptureEpoch>,
    prefs: SharedPreferences,
    running: Arc<std::sync::atomic::AtomicBool>,
    feed: Option<ScreenFeed>,
    remote: Arc<Mutex<Option<(u64, DecodedScreenFrame)>>>,
    watch_epoch: Arc<CaptureEpoch>,
    watch_active: Option<u64>,
    safety: SafetyControl,
    authorized: Arc<Mutex<Instant>>,
    remote_texture: Option<egui::TextureHandle>,
    profile: ScreenProfile,
    hardware_only: bool,
    appaudio: AppAudioUi,
    #[cfg(feature = "gpui-shell")]
    listed_process_epoch: Option<u64>,
    hardware_aec: bool,
    hardware_ns: bool,
    hardware_agc: bool,
    pending_mix: HashMap<String, Mix>,
    mix_error: bool,
    stream_action: Option<PendingStreamAction>,
}
impl VoiceUi {
    pub fn new(ctx: crate::service_ui::ServiceUi, prefs: SharedPreferences) -> Self {
        CallCues::new().set_enabled(
            prefs
                .lock()
                .unwrap_or_else(|e| e.into_inner())
                .call_feedback_sounds,
        );
        let (tx, mut rx) = mpsc::channel(8);
        let (output_tx, mut output_rx) = tokio::sync::watch::channel(None);
        let output_commands = OutputCommands(output_tx);
        let key_output = output_commands.clone();
        let state = Arc::new(Mutex::new(State {
            muted: true,
            ..Default::default()
        }));
        let shared = state.clone();
        let epoch = Arc::new(CaptureEpoch::default());
        let epochs = epoch.clone();
        let remote = Arc::new(Mutex::new(None));
        let remote_worker = remote.clone();
        let watch_epoch = Arc::new(CaptureEpoch::default());
        let watch_worker = watch_epoch.clone();
        let authorized = Arc::new(Mutex::new(Instant::now()));
        let auth_worker = authorized.clone();
        let safety = SafetyControl::new();
        let running = Arc::new(std::sync::atomic::AtomicBool::new(true));
        let key_running = running.clone();
        let key_state = Arc::downgrade(&state);
        let key_tx = tx.clone();
        let key_safety = safety.clone();
        let key_prefs = prefs.clone();
        let key_ctx = ctx.clone();
        std::thread::spawn(move || {
            let mut poll = HotkeyPoller::default();
            let mut last_session = None;
            let mut previous_ptt = false;
            while key_running.load(std::sync::atomic::Ordering::Acquire)
                && let Some(state) = key_state.upgrade()
            {
                let (connected, deafened, muted, session_epoch, guard, app_source, screen_feed) = {
                    let s = state.lock().unwrap_or_else(|e| e.into_inner());
                    (
                        s.connected,
                        s.deafened,
                        s.muted,
                        s.session_epoch,
                        s.guard.clone(),
                        s.app_source.clone(),
                        s.screen_feed.clone(),
                    )
                };
                let p = *key_prefs.lock().unwrap_or_else(|e| e.into_inner());
                let active = connected && guard.is_some() && session_epoch.is_some();
                if last_session != session_epoch || p.push_to_talk != previous_ptt {
                    if (relayhush_desktop::ptt_transition_requires_mute(
                        previous_ptt,
                        p.push_to_talk,
                    ) || (last_session != session_epoch && p.push_to_talk))
                        && let Some(g) = guard.clone()
                    {
                        key_safety.request(g, AUDIO);
                        let _ = key_tx.try_send(Command::Mute);
                    }
                    poll = Default::default();
                    last_session = session_epoch;
                    previous_ptt = p.push_to_talk;
                }
                let events = poll.sample(p.hotkeys, active && !p.hotkey_capture, |key| {
                    relayhush_platform::key_down(key).ok()
                });
                if let Some(g) = guard.clone() {
                    let commands =
                        relayhush_desktop::hotkey_commands(events, p.push_to_talk, muted, deafened);
                    let before = CallState { muted, deafened };
                    if let Some(mute) = commands.microphone {
                        if mute {
                            key_safety.request(g.clone(), AUDIO);
                            let command = match (commands.user_microphone, session_epoch) {
                                (true, Some(id)) => Command::UserMute(before, id),
                                _ => Command::Mute,
                            };
                            let _ = key_tx.try_send(command);
                        } else if let Ok(permit) = g.request_unmute() {
                            let command = match (commands.user_microphone, session_epoch) {
                                (true, Some(id)) => Command::UserUnmute(permit, before, id),
                                _ => Command::Unmute(permit),
                            };
                            if key_tx.try_send(command).is_err() {
                                key_safety.request(g.clone(), AUDIO);
                            }
                        }
                    }
                    if let Some(next) = commands.deafen {
                        let intent = key_safety.output_intent(g.clone(), next);
                        if !session_epoch.zip(intent).is_some_and(|(id, action)| {
                            key_output.send(OutputCommand {
                                on: next,
                                before,
                                session: id,
                                intent: action,
                            })
                        }) {
                            key_safety.request(g.clone(), ALL);
                        }
                    }
                    if commands.stop_share {
                        if let Some(feed) = &screen_feed {
                            feed.stop();
                        }
                        if let Some(source) = &app_source {
                            source.stop();
                        }
                        key_safety.request(g.clone(), SCREEN | APP_AUDIO);
                        let _ = key_tx.try_send(Command::StopShare);
                        let _ = key_tx.try_send(Command::StopAppAudio);
                    }
                    if events.iter().any(|e| e.pressed || e.released) {
                        key_ctx.request_repaint();
                    }
                }
                drop(state);
                std::thread::sleep(Duration::from_millis(if active { 20 } else { 250 }));
            }
        });
        let watchdog_safety = safety.clone();
        let watchdog_epoch = epoch.clone();
        let watchdog_auth = authorized.clone();
        let watchdog_state = Arc::downgrade(&state);
        let watchdog_ctx = ctx.clone();
        // Independent of the async media command loop: a stalled SDK operation must not preserve authorization.
        std::thread::spawn(move || {
            while let Some(state) = watchdog_state.upgrade() {
                let expired = watchdog_auth
                    .lock()
                    .is_ok_and(|at| at.elapsed() > Duration::from_secs(40));
                if expired {
                    let item = state.lock().ok().and_then(|mut q| {
                        let id = q.session_epoch?;
                        if !watchdog_epoch.current(id) {
                            return None;
                        }
                        let guard = q.guard.take()?;
                        if let Some(feed) = q.screen_feed.take() {
                            feed.stop();
                        }
                        if let Some(source) = q.app_source.take() {
                            source.stop();
                        }
                        q.session_epoch = None;
                        q.connected = false;
                        q.muted = true;
                        q.pending = false;
                        q.watching = false;
                        q.sharing = false;
                        q.error = Some("Voice stopped: authorization timeout".into());
                        Some(guard)
                    });
                    if let Some(g) = item {
                        watchdog_epoch.cancel();
                        watchdog_safety.request(g, ALL);
                        watchdog_ctx.request_repaint();
                    }
                }
                drop(state);
                std::thread::sleep(Duration::from_millis(250));
            }
        });
        let cue_prefs = prefs.clone();
        std::thread::spawn(move || {
            let Ok(runtime) = tokio::runtime::Builder::new_current_thread()
                .enable_all()
                .build()
            else {
                return;
            };
            runtime.block_on(async move {
                let mut session: Option<(VoiceSession, u64)> = None;
                let mut confirmation = Confirmation::default();
                let cues = CallCues::new();
                let mut share:Option<ActiveShare>=None;
                let mut app_audio:Option<(AppAudioSession,AppAudioPermit,bool)>=None;
                let mut receiver: Option<(ScreenReceiver, u64, Instant)> = None;
                loop {
                    if session.as_ref().is_some_and(|(_, id)| {
                        !epochs.current(*id)
                            || auth_worker
                                .lock()
                                .is_ok_and(|at| at.elapsed() > Duration::from_secs(40))
                    }) && let Some((s, _)) = session.take()
                    {
                        if let Some(active)=share.take(){active.feed.stop();}
                        app_audio.take();
                        receiver.take();
                        let _ = s.disconnect().await;
                        if let Ok(mut q) = shared.lock() {
                            q.connected = false;
                            q.muted = true;
                            q.pending = false;
                            q.watching = false;
                            q.sharing = false;
                            q.guard = None;
                            q.session_epoch = None;
                            q.error = Some("Voice stopped: authorization expired or ended".into());
                        }
                        ctx.request_repaint();
                    }
                    let cmd = if session.is_some() {
                        match tokio::time::timeout(
                            Duration::from_millis(if app_audio.is_some(){8}else if share.is_some() || receiver.is_some() {
                                20
                            } else {
                                125
                            }),
                            next_call_command(&mut rx,&mut output_rx),
                        )
                        .await
                        {
                            Ok(c) => c,
                            Err(_) => {
                                if let Some((s, id)) = &mut session {
                                    confirmation.observe(*id, CallState { muted: s.is_muted(), deafened: s.is_deafened() });
                                    let mut share_error=None;
                                    let mut ended=false;
                                    // This is a nonblocking observation. A missing SDK callback
                                    // must not stall this same loop's controls, PCM or video frames.
                                    if let Some(health) = s.poll_media_health() {
                                        shared.lock().unwrap_or_else(|e| e.into_inner()).health = health.clone();
                                        if let Some(active) = &mut share && active.started {
                                            let severe = health.audio.loss_fraction.is_some_and(|v| v >= 0.12)
                                                || health.audio.rtt_ms.is_some_and(|v| v >= 500.0);
                                            if (severe && active.plan().level() == QualityLevel::P480_15)
                                                || (active.require_hardware && health.screen.encoder_hardware == Some(false)) {
                                                ended = true;
                                                share_error = Some("Video paused to protect voice / hardware-only constraint".into());
                                            } else if let Some(next) = active.controller.observe(&health) {
                                                if active.feed.active() {
                                                    match s.mute_handle().request_screen_share() {
                                                        Ok(permit) => {
                                                            active.permit = permit;
                                                            match s.start_screen_share_with_plan(next, permit).await {
                                                                Ok(_) if active.feed.active() => {
                                                                    active.controller.commit_transition(next);
                                                                }
                                                                _ => {
                                                                    ended = true;
                                                                    share_error = Some("Could not apply same-source quality transition".into());
                                                                }
                                                            }
                                                        }
                                                        Err(_) => ended = true,
                                                    }
                                                } else {
                                                    ended = true;
                                                }
                                            }
                                        }
                                        ctx.request_repaint();
                                    }
                                    if let Some(active)=&mut share {
                                        if !active.feed.active()||!s.is_connected(){ended=true;}
                                        else if !ended {
                                            if let Some(frame)=active.feed.take(){active.frames.replace(frame);}
                                            if active.frames.has_pending() {
                                            let mut plan=active.plan();if !active.started {
                                                match s.start_screen_share_with_plan(plan,active.permit).await {
                                                    Ok(_) => active.started=true,
                                                    Err(_) if !active.require_hardware&&plan.hardware_preferred()&&active.feed.active()=>{
                                                        active.controller=ScreenQualityController::new(plan.profile(),false);plan=active.plan();
                                                        match s.mute_handle().request_screen_share(){Ok(p)=>{active.permit=p;match s.start_screen_share_with_plan(plan,p).await {Ok(_)=>active.started=true,Err(e)=>{ended=true;share_error=Some(e.to_string());}}},Err(e)=>{ended=true;share_error=Some(e.to_string());}}
                                                    },Err(e)=>{ended=true;share_error=Some(e.to_string());}
                                                }
                                            }
                                            if !ended&&active.feed.active()&&active.started {
                                                let geometry=active.plan().geometry();let interval=Duration::from_secs_f64(1.0/f64::from(geometry.fps()));
                                                let permit=active.permit;
                                                let result=active.frames.deliver(Instant::now(),interval,|captured| {
                                                    if !active.feed.active(){return Err(relayhush_media::MediaError::ScreenUnavailable);}
                                                    if captured.width==geometry.width()&&captured.height==geometry.height(){
                                                        s.push_screen_bgra(permit,&captured.bgra,captured.width*4)
                                                    }else{
                                                        let fitted=relayhush_desktop::letterbox_bgra(captured,geometry.width(),geometry.height())
                                                            .map_err(|_| relayhush_media::MediaError::InvalidScreenFrame)?;
                                                        if !active.feed.active(){return Err(relayhush_media::MediaError::ScreenUnavailable);}
                                                        s.push_screen_bgra(permit,&fitted.bgra,fitted.width*4)
                                                    }
                                                });
                                                if let Err(e)=result {share_error=Some(e.to_string());ended=true;}
                                            }else{ended=true;}
                                            }
                                        }
                                    }
                                    if ended {if let Some(active)=share.take(){active.feed.stop();}app_audio.take();let _=s.mute_handle().stop_app_audio_now();let _=s.stop_app_audio().await;let _=s.mute_handle().stop_screen_now();let _=s.stop_screen_share().await;}
                                    let mut stop_app=false;
                                    if let Some((session,permit,started))=&mut app_audio {
                                        let source=session.source();let status=source.status();
                                        if ended||!share.as_ref().is_some_and(|v|v.started&&v.feed.active())||!matches!(status,AppAudioStatus::Starting|AppAudioStatus::Running){stop_app=true;}
                                        else if status==AppAudioStatus::Running {
                                            if !*started{match s.start_app_audio_with_permit(*permit).await{Ok(_)=>*started=true,Err(e)=>{share_error=Some(e.to_string());stop_app=true;}}}
                                            if *started && !stop_app {
                                                for _ in 0..2 {
                                                    if source.status() != AppAudioStatus::Running { stop_app = true; break; }
                                                    let Some((frame, latest_start)) = source.next_with_deadline() else { break; };
                                                    let origin = source.clone();
                                                    if s.push_selected_app_audio_pcm(*permit, frame.into_samples(), latest_start,
                                                        move || origin.status() == AppAudioStatus::Running).await.is_err() {
                                                        stop_app = true;
                                                        break;
                                                    }
                                                }
                                            }
                                        }
                                    }
                                    if stop_app && let Some((_, ended_permit, _)) = app_audio.take() {
                                        let _ = s.stop_app_audio_with_permit(ended_permit).await;
                                    }
                                    let mut clear_receiver = false;
                                    if let Some((r, generation, last)) = &mut receiver {
                                        if !watch_worker.current(*generation)
                                            || last.elapsed() > Duration::from_secs(5)
                                            || !s.is_connected()
                                        {
                                            clear_receiver = true;
                                        } else {
                                            match tokio::time::timeout(
                                                Duration::from_millis(4),
                                                r.next_frame(),
                                            )
                                            .await
                                            {
                                                Ok(Ok(Some(frame)))
                                                    if watch_worker.current(*generation) =>
                                                {
                                                    *last = Instant::now();
                                                    if let Ok(mut slot) = remote_worker.lock() {
                                                        *slot = Some((*generation, frame));
                                                    }
                                                    ctx.request_repaint();
                                                }
                                                Ok(_) => clear_receiver = true,
                                                Err(_) => {}
                                            }
                                        }
                                    }
                                    if clear_receiver {
                                        receiver.take();
                                        if let Ok(mut slot) = remote_worker.lock() {
                                            *slot = None;
                                        }
                                        ctx.request_repaint();
                                    }
                                    let mut q = shared.lock().unwrap_or_else(|e| e.into_inner());
                                    let before =
                                        (q.connected, q.muted, q.deafened, q.sharing, q.watching);
                                    q.connected = s.is_connected();
                                    let local = s.local_voice_state();
                                    q.muted = local.muted;
                                    q.deafened = local.deafened;
                                    let hearing = local.awaiting_hearing;
                                    let hearing_changed = q.awaiting_hearing != hearing;
                                    q.awaiting_hearing = hearing;
                                    q.sharing =
                                        share.as_ref().is_some_and(|active|active.started);
                                    q.watching = receiver.is_some();q.plan=share.as_ref().map(ActiveShare::plan);q.app_sharing=app_audio.as_ref().is_some_and(|(_,_,started)|*started);q.app_source=app_audio.as_ref().map(|(process,_,_)|process.source());if let Some(active)=&share{q.screen_feed=Some(active.feed.clone());}else if q.screen_feed.as_ref().is_some_and(|feed|!feed.active()){q.screen_feed=None;}let app_tracks=s.available_app_audio();let stream_changed=q.app_tracks!=app_tracks||q.app_listening!=s.listening_app_audio();q.app_tracks=app_tracks;q.app_listening=s.listening_app_audio();
                                    let screens = s.available_screens();
                                    let changed = q.screens != screens || stream_changed || hearing_changed;
                                    q.screens = screens;
                                    let participants = s.participants();
                                    let (speaking, voices) = s.speaking();
                                    let speech_changed=q.refresh_speakers(speaking, voices, Instant::now());
                                    let changed = changed || q.participants != participants || speech_changed;
                                    q.participants = participants;
                                    q.noise = s.active_noise_processing();
                                    if let Some(e) = share_error {
                                        q.error = Some(e);
                                    }
                                    if changed
                                        || before
                                            != (
                                                q.connected,
                                                q.muted,
                                                q.deafened,
                                                q.sharing,
                                                q.watching,
                                            )
                                    {
                                        ctx.request_repaint();
                                    }
                                }
                                continue;
                            }
                        }
                    } else {
                        next_call_command(&mut rx,&mut output_rx).await
                    };
                    let Some(cmd) = cmd else {
                        break;
                    };
                    let mut error = None;
                    match cmd {
                        Command::Connect(url, token, id, initial, attempt) => {
                            if !epochs.current(id) {
                                continue;
                            }
                            if let Some((s, _)) = session.take() {
                                let _ = s.disconnect().await;
                            }
                            use relayhush_media::ConnectStage;
                            let progress = |step| {
                                attempt.set(match step {
                                    ConnectStage::Audio => crate::Stage::Audio,
                                    ConnectStage::Signaling => crate::Stage::Signaling,
                                });
                                ctx.request_repaint();
                            };
                            match VoiceSession::connect_with_progress(&url, &token, initial, progress).await {
                                Ok(s) if epochs.current(id) => {
                                    attempt.set(crate::Stage::Devices);
                                    ctx.request_repaint();
                                    // Native device enumeration must not hold the UI state lock.
                                    let inputs = s.recording_devices();
                                    let outputs = s.playout_devices();
                                    let hardware_video = s.hardware_video_available();
                                    let processing = s.audio_processing_capabilities();
                                    if !epochs.current(id) {
                                        let _ = s.disconnect().await;
                                        continue;
                                    }
                                    let mut q = shared.lock().unwrap_or_else(|e| e.into_inner());
                                    if !epochs.current(id) {
                                        drop(q);
                                        let _ = s.disconnect().await;
                                        continue;
                                    }
                                    q.guard = Some(s.mute_handle());
                                    q.session_epoch = Some(id);
                                    q.device_choice.begin(id);
                                    q.inputs = inputs;
                                    q.outputs = outputs;
                                    q.hardware_video = hardware_video;
                                    q.processing = Some(processing);
                                    drop(q);
                                    session = Some((s, id));
                                }
                                Ok(s) => {
                                    let _ = s.disconnect().await;
                                }
                                Err(e) => {
                                    if !epochs.current(id) { continue; }
                                    crate::diagnostics::voice::media_error(&e);
                                    error = Some(e.to_string());
                                }
                            }
                        }
                        Command::Stop => {
                            if let Some(active)=share.take(){active.feed.stop();}
                            app_audio.take();
                            receiver.take();
                            if let Ok(mut slot) = remote_worker.lock() {
                                *slot = None;
                            }
                            if let Some((s, _)) = session.take() {
                                let _ = s.disconnect().await;
                            }
                        }
                        other => {
                            if let Some((s, id)) = &mut session
                                && epochs.current(*id)
                            {
                                let r = match other {
                                    Command::Unmute(p) => s.unmute_with_permit(p).await,
                                    Command::Mute => s.set_muted(true).await,
                                    Command::UserMute(before, requested) => {
                                        let current = requested == *id && s.is_connected();
                                        let r = s.set_muted(true).await;
                                        let after = CallState { muted: s.is_muted(), deafened: s.is_deafened() };
                                        if !before.muted && after.muted && before.deafened == after.deafened && confirmation.complete(*id, before, after,
                                            r.is_ok(), current && epochs.current(*id) && s.is_connected()).is_some() {
                                            let enabled = cue_prefs.lock().unwrap_or_else(|e| e.into_inner()).call_feedback_sounds;
                                            cues.confirmed_change(enabled, before, after);
                                        }
                                        r
                                    }
                                    Command::UserUnmute(permit, before, requested) => {
                                        let current = requested == *id && s.is_connected();
                                        let r = if current { s.unmute_with_permit(permit).await } else {
                                            Err(relayhush_media::MediaError::MicrophoneBlocked)
                                        };
                                        let after = CallState { muted: s.is_muted(), deafened: s.is_deafened() };
                                        if before.muted && !after.muted && before.deafened == after.deafened && confirmation.complete(*id, before, after,
                                            r.is_ok(), current && epochs.current(*id) && s.is_connected()).is_some() {
                                            let enabled = cue_prefs.lock().unwrap_or_else(|e| e.into_inner()).call_feedback_sounds;
                                            cues.confirmed_change(enabled, before, after);
                                        }
                                        r
                                    }
                                    Command::UserDeafen(on, before, requested, intent) => {
                                        let current = requested == *id && s.is_connected();
                                        let r = if current { s.set_deafened_with_intent(intent).await } else {
                                            Err(relayhush_media::MediaError::NotConnected)
                                        };
                                        let after = CallState { muted: s.is_muted(), deafened: s.is_deafened() };
                                        if before.deafened != on && after.deafened == on && (!on || after.muted) && confirmation.complete(*id, before, after,
                                            r.is_ok(), current && epochs.current(*id) && s.is_connected()).is_some() {
                                            let enabled = cue_prefs.lock().unwrap_or_else(|e| e.into_inner()).call_feedback_sounds;
                                            cues.confirmed_change(enabled, before, after);
                                        }
                                        r
                                    },
                                    Command::Device(direction, device_id, requested) => {
                                        if requested != *id || !s.is_connected() {
                                            Err(relayhush_media::MediaError::NotConnected)
                                        } else {
                                            let result = match direction {
                                                Direction::Input => s.select_recording_device(&device_id).await,
                                                Direction::Output => s.select_playout_device(&device_id),
                                            };
                                            if let Err(ref cause)=result { crate::diagnostics::voice::media_error(cause); }
                                            if epochs.current(requested) && s.is_connected() {
                                                shared.lock().unwrap_or_else(|e| e.into_inner()).device_choice.ack(
                                                    requested, direction, &device_id, result.is_ok()
                                                );
                                            }
                                            result
                                        }
                                    },
                                    Command::Share(feed,profile,require_hardware,permit)=>{if let Some(old)=share.take(){old.feed.stop();}let hw=s.hardware_video_available();if require_hardware{feed.stop();Err(relayhush_media::MediaError::ScreenUnavailable)}else{share=Some(ActiveShare{feed,permit,controller:ScreenQualityController::new(profile,hw),started:false,require_hardware,frames:LatestScreenFrame::default()});Ok(())}},
                                    Command::StopShare=>{if let Some(active)=share.take(){active.feed.stop();}app_audio.take();let _=s.stop_app_audio().await;s.stop_screen_share().await},
                                    Command::AppAudio(process,permit)=>{if !share.as_ref().is_some_and(|a|a.started&&a.feed.active()){drop(process);Err(relayhush_media::MediaError::AppAudioUnavailable)}else{app_audio=Some((process,permit,false));Ok(())}},
                                    Command::StopAppAudio=>{app_audio.take();s.stop_app_audio().await},
                                    Command::AppListen(track,permit,requested)=>{
                                        let applied=requested==*id && s.is_connected() && s.set_app_audio_listening_with_permit(&track,permit).is_ok();
                                        if let Ok(mut q)=shared.lock(){q.app_listening=s.listening_app_audio();q.app_listen_ack=Some((permit,applied,requested));}
                                        Ok(())
                                    },
                                    Command::AudioProcessing(aec,ns,agc)=>s.request_hardware_audio_processing(aec,ns,agc),
                                    Command::Watch(id, permit, generation) => {
                                        receiver.take();
                                        if let Ok(mut slot) = remote_worker.lock() {
                                            *slot = None;
                                        }
                                        if !watch_worker.current(generation) {
                                            continue;
                                        }
                                        let result = s.open_screen_receiver_with_permit(&id, permit).await;
                                        let current = watch_worker.current(generation);
                                        let accepted = result.is_ok() && current;
                                        let result = match result {
                                            Ok(r) => {
                                                if current {
                                                    receiver = Some((r, generation, Instant::now()));
                                                }
                                                Ok(())
                                            }
                                            Err(e) => Err(e),
                                        };
                                        // A reader must never see a successful ack before the corresponding receiver state.
                                        if let Ok(mut q) = shared.lock() {
                                            q.view_outcome = Some((generation, accepted));
                                            q.watching = receiver.is_some();
                                        }
                                        result
                                    }
                                    Command::ParticipantMix(identity, mix, requested) => {
                                        let applied=requested==*id && s.is_connected() && s.set_participant_mix(&identity,mix.into()).is_ok();
                                        if let Ok(mut q)=shared.lock() {
                                            // Bounded queue; one edit per visible participant, no continuous slider events.
                                            if q.mix_acks.len()<64 {q.mix_acks.push((identity,mix,applied,requested));}
                                        }
                                        Ok(())
                                    }
                                    Command::StopWatch => {
                                        receiver.take();
                                        if let Ok(mut slot) = remote_worker.lock() {
                                            *slot = None;
                                        }
                                        Ok(())
                                    }
                                    _ => unreachable!(),
                                };
                                if let Err(e) = r {
                                    error = Some(e.to_string());
                                }
                            }
                        }
                    }
                    let mut q = shared.lock().unwrap_or_else(|e| e.into_inner());
                    q.pending = false;
                    q.error = error;
                    q.sharing = share.as_ref().is_some_and(|active|active.started);q.plan=share.as_ref().map(ActiveShare::plan);q.app_sharing=app_audio.as_ref().is_some_and(|(_,_,started)|*started);q.app_source=app_audio.as_ref().map(|(process,_,_)|process.source());if let Some(active)=&share{q.screen_feed=Some(active.feed.clone());}else if q.screen_feed.as_ref().is_some_and(|feed|!feed.active()){q.screen_feed=None;}
                    q.watching = receiver.is_some();
                    if let Some((s, id)) = &session {
                        q.connected = epochs.current(*id) && s.is_connected();
                        let local=s.local_voice_state();
                        if q.muted != local.muted { q.health.audio=Default::default(); }
                        q.muted = local.muted;
                        q.deafened = local.deafened;
                        q.awaiting_hearing = local.awaiting_hearing;
                        confirmation.observe(*id, CallState { muted: q.muted, deafened: q.deafened });
                    } else {
                        q.connected = false;
                        q.muted = true;
                        q.deafened = false;
                        q.awaiting_hearing = false;
                        q.guard = None;
                        q.session_epoch = None;
                        q.device_choice.clear();
                        q.inputs.clear();
                        q.outputs.clear();
                        q.screens.clear();
                        q.view_outcome = None;
                        q.participants.clear();
                        q.speakers.clear();
                        q.mix_acks.clear();
                        q.noise.clear();q.app_tracks.clear();q.app_listening=None;q.app_listen_ack=None;q.processing=None;q.hardware_video=false;q.health=MediaHealth::default();
                    }
                    drop(q);
                    ctx.request_repaint();
                }
                if let Some((s, _)) = session.take() {
                    let _ = s.disconnect().await;
                }
            });
        });
        Self {
            output_commands,
            tx,
            state,
            epoch,
            prefs,
            running,
            feed: None,
            remote,
            watch_epoch,
            watch_active: None,
            safety,
            authorized,
            remote_texture: None,
            profile: ScreenProfile::Auto,
            hardware_only: false,
            appaudio: AppAudioUi::default(),
            #[cfg(feature = "gpui-shell")]
            listed_process_epoch: None,
            hardware_aec: false,
            hardware_ns: false,
            hardware_agc: false,
            pending_mix: HashMap::new(),
            mix_error: false,
            stream_action: None,
        }
    }
    fn send(&self, c: Command) -> bool {
        self.tx.try_send(c).is_ok()
    }
    pub fn refresh_auth(&self) {
        if let Ok(mut at) = self.authorized.lock() {
            *at = Instant::now();
        }
    }
    pub fn worker_closed(&self) -> bool {
        self.tx.is_closed()
    }
    pub fn connect(
        &mut self,
        url: String,
        token: String,
        initial: Vec<(String, relayhush_media::ParticipantMix)>,
        attempt: crate::Attempt,
    ) {
        self.refresh_auth();
        self.stop();
        let id = self.epoch.next();
        if let Ok(mut q) = self.state.lock() {
            q.pending = true;
            q.error = None;
        }
        if !self.send(Command::Connect(url, token, id, initial, attempt)) {
            self.stop();
            if let Ok(mut q) = self.state.lock() {
                q.error = Some("Voice worker busy".into());
            }
        }
    }
    pub fn stop(&mut self) {
        if let Ok(mut q) = self.state.lock() {
            q.speakers.clear();
        }
        self.pending_mix.clear();
        self.mix_error = false;
        self.stream_action = None;
        self.stop_screen();
        self.stop_view();
        self.epoch.cancel();
        if let Ok(mut s) = self.state.lock() {
            if let Some(g) = s.guard.take() {
                self.safety.request(g, ALL);
            }
            s.session_epoch = None;
            s.connected = false;
            s.error = None;
            s.muted = true;
            s.pending = false;
            s.deafened = false;
            s.awaiting_hearing = false;
            s.device_choice.clear();
            s.inputs.clear();
            s.outputs.clear();
            s.mix_acks.clear();
            s.app_listening = None;
            s.app_listen_ack = None;
        }
        self.send(Command::Stop);
    }
    fn mute(&mut self) {
        if let Ok(mut s) = self.state.lock() {
            if let Some(g) = s.guard.clone() {
                self.safety.request(g, AUDIO);
            }
            s.muted = true;
        }
        self.send(Command::Mute);
    }
    pub(super) fn user_toggle_mic(&mut self) {
        let command = self.state.lock().ok().and_then(|mut s| {
            let id = s.session_epoch?;
            if !s.connected || s.deafened {
                return None;
            }
            let before = CallState {
                muted: s.muted,
                deafened: s.deafened,
            };
            let g = s.guard.clone()?;
            if s.muted {
                let permit = g.request_unmute().ok()?;
                Some(Command::UserUnmute(permit, before, id))
            } else {
                self.safety.request(g, AUDIO);
                s.muted = true;
                Some(Command::UserMute(before, id))
            }
        });
        if let Some(command) = command
            && !self.send(command)
        {
            self.mute();
        }
    }
    pub(super) fn user_toggle_deafen(&mut self) {
        let command = self.state.lock().ok().and_then(|mut s| {
            let id = s.session_epoch?;
            if !s.connected {
                return None;
            }
            let before = CallState {
                muted: s.muted,
                deafened: s.deafened,
            };
            let intent = self.safety.output_intent(s.guard.clone()?, !s.deafened)?;
            if !s.deafened {
                s.muted = true;
            }
            Some(OutputCommand {
                on: !s.deafened,
                before,
                session: id,
                intent,
            })
        });
        if let Some(command) = command
            && !self.output_commands.send(command)
        {
            // No RTC worker remains to service this session. This is not the
            // commonplace case of a full queue; ordinary saturation is harmless.
            self.stop();
        }
    }
    pub fn is_sharing_requested(&self) -> bool {
        self.feed.as_ref().is_some_and(ScreenFeed::active)
    }
    pub fn hud_status(&self) -> Option<relayhush_platform::OverlayStatus> {
        let s = self.state.lock().ok()?;
        if !s.connected {
            return None;
        }
        Some(relayhush_platform::OverlayStatus::from_receipt(
            CallState {
                muted: s.muted,
                deafened: s.deafened,
            },
            s.health.audio.audio_level.is_some_and(|level| level > 0.02),
            s.sharing,
        ))
    }
    pub fn state(&self) -> (bool, bool, Option<String>) {
        let s = self.state.lock().unwrap_or_else(|e| e.into_inner());
        (s.connected, s.pending, s.error.clone())
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_devices(&self, d: Direction) -> Vec<(AudioDevice, bool)> {
        let Ok(s) = self.state.lock() else {
            return vec![];
        };
        if !s.connected || !s.session_epoch.is_some_and(|e| self.epoch.current(e)) {
            return vec![];
        }
        let devices = match d {
            Direction::Input => &s.inputs,
            Direction::Output => &s.outputs,
        };
        devices
            .iter()
            .cloned()
            .map(|dev| {
                let yes = s.device_choice.selected(d) == Some(&dev.id);
                (dev, yes)
            })
            .collect()
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_device(&mut self, d: Direction, id: String, epoch: u64) {
        if self.shell_session() != Some(epoch)
            || !self
                .shell_devices(d)
                .iter()
                .any(|(x, selected)| x.id == id && !selected)
        {
            return;
        }
        if d == Direction::Input
            && let Ok(s) = self.state.lock()
            && let Some(g) = s.guard.clone()
        {
            self.safety.request(g, AUDIO);
        }
        if !self.send(Command::Device(d, id, epoch))
            && let Ok(mut s) = self.state.lock()
            && s.session_epoch == Some(epoch)
        {
            s.error = Some("Voice worker busy".into());
        }
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_processing(
        &self,
    ) -> (String, Option<AudioProcessingCapabilities>, [bool; 3]) {
        let Ok(s) = self.state.lock() else {
            return (String::new(), None, [false; 3]);
        };
        (
            s.noise.clone(),
            s.processing,
            [self.hardware_aec, self.hardware_ns, self.hardware_agc],
        )
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_noise(&mut self, index: usize, epoch: u64) {
        if self.shell_session() != Some(epoch) {
            return;
        }
        let (_, Some(c), _) = self.shell_processing() else {
            return;
        };
        match index {
            0 if c.hardware_aec => self.hardware_aec = !self.hardware_aec,
            1 if c.hardware_ns => self.hardware_ns = !self.hardware_ns,
            2 if c.hardware_agc => self.hardware_agc = !self.hardware_agc,
            _ => return,
        };
        self.mute();
        self.send(Command::AudioProcessing(
            self.hardware_aec && c.hardware_aec,
            self.hardware_ns && c.hardware_ns,
            self.hardware_agc && c.hardware_agc,
        ));
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_session(&self) -> Option<u64> {
        let s = self.state.lock().ok()?;
        s.session_epoch
            .filter(|e| s.connected && self.epoch.current(*e))
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_speaking(&self, remote: Option<i64>) -> bool {
        self.state.lock().is_ok_and(|s| {
            s.connected
                && s.session_epoch.is_some_and(|id| self.epoch.current(id))
                && (remote.is_some() || !s.muted)
                && s.speakers
                    .get(&remote)
                    .is_some_and(|at| at.elapsed() < Duration::from_millis(600))
        })
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_roster(&self) -> Vec<(i64, bool)> {
        let Ok(s) = self.state.lock() else {
            return vec![];
        };
        if !s.connected || s.session_epoch.is_none_or(|e| !self.epoch.current(e)) {
            return vec![];
        }
        s.participants
            .iter()
            .filter_map(|identity| {
                participant_mix_ui::remote_user(identity)
                    .map(|id| (id, self.pending_mix.contains_key(identity)))
            })
            .take(64)
            .collect()
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_mix(&mut self, id: i64, epoch: u64, mix: Mix) {
        if self.shell_session() != Some(epoch) || self.pending_mix.len() >= 64 {
            return;
        }
        let who = {
            let Ok(s) = self.state.lock() else { return };
            let mut matching = s
                .participants
                .iter()
                .filter(|identity| participant_mix_ui::remote_user(identity) == Some(id));
            let Some(who) = matching.next().cloned() else {
                return;
            };
            if matching.next().is_some() {
                return;
            }
            who
        };
        if self.pending_mix.contains_key(&who) {
            return;
        }
        if self.send(Command::ParticipantMix(who.clone(), mix, epoch)) {
            self.pending_mix.insert(who, mix);
        } else {
            self.mix_error = true;
        }
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_tracks(
        &self,
    ) -> (Vec<RemoteScreen>, Vec<(RemoteAppAudio, StreamAudio)>, bool) {
        let Ok(s) = self.state.lock() else {
            return (vec![], vec![], false);
        };
        if !s.connected || s.session_epoch.is_none_or(|e| !self.epoch.current(e)) {
            return (vec![], vec![], false);
        }
        (
            s.screens.clone(),
            s.app_tracks
                .iter()
                .map(|t| (t.clone(), self.stream_audio_status(&s, &t.track_sid)))
                .collect(),
            self.watch_active.is_some(),
        )
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_listen(
        &mut self,
        ctx: &crate::service_ui::ServiceUi,
        sid: String,
        epoch: u64,
        on: bool,
    ) {
        if self.shell_session() == Some(epoch)
            && self
                .state
                .lock()
                .is_ok_and(|s| s.app_tracks.iter().any(|t| t.track_sid == sid))
        {
            self.request_stream_audio_action(ctx, sid, on);
        }
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_watch(&mut self, sid: String, epoch: u64) -> bool {
        if self.shell_session() != Some(epoch) {
            return false;
        }
        let permit = self.state.lock().ok().and_then(|s| {
            s.screens
                .iter()
                .any(|t| t.track_sid == sid)
                .then(|| s.guard.as_ref().map(|g| g.request_screen_view()))
                .flatten()
        });
        if let Some(permit) = permit {
            // New explicit consent replaces the old viewing permit. Old frames
            // and queued starts become obsolete before the worker unsubscribes.
            let generation = self.watch_epoch.next();
            self.watch_active = Some(generation);
            if let Ok(mut slot) = self.remote.lock() {
                *slot = None;
            }
            if self.send(Command::Watch(sid, permit, generation)) {
                return true;
            }
            self.stop_view();
        }
        false
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_view_ended(&self) -> bool {
        let Some(generation) = self.watch_active else {
            return true;
        };
        self.state.lock().map_or(true, |s| {
            s.view_outcome
                .is_some_and(|(id, accepted)| id == generation && (!accepted || !s.watching))
        })
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_sharing_live(&self) -> bool {
        self.state.lock().is_ok_and(|s| {
            s.connected && s.sharing && s.session_epoch.is_some_and(|e| self.epoch.current(e))
        })
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_frames(&mut self) -> (Option<u64>, Option<relayhush_platform::Frame>) {
        let Some(view) = self.watch_active.filter(|id| self.watch_epoch.current(*id)) else {
            return (None, None);
        };
        if !self.state.lock().is_ok_and(|s| {
            s.connected && s.watching && s.session_epoch.is_some_and(|e| self.epoch.current(e))
        }) {
            return (None, None);
        }
        let frame = self
            .remote
            .lock()
            .ok()
            .and_then(|mut slot| slot.take())
            .and_then(|(id, f)| {
                (id == view && self.watch_epoch.current(id))
                    .then(|| relayhush_platform::Frame::new(f.width, f.height, f.bgra).ok())
                    .flatten()
            });
        (Some(view), frame)
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_tick(&mut self, ctx: &crate::service_ui::ServiceUi) {
        self.sync_stream_action(ctx);
        if self.feed.as_ref().is_some_and(|f| !f.active()) {
            self.stop_screen();
        }
        if self.appaudio.active() && !self.state.lock().is_ok_and(|s| s.connected && s.sharing) {
            self.stop_app_audio();
        }
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_processes(
        &mut self,
    ) -> (bool, Vec<relayhush_appaudio::ProcessTarget>, bool, bool) {
        let allowed = self.state.lock().is_ok_and(|s| {
            s.connected && s.sharing && s.session_epoch.is_some_and(|e| self.epoch.current(e))
        });
        let (pending, targets) = self.appaudio.shell_targets();
        (
            pending,
            if allowed
                && self.listed_process_epoch.is_some()
                && self.listed_process_epoch == self.shell_session()
            {
                targets
            } else {
                vec![]
            },
            allowed,
            self.appaudio.active(),
        )
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_process_list(&mut self, ctx: &crate::service_ui::ServiceUi, epoch: u64) {
        if self.shell_session() == Some(epoch) && self.state.lock().is_ok_and(|s| s.sharing) {
            self.listed_process_epoch = Some(epoch);
            self.appaudio.shell_list(ctx);
        }
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_process(&mut self, target: relayhush_appaudio::ProcessTarget, epoch: u64) {
        if self.shell_session() != Some(epoch) || self.listed_process_epoch != Some(epoch) {
            return;
        }
        let permit = self.state.lock().ok().and_then(|s| {
            s.sharing
                .then(|| s.guard.as_ref()?.request_app_audio().ok())
                .flatten()
        });
        if let Some(permit) = permit
            && let Some(process) = self.appaudio.shell_start(&target)
            && !self.send(Command::AppAudio(process, permit))
        {
            self.stop_app_audio();
        }
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_process_stop(&mut self) {
        self.stop_app_audio();
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_waiting_for_voice(&self) -> bool {
        let s = self.state.lock().unwrap_or_else(|e| e.into_inner());
        s.connected && !s.deafened && s.awaiting_hearing
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_state(&self) -> (bool, bool, bool) {
        let s = self.state.lock().unwrap_or_else(|e| e.into_inner());
        (s.muted, s.deafened, s.connected)
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_profile(&self) -> ScreenProfile {
        self.profile
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_quality(&mut self, profile: ScreenProfile) {
        self.profile = profile;
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_publish(&mut self, platform: &PlatformUi) {
        if self.feed.is_none() && self.state().0 && platform.can_share() && !self.hardware_only {
            self.publish_selected(platform);
        }
    }
    fn publish_selected(&mut self, platform: &PlatformUi) {
        let guard = self.state.lock().ok().and_then(|s| s.guard.clone());
        if let Some((feed, _fps)) = platform.begin_share() {
            if let Some(permit) = guard.as_ref().and_then(|g| g.request_screen_share().ok()) {
                if let Ok(mut state) = self.state.lock() {
                    state.screen_feed = Some(feed.clone());
                }
                if self.send(Command::Share(
                    feed.clone(),
                    self.profile,
                    self.hardware_only,
                    permit,
                )) {
                    self.feed = Some(feed);
                } else {
                    feed.stop();
                }
            } else {
                feed.stop();
            }
        }
    }
    pub fn bar(&mut self, ui: &mut egui::Ui) {
        self.sync_stream_action(&crate::service_ui::ServiceUi::from(ui.ctx()));
        if self.feed.as_ref().is_some_and(|f| !f.active()) {
            self.stop_screen();
        }
        let s = self.state.lock().unwrap_or_else(|e| e.into_inner()).clone();
        if s.pending {
            crate::motion::indicator(
                ui,
                tr("Connecting native voice…", "Подключение голосовой связи…"),
            );
        }
        if s.connected {
            ui.colored_label(
                Palette::get(ui).olive,
                tr("● SFU voice", "● Голосовая связь SFU"),
            );
            if self.feed.is_some() {
                ui.colored_label(
                    Palette::get(ui).danger,
                    if s.sharing {
                        tr("● SCREEN LIVE", "● ДЕМОНСТРАЦИЯ АКТИВНА")
                    } else {
                        tr("Preparing screen", "Подготовка экрана")
                    },
                );
                if ui
                    .add(icons::button(
                        ui,
                        Icon::screen(false),
                        tr("Stop sharing", "Остановить демонстрацию"),
                    ))
                    .clicked()
                {
                    self.stop_screen();
                }
            }
            if !self
                .prefs
                .lock()
                .unwrap_or_else(|e| e.into_inner())
                .push_to_talk
                && ui
                    .add(icons::button(
                        ui,
                        Icon::microphone(s.muted),
                        if s.muted {
                            tr("Unmute", "Включить микрофон")
                        } else {
                            tr("Mute", "Выключить микрофон")
                        },
                    ))
                    .clicked()
            {
                self.user_toggle_mic();
            }
            if ui
                .add(icons::button(
                    ui,
                    Icon::headphones(s.deafened),
                    if s.deafened {
                        tr("Listen", "Включить звук")
                    } else {
                        tr("Deafen", "Выключить звук и микрофон")
                    },
                ))
                .clicked()
            {
                self.user_toggle_deafen();
            }
        }
        if let Some(e) = s.error {
            ui.colored_label(Palette::get(ui).danger, localized_error(&e));
        }
    }
    fn sync_stream_action(&mut self, ctx: &crate::service_ui::ServiceUi) {
        let Some(action) = self.stream_action.take() else {
            return;
        };
        let (current, ack, guard) = if let Ok(mut state) = self.state.lock() {
            (
                state.session_epoch,
                state.app_listen_ack.take(),
                state.guard.clone(),
            )
        } else {
            self.stream_action = Some(action);
            return;
        };
        match action {
            PendingStreamAction::Starting { sid, permit, epoch } => {
                if current != Some(epoch) || !self.epoch.current(epoch) {
                    return;
                }
                if let Some((finished, applied, requested)) = ack
                    && finished == permit
                    && requested == epoch
                {
                    if applied {
                        self.mix_error = false;
                    } else if let Some(guard) = guard {
                        self.mix_error = true;
                        let receipt = self.safety.stop_receiving_app_audio(guard, ctx.clone());
                        self.stream_action = Some(PendingStreamAction::Stopping {
                            sid,
                            receipt,
                            epoch,
                        });
                    }
                } else {
                    self.stream_action = Some(PendingStreamAction::Starting { sid, permit, epoch });
                }
            }
            PendingStreamAction::Stopping {
                sid,
                receipt,
                epoch,
            } => {
                if current != Some(epoch) || !self.epoch.current(epoch) {
                    return;
                }
                if receipt.status() == StreamStopStatus::Stopped {
                    if let Ok(mut state) = self.state.lock()
                        && state.session_epoch == Some(epoch)
                    {
                        state.app_listening = None;
                        state.app_listen_ack = None;
                    }
                } else {
                    self.stream_action = Some(PendingStreamAction::Stopping {
                        sid,
                        receipt,
                        epoch,
                    });
                }
            }
        }
    }
    fn stream_audio_status(&self, state: &State, track: &str) -> StreamAudio {
        match &self.stream_action {
            Some(PendingStreamAction::Starting { sid, .. }) => {
                if sid == track {
                    StreamAudio::Starting
                } else {
                    StreamAudio::Busy
                }
            }
            Some(PendingStreamAction::Stopping { sid, receipt, .. }) => {
                if sid == track {
                    if receipt.status() == StreamStopStatus::Failed {
                        StreamAudio::StopFailed
                    } else {
                        StreamAudio::Stopping
                    }
                } else {
                    StreamAudio::Busy
                }
            }
            None => {
                if state.app_listening.as_deref() == Some(track) {
                    StreamAudio::Listening
                } else {
                    StreamAudio::Available
                }
            }
        }
    }
    fn request_stream_audio_action(
        &mut self,
        ctx: &crate::service_ui::ServiceUi,
        track: String,
        listen: bool,
    ) {
        self.sync_stream_action(ctx);
        let state = self.state.lock().unwrap_or_else(|e| e.into_inner()).clone();
        let (Some(guard), Some(epoch)) = (state.guard.clone(), state.session_epoch) else {
            return;
        };
        if !state.connected || !self.epoch.current(epoch) {
            return;
        }
        let status = self.stream_audio_status(&state, &track);
        if listen {
            if status != StreamAudio::Available {
                return;
            }
            // Switching selection is explicit. Promptly stop the old receiver
            // on its independent safety lane before dispatching the new permit.
            if state.app_listening.is_some() {
                let _ = self
                    .safety
                    .stop_receiving_app_audio(guard.clone(), ctx.clone());
            }
            match guard.request_app_audio_listening() {
                Ok(permit) if self.send(Command::AppListen(track.clone(), permit, epoch)) => {
                    self.stream_action = Some(PendingStreamAction::Starting {
                        sid: track,
                        permit,
                        epoch,
                    });
                }
                _ => {
                    self.mix_error = true;
                    let receipt = self.safety.stop_receiving_app_audio(guard, ctx.clone());
                    self.stream_action = Some(PendingStreamAction::Stopping {
                        sid: track,
                        receipt,
                        epoch,
                    });
                }
            }
        } else if matches!(
            status,
            StreamAudio::Listening | StreamAudio::Starting | StreamAudio::StopFailed
        ) {
            // No async RTC command queue here, and absolutely no sender/mic/video cancellation.
            let receipt = self.safety.stop_receiving_app_audio(guard, ctx.clone());
            self.stream_action = Some(PendingStreamAction::Stopping {
                sid: track,
                receipt,
                epoch,
            });
        }
    }
    pub fn sync_participant_mixes(
        &mut self,
        mixer: &mut ParticipantMixer,
        scope: Option<&MixScope>,
    ) {
        let (epoch, acks) = if let Ok(mut state) = self.state.lock() {
            (state.session_epoch, std::mem::take(&mut state.mix_acks))
        } else {
            return;
        };
        for (identity, mix, applied, requested) in acks {
            if self.pending_mix.get(&identity) != Some(&mix) {
                continue;
            }
            self.pending_mix.remove(&identity);
            if epoch != Some(requested) || !self.epoch.current(requested) {
                continue;
            }
            if applied
                && let (Some(scope), Some(id)) = (scope, participant_mix_ui::remote_user(&identity))
            {
                mixer.set(scope, id, mix);
                self.mix_error = false;
            } else if !applied {
                self.mix_error = true;
            }
        }
    }

    pub fn participants_bar(
        &mut self,
        ui: &mut egui::Ui,
        avatars: &mut crate::avatar_ui::AvatarUi,
        mixer: &ParticipantMixer,
        scope: Option<&MixScope>,
        names: &BTreeMap<i64, String>,
    ) {
        self.sync_stream_action(&crate::service_ui::ServiceUi::from(ui.ctx()));
        let state = self.state.lock().unwrap_or_else(|e| e.into_inner()).clone();
        let (Some(epoch), Some(scope)) = (state.session_epoch, scope) else {
            return;
        };
        if !state.connected {
            return;
        }
        let roster = state
            .participants
            .iter()
            .filter_map(|identity| {
                participant_mix_ui::remote_user(identity).map(|id| (identity, id))
            })
            .collect::<Vec<_>>();
        if roster.is_empty() {
            theme::muted(
                ui,
                tr(
                    "No other voice participants yet.",
                    "Других голосовых участников пока нет.",
                ),
            );
            return;
        }
        ui.separator();
        egui::ScrollArea::horizontal()
            .id_salt("voice-participants")
            .auto_shrink([false, true])
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    theme::caption(ui, tr("Participants", "Участники"));
                    for (identity, id) in roster {
                        ui.push_id(id, |ui| {
                            let name = names.get(&id).cloned().unwrap_or_else(|| {
                                tr_format!("Participant #{}", "Участник #{}", id)
                            });
                            avatars.show(ui, &name, id, 26.0);
                            ui.allocate_ui_with_layout(
                                egui::vec2(105.0, 26.0),
                                egui::Layout::left_to_right(egui::Align::Center),
                                |ui| {
                                    ui.add(egui::Label::new(&name).truncate())
                                        .on_hover_text(&name);
                                },
                            );
                            let track = state
                                .app_tracks
                                .iter()
                                .find(|t| t.participant.as_str() == identity.as_str());
                            let stream = track.map_or(StreamAudio::Absent, |t| {
                                self.stream_audio_status(&state, &t.track_sid)
                            });
                            if let Some(intent) = participant_mix_ui::controls(
                                ui,
                                MixerView {
                                    name: &name,
                                    remote: id,
                                    mix: mixer.get(scope, id),
                                    stream,
                                    deafened: state.deafened,
                                    ready: true,
                                    gain_supported: relayhush_media::participant_gain_supported(),
                                    pending: self.pending_mix.contains_key(identity),
                                    above: true,
                                },
                            ) {
                                if let Some(mix) = intent.mix {
                                    if self.pending_mix.len() < 64
                                        && self.send(Command::ParticipantMix(
                                            identity.clone(),
                                            mix,
                                            epoch,
                                        ))
                                    {
                                        self.pending_mix.insert(identity.clone(), mix);
                                    } else {
                                        self.mix_error = true;
                                    }
                                }
                                if let (Some(listen), Some(track)) = (intent.listen, track) {
                                    self.request_stream_audio_action(
                                        &crate::service_ui::ServiceUi::from(ui.ctx()),
                                        track.track_sid.clone(),
                                        listen,
                                    );
                                }
                            }
                        });
                        ui.separator();
                    }
                });
            });
        if self.mix_error {
            ui.colored_label(
                Palette::get(ui).danger,
                tr(
                    "Could not apply participant sound settings.",
                    "Не удалось применить настройки звука участника.",
                ),
            );
        }
    }

    pub fn stop_screen(&mut self) {
        #[cfg(feature = "gpui-shell")]
        {
            self.listed_process_epoch = None;
        }
        self.stop_app_audio();
        if let Ok(mut s) = self.state.lock()
            && let Some(feed) = s.screen_feed.take()
        {
            feed.stop();
        }
        if let Some(f) = self.feed.take() {
            f.stop();
        }
        if let Ok(s) = self.state.lock()
            && let Some(g) = &s.guard
        {
            self.safety.request(g.clone(), SCREEN | APP_AUDIO);
        }
        self.send(Command::StopShare);
    }
    fn stop_app_audio(&mut self) {
        let active = self.appaudio.active();
        self.appaudio.stop();
        if active
            && let Ok(s) = self.state.lock()
            && let Some(g) = s.guard.clone()
        {
            self.safety.request(g, APP_AUDIO);
        }
        if active {
            self.send(Command::StopAppAudio);
        }
    }
    pub fn stop_view(&mut self) {
        let was_active = self.watch_active.take().is_some();
        self.watch_epoch.cancel();
        if was_active
            && let Ok(s) = self.state.lock()
            && let Some(g) = s.guard.clone()
        {
            self.safety.request(g, VIEW);
        }
        self.remote_texture = None;
        if let Ok(mut r) = self.remote.lock() {
            *r = None;
        }
        if was_active {
            self.send(Command::StopWatch);
        }
    }
    pub fn share_controls(&mut self, ui: &mut egui::Ui, platform: &PlatformUi) {
        self.sync_stream_action(&crate::service_ui::ServiceUi::from(ui.ctx()));
        let s = self.state.lock().unwrap_or_else(|e| e.into_inner()).clone();
        if self.feed.as_ref().is_some_and(|f| !f.active()) {
            self.stop_screen();
        }
        if VP8_ONLY_SCREEN {
            // Old settings must not carry a hardware-only or 1080 request into this profile.
            if self.profile == ScreenProfile::P1080_30 {
                self.profile = ScreenProfile::P720_30;
            }
            self.hardware_only = false;
        }
        ui.label(tr(
            "Transmission quality (max profile; actual adaptation uses real transport statistics)",
            "Качество передачи (максимальный профиль; адаптация по реальной статистике транспорта)",
        ));
        ui.add_enabled_ui(self.feed.is_none(), |ui| {
            egui::ComboBox::from_id_salt("screen-profile")
                .selected_text(screen_profile_label(self.profile))
                .show_ui(ui, |ui| {
                    for p in [
                        ScreenProfile::Auto,
                        ScreenProfile::P480_15,
                        ScreenProfile::P720_30,
                        ScreenProfile::P1080_30,
                    ] {
                        if VP8_ONLY_SCREEN && p == ScreenProfile::P1080_30 {
                            continue;
                        }
                        ui.selectable_value(&mut self.profile, p, screen_profile_label(p));
                    }
                });
            if !VP8_ONLY_SCREEN {
                ui.checkbox(
                    &mut self.hardware_only,
                    tr(
                        "Require hardware-only (not available until strict encoder verified)",
                        "Только аппаратное кодирование (недоступно до проверки строгого режима)",
                    ),
                );
            }
        });
        if self.hardware_only {
            ui.colored_label(Palette::get(ui).danger,tr("Strict hardware-only disabled: SDK exposes a preference, not a proof of no-fallback encoding.", "Строгий аппаратный режим недоступен: SDK позволяет указать предпочтение, но не гарантирует отсутствие программного кодирования."));
        }
        ui.label(if VP8_ONLY_SCREEN {
            tr("Software VP8, up to 720p at 30 fps.", "Программный VP8: до 720p, 30 кадров/с.")
        } else if s.hardware_video {
            tr("SDK reports hardware encoder capability; not proof of active hardware", "SDK сообщает о наличии аппаратного кодировщика; его фактическая работа не подтверждена")
        } else {
            tr("SDK hardware unavailable; software fallback capped at 720p30", "Аппаратный кодировщик SDK недоступен; программный режим ограничен 720p30")
        });
        if let Some(plan) = s.plan {
            let g = plan.geometry();
            ui.label(tr_format!(
                "Effective encoder plan: {}×{} / {}fps / {} kbps",
                "Текущий профиль кодировщика: {}×{} / {} кадр/с / {} кбит/с",
                g.width(),
                g.height(),
                g.fps(),
                plan.bitrate_bps() / 1000
            ));
        }
        ui.label(tr_format!(
            "RTC: estimated outgoing: {}; audio loss: {}; RTT: {}; video encoder: {}",
            "RTC: исходящая скорость (оценка): {}; потери аудио: {}; RTT: {}; видеокодировщик: {}",
            s.health.available_outgoing_bps.map_or(
                tr("unknown", "неизвестно").into(),
                |v| tr_format!("{} kbps", "{} кбит/с", v / 1000)
            ),
            s.health.audio.loss_fraction.map_or(
                tr("unknown", "неизвестно").into(),
                |v| format!("{:.1}%", v * 100.)
            ),
            s.health
                .audio
                .rtt_ms
                .map_or(tr("unknown", "неизвестно").into(), |v| tr_format!(
                    "{:.0} ms",
                    "{:.0} мс",
                    v
                )),
            s.health
                .screen
                .encoder_implementation
                .as_deref()
                .unwrap_or(tr("unknown", "неизвестно"))
        ));
        if self.feed.is_none()
            && ui
                .add_enabled(
                    s.connected && platform.can_share() && !self.hardware_only,
                    icons::button(
                        ui,
                        Icon::screen(true),
                        tr(
                            "Share explicitly selected preview to SFU room",
                            "Демонстрировать явно выбранный предпросмотр в комнате SFU",
                        ),
                    ),
                )
                .clicked()
        {
            self.publish_selected(platform);
        }
        if VP8_ONLY_SCREEN {
            ui.small(tr(
                "The stream stops if the selected source closes.",
                "Трансляция останавливается при закрытии выбранного источника.",
            ));
        } else {
            ui.small(tr("Experimental CPU conversion/software fallback. 1080p requires a usable SDK hardware backend; measured encoder shown separately. Closing/denial stops the stream; protected content may appear black.", "Экспериментальная обработка на CPU и программное кодирование. Для 1080p нужен доступный аппаратный кодировщик SDK; фактический кодировщик отображается отдельно. Закрытие источника или отказ в доступе останавливают трансляцию; защищённый контент может быть чёрным."));
        }
        if self.appaudio.active()
            && ui
                .button(tr(
                    "Stop application audio",
                    "Остановить передачу звука приложения",
                ))
                .clicked()
        {
            self.stop_app_audio();
        }
        if let Some(process) = self.appaudio.ui(ui, s.connected && s.sharing) {
            if let Some(permit) = s.guard.as_ref().and_then(|g| g.request_app_audio().ok()) {
                if !self.send(Command::AppAudio(process, permit)) {
                    self.stop_app_audio();
                }
            } else {
                drop(process);
                self.stop_app_audio();
            }
        }
        if s.app_sharing {
            ui.colored_label(
                Palette::get(ui).danger,
                tr("● APPLICATION SOUND LIVE", "● ЗВУК ПРИЛОЖЕНИЯ ПЕРЕДАЁТСЯ"),
            );
        }
        for track in &s.app_tracks {
            ui.horizontal_wrapped(|ui| {
                ui.label(tr_format!(
                    "Application sound from {}",
                    "Звук приложения от {}",
                    track.participant
                ));
                if let Some(listen) = participant_mix_ui::stream_action_button(
                    ui,
                    self.stream_audio_status(&s, &track.track_sid),
                ) {
                    self.request_stream_audio_action(
                        &crate::service_ui::ServiceUi::from(ui.ctx()),
                        track.track_sid.clone(),
                        listen,
                    );
                }
            });
        }

        if self.watch_active.is_none() {
            for screen in s.screens {
                if ui
                    .button(tr_format!(
                        "View screen from {}",
                        "Смотреть экран пользователя {}",
                        screen.participant
                    ))
                    .clicked()
                    && let Some(permit) = s.guard.as_ref().map(|g| g.request_screen_view())
                {
                    let generation = self.watch_epoch.next();
                    if self.send(Command::Watch(screen.track_sid, permit, generation)) {
                        self.watch_active = Some(generation);
                    } else {
                        self.watch_active = Some(generation);
                        self.stop_view();
                    }
                }
            }
        }
        if self.watch_active.is_some()
            && ui
                .button(tr(
                    "Stop / cancel viewing",
                    "Остановить / отменить просмотр",
                ))
                .clicked()
        {
            self.stop_view();
        }
        if s.watching && self.watch_active.is_some() {
            let latest = self.remote.lock().ok().and_then(|mut slot| slot.take());
            if let Some((id, mut f)) = latest
                && self.watch_epoch.current(id)
            {
                for px in f.bgra.as_chunks_mut::<4>().0 {
                    px.swap(0, 2);
                    px[3] = 255;
                }
                let image = egui::ColorImage::from_rgba_unmultiplied(
                    [f.width as usize, f.height as usize],
                    &f.bgra,
                );
                if let Some(tex) = &mut self.remote_texture {
                    tex.set(image, egui::TextureOptions::LINEAR);
                } else {
                    self.remote_texture = Some(ui.ctx().load_texture(
                        "remote-screen",
                        image,
                        egui::TextureOptions::LINEAR,
                    ));
                }
            }
            if let Some(tex) = &self.remote_texture {
                let size = tex.size_vec2();
                ui.image((tex.id(), size * (ui.available_width() / size.x).min(1.0)));
            }
        } else {
            self.remote_texture = None;
        }
    }
    fn processing_settings(
        &mut self,
        ui: &mut egui::Ui,
        processing: Option<AudioProcessingCapabilities>,
        noise: &str,
    ) {
        ui.label(tr_format!(
            "Noise processing: {}",
            "Шумоподавление: {}",
            localized_notice(noise)
        ));
        if let Some(c) = processing {
            ui.label(tr("Hardware processing preferences (software defaults may still apply)", "Предпочтения аппаратной обработки (могут использоваться программные настройки по умолчанию)"));
            ui.add_enabled(
                c.hardware_aec,
                egui::Checkbox::new(
                    &mut self.hardware_aec,
                    tr(
                        "Prefer hardware echo cancellation",
                        "Предпочитать аппаратное эхоподавление",
                    ),
                ),
            );
            ui.add_enabled(
                c.hardware_ns,
                egui::Checkbox::new(
                    &mut self.hardware_ns,
                    tr(
                        "Prefer hardware noise suppression",
                        "Предпочитать аппаратное шумоподавление",
                    ),
                ),
            );
            ui.add_enabled(
                c.hardware_agc,
                egui::Checkbox::new(
                    &mut self.hardware_agc,
                    tr(
                        "Prefer hardware automatic gain",
                        "Предпочитать аппаратную автоматическую регулировку усиления",
                    ),
                ),
            );
            if ui
                .add_enabled(
                    c.hardware_aec || c.hardware_ns || c.hardware_agc,
                    egui::Button::new(tr(
                        "Apply hardware preferences",
                        "Применить предпочтения аппаратной обработки",
                    )),
                )
                .clicked()
            {
                self.mute();
                self.send(Command::AudioProcessing(
                    self.hardware_aec && c.hardware_aec,
                    self.hardware_ns && c.hardware_ns,
                    self.hardware_agc && c.hardware_agc,
                ));
            }
        }
    }
    pub fn settings(&mut self, ui: &mut egui::Ui) {
        let s = self.state.lock().unwrap_or_else(|e| e.into_inner()).clone();
        if s.connected
            && let Some(epoch) = s.session_epoch
        {
            for (direction, heading, devices) in [
                (
                    Direction::Input,
                    tr("Input device", "Устройство ввода"),
                    &s.inputs,
                ),
                (
                    Direction::Output,
                    tr("Output device", "Устройство вывода"),
                    &s.outputs,
                ),
            ] {
                ui.label(egui::RichText::new(heading).strong());
                let confirmed = s.device_choice.selected(direction);
                if confirmed.is_none() {
                    theme::muted(
                        ui,
                        tr(
                            "Using the system default",
                            "Сейчас используется системное устройство",
                        ),
                    );
                }
                if devices.is_empty() {
                    theme::muted(ui, tr("No devices found", "Устройств не найдено"));
                }
                for device in devices {
                    let is_selected = confirmed == Some(device.id.as_str());
                    let fallback = tr("Unnamed device", "Устройство без названия");
                    let name = if device.name.trim().is_empty() {
                        fallback
                    } else {
                        &device.name
                    };
                    if ui.radio(is_selected, name).clicked() && !is_selected {
                        if direction == Direction::Input
                            && let Some(guard) = s.guard.clone()
                        {
                            // Stop the snapshotted session immediately, not a later room;
                            // the scoped device command performs the native cleanup as well.
                            self.safety.request(guard, AUDIO);
                        }
                        if !self.send(Command::Device(direction, device.id.clone(), epoch))
                            && let Ok(mut state) = self.state.lock()
                            && state.session_epoch == Some(epoch)
                        {
                            state.error = Some("Voice worker busy".into());
                        }
                    }
                }
                ui.add_space(8.0);
            }
            theme::muted(
                ui,
                tr(
                    "Changing the input mutes your microphone.",
                    "При смене входа микрофон выключается.",
                ),
            );
            ui.add_space(8.0);
            egui::CollapsingHeader::new(tr("Audio processing", "Обработка звука")).show(ui, |ui| {
                self.processing_settings(ui, s.processing, &s.noise)
            });
            theme::muted(
                ui,
                tr(
                    "Adjust each person in the call bar under Sound.",
                    "Громкость отдельных участников можно изменить через «Звук» на панели звонка.",
                ),
            );
        } else {
            ui.weak(tr(
                "Join a voice room to choose devices. Until then, your system defaults are used.",
                "Чтобы выбрать устройства, войдите в голосовую комнату. До этого используются системные настройки.",
            ));
        }
    }
}
impl Drop for VoiceUi {
    fn drop(&mut self) {
        self.running
            .store(false, std::sync::atomic::Ordering::Release);
        self.stop();
    }
}

impl State {
    fn refresh_speakers(&mut self, local: bool, remote: Vec<String>, now: Instant) -> bool {
        let before = self.speakers.len();
        let mut added = false;
        if self.muted {
            self.speakers.remove(&None);
        } else if local {
            added = self.speakers.insert(None, now).is_none();
        }
        for identity in remote {
            if let Some(user) = participant_mix_ui::remote_user(&identity) {
                added |= self.speakers.insert(Some(user), now).is_none();
            }
        }
        self.speakers
            .retain(|_, at| now.duration_since(*at) < Duration::from_millis(330));
        added || before != self.speakers.len()
    }
}
#[test]
fn speech_border_holds_across_short_pauses_but_mute_is_immediate() {
    let mut state = State::default();
    let t = Instant::now();
    assert!(state.refresh_speakers(true, vec!["user-7".into(), "system".into()], t));
    assert_eq!(state.speakers.len(), 2);
    assert!(!state.refresh_speakers(false, vec![], t + Duration::from_millis(180)));
    state.muted = true;
    assert!(state.refresh_speakers(true, vec![], t + Duration::from_millis(200)));
    assert!(state.speakers.contains_key(&Some(7)));
    assert!(!state.speakers.contains_key(&None));
    assert!(state.refresh_speakers(false, vec![], t + Duration::from_millis(330)));
    assert!(state.speakers.is_empty());
}
