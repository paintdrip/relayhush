//! Operator-configured peer call; TURN-only until both users explicitly opt in.
use crate::icons::{self, Icon};
use crate::key_settings::SharedPreferences;
use crate::participant_mix_ui::{self, Mix, MixScope, MixerView, ParticipantMixer, StreamAudio};
use crate::theme::Palette;
use eframe::egui;
use relayhush_desktop::{HotkeyPoller, localized_error, tr, tr_format};
use relayhush_media::direct_worker::{
    Command, IceServer, PeerControl, PlayoutDevices, RecordingDevices, State, Status, Worker,
};
use relayhush_platform::call_cues::{CallCues, CallState};
use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};
use std::time::Duration;
fn peer_state_label(state: State) -> &'static str {
    match state {
        State::Waiting => tr("Waiting", "Ожидание"),
        State::Negotiating => tr("Negotiating", "Установка соединения"),
        State::Connected => tr("Connected", "Подключено"),
        State::SfuRequired => tr("SFU required", "Требуется SFU"),
        State::Stopped => tr("Stopped", "Остановлено"),
        State::Failed => tr("Failed", "Ошибка"),
        State::RelayUnavailable => tr("Call relay unavailable", "Ретранслятор недоступен"),
    }
}
/// The native worker is the source of truth. Do not mark a device selected
/// merely because its switch was queued, or silently pick a new device by name.
fn device_choice(
    ui: &mut egui::Ui,
    key: &'static str,
    label: &'static str,
    devices: &[relayhush_media::AudioDevice],
    confirmed: Option<&str>,
) -> Option<String> {
    let title = devices
        .iter()
        .find(|d| Some(d.id.as_str()) == confirmed)
        .map_or_else(
            || tr("Choose a device", "Выбрать устройство"),
            |d| d.name.as_str(),
        );
    let mut requested = None;
    ui.label(label);
    if devices.is_empty() {
        ui.weak(tr(
            "No devices reported for this call",
            "Устройства для этого звонка не найдены",
        ));
    } else {
        egui::ComboBox::from_id_salt(key)
            .selected_text(title)
            .width(ui.available_width().clamp(120.0, 340.0))
            .show_ui(ui, |ui| {
                for device in devices {
                    let active = Some(device.id.as_str()) == confirmed;
                    if ui.selectable_label(active, &device.name).clicked() && !active {
                        requested = Some(device.id.clone());
                    }
                }
            });
    }
    requested
}

pub struct PeerUi {
    worker: Option<Worker>,
    pub status: Option<Status>,
    turn: String,
    username: String,
    password: String,
    direct: bool,
    deafened: bool,
    error: Option<String>,
    pub group_required: bool,
    room: Option<i64>,
    prefs: SharedPreferences,
    key_state: Arc<Mutex<Option<(PeerControl, Status, bool)>>>,
    running: Arc<std::sync::atomic::AtomicBool>,
    recording: Option<RecordingDevices>,
    playout: Option<PlayoutDevices>,
    pending_mix: Option<(i64, Mix)>,
    mix_error: bool,
}
impl PeerUi {
    pub fn new(prefs: SharedPreferences, ctx: crate::service_ui::ServiceUi) -> Self {
        let key_state = Arc::new(Mutex::new(None::<(PeerControl, Status, bool)>));
        let shared = Arc::downgrade(&key_state);
        let running = Arc::new(std::sync::atomic::AtomicBool::new(true));
        let enabled = running.clone();
        let key_prefs = prefs.clone();
        std::thread::spawn(move || {
            let mut poll = HotkeyPoller::default();
            let mut generation = None;
            let mut previous_ptt = false;
            while enabled.load(std::sync::atomic::Ordering::Acquire)
                && let Some(shared) = shared.upgrade()
            {
                let current = shared.lock().ok().and_then(|s| s.clone());
                let p = *key_prefs.lock().unwrap_or_else(|e| e.into_inner());
                if let Some((control, status, deafened)) = current {
                    if generation != status.consent_generation || previous_ptt != p.push_to_talk {
                        if relayhush_desktop::ptt_transition_requires_mute(
                            previous_ptt,
                            p.push_to_talk,
                        ) || (generation != status.consent_generation && p.push_to_talk)
                        {
                            let _ = control.send(Command::Mute(true));
                        }
                        poll = Default::default();
                        generation = status.consent_generation;
                        previous_ptt = p.push_to_talk;
                    }
                    let events = poll.sample(
                        p.hotkeys,
                        status.state == State::Connected && !p.hotkey_capture,
                        |k| relayhush_platform::key_down(k).ok(),
                    );
                    let commands = relayhush_desktop::hotkey_commands(
                        events,
                        p.push_to_talk,
                        status.muted,
                        deafened,
                    );
                    if let Some(mute) = commands.microphone {
                        let command = if commands.user_microphone {
                            Command::UserMute(mute, status)
                        } else {
                            Command::Mute(mute)
                        };
                        let _ = control.send(command);
                    }
                    if let Some(next) = commands.deafen {
                        let _ = control.send(Command::UserDeafen(next, status));
                    }
                    if events.iter().any(|e| e.pressed || e.released) {
                        ctx.request_repaint();
                    }
                    std::thread::sleep(Duration::from_millis(20));
                } else {
                    poll = Default::default();
                    generation = None;
                    std::thread::sleep(Duration::from_millis(250));
                }
            }
        });
        Self {
            worker: None,
            status: None,
            turn: String::new(),
            username: String::new(),
            password: String::new(),
            direct: false,
            deafened: false,
            error: None,
            group_required: false,
            room: None,
            prefs,
            key_state,
            running,
            recording: None,
            playout: None,
            pending_mix: None,
            mix_error: false,
        }
    }

    pub fn hud_status(&self) -> Option<relayhush_platform::OverlayStatus> {
        let s = self.status?;
        if s.state != State::Connected {
            return None;
        }
        Some(relayhush_platform::OverlayStatus::from_receipt(
            CallState {
                muted: s.muted,
                deafened: s.deafened,
            },
            false,
            false,
        ))
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_devices(
        &self,
        d: relayhush_desktop::device_choice::Direction,
    ) -> Vec<(relayhush_media::AudioDevice, bool)> {
        use relayhush_desktop::device_choice::Direction;
        let info = match d {
            Direction::Input => self.recording.as_ref().map(|r| (&r.devices, &r.selected)),
            Direction::Output => self.playout.as_ref().map(|r| (&r.devices, &r.selected)),
        };
        info.map(|(devices, pick)| {
            devices
                .iter()
                .cloned()
                .map(|dev| {
                    let yes = pick.as_deref() == Some(&dev.id);
                    (dev, yes)
                })
                .collect()
        })
        .unwrap_or_default()
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_device(
        &mut self,
        d: relayhush_desktop::device_choice::Direction,
        id: String,
        epoch: u64,
    ) {
        use relayhush_desktop::device_choice::Direction;
        if !self.shell_remote().is_some_and(|(_, e, _)| e == epoch)
            || !self
                .shell_devices(d)
                .iter()
                .any(|(x, selected)| x.id == id && !selected)
        {
            return;
        }
        if let Some(w) = &self.worker {
            let control = w.control();
            let result = match d {
                Direction::Input => control.select_recording_device(&id),
                Direction::Output => control.select_playout_device(&id),
            };
            if let Err(e) = result {
                self.error = Some(e.into());
            }
        }
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_remote(&self) -> Option<(i64, u64, bool)> {
        let status = self.status?;
        if status.state != State::Connected {
            return None;
        }
        Some((
            status.peer_id?,
            status.consent_generation?,
            self.pending_mix.is_some(),
        ))
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_mix(&mut self, id: i64, generation: u64, mix: Mix) {
        if self.shell_remote() != Some((id, generation, false)) {
            return;
        }
        if self
            .worker
            .as_ref()
            .is_some_and(|w| w.control().set_participant_mix_for(id, mix.into()).is_ok())
        {
            self.pending_mix = Some((id, mix));
        } else {
            self.mix_error = true;
        }
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_speaking(&self, own: bool) -> bool {
        self.status.is_some_and(|s| {
            s.state == State::Connected
                && if own {
                    !s.muted && s.speaking.0
                } else {
                    s.speaking.1
                }
        })
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_state(&self) -> (bool, bool, bool) {
        self.status
            .map(|s| (s.muted, s.deafened, s.state == State::Connected))
            .unwrap_or((true, false, false))
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_mic(&mut self) {
        if let Some(s) = self.status
            && s.state == State::Connected
            && !s.deafened
        {
            self.send(Command::UserMute(!s.muted, s));
        }
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_deafen(&mut self) {
        if let Some(s) = self.status
            && s.state == State::Connected
        {
            self.send(Command::UserDeafen(!s.deafened, s));
        }
    }
    pub fn room(&self) -> Option<i64> {
        self.room
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn take_shell_error(&mut self) -> Option<String> {
        self.error.take()
    }
    pub fn active(&self) -> bool {
        self.worker.is_some()
    }
    pub fn settings(&mut self, ui: &mut egui::Ui) {
        ui.separator();
        ui.heading(tr("Personal calls", "Личные звонки"));
        if let (Some(recording), Some(w)) = (&self.recording, &self.worker)
            && let Some(id) = device_choice(
                ui,
                "peer-input",
                tr("Microphone", "Микрофон"),
                &recording.devices,
                recording.selected.as_deref(),
            )
            && let Err(e) = w.control().select_recording_device(&id)
        {
            self.error = Some(e.into());
        }
        if let (Some(playout), Some(w)) = (&self.playout, &self.worker)
            && let Some(id) = device_choice(
                ui,
                "peer-output",
                tr("Headphones or speakers", "Наушники или колонки"),
                &playout.devices,
                playout.selected.as_deref(),
            )
            && w.control().select_playout_device(&id).is_err()
        {
            self.error = Some(
                "Could not switch peer output; reopen Voice settings and select it again".into(),
            );
        }
        if self.worker.is_some() {
            ui.small(tr(
                "Switching microphones mutes you. Choosing speakers never opens your microphone.",
                "При смене микрофона вы выключаете его. Выбор колонок микрофон не включает.",
            ));
        } else {
            ui.weak(tr(
                "Join a personal call to choose its microphone and headphones.",
                "Начните личный звонок, чтобы выбрать его микрофон и наушники.",
            ));
        }
        ui.collapsing(tr("Connection settings (TURN)", "Настройки подключения (TURN)"), |ui| {
            ui.small(tr("Optional override. Normally the server configures private calls for you. Leave all fields empty to use it.",
                        "Обычно личные звонки настраивает сервер. Оставьте все поля пустыми. Заполняйте их только по просьбе администратора."));
            ui.label(tr("Server address", "Адрес сервера"));
            ui.add(egui::TextEdit::singleline(&mut self.turn).hint_text("turns:your-server.example:5349"));
            ui.label(tr("Temporary username", "Временное имя пользователя"));
            ui.text_edit_singleline(&mut self.username);
            ui.label(tr("Temporary password", "Временный пароль"));
            ui.add(egui::TextEdit::singleline(&mut self.password).password(true));
        });
        if let Some(e) = &self.error {
            ui.colored_label(Palette::get(ui).danger, localized_error(e));
        }
    }
    pub fn start(
        &mut self,
        origin: &str,
        token: String,
        user: i64,
        room: i64,
        initial_mix: Option<(i64, relayhush_media::ParticipantMix)>,
    ) {
        if self.active() {
            return;
        }
        crate::panic_receipt::set_phase(crate::panic_receipt::Phase::PeerStart);
        self.error = None;
        self.group_required = false;
        self.direct = false;
        self.deafened = false;
        let ice = if self.turn.trim().is_empty()
            && self.username.trim().is_empty()
            && self.password.is_empty()
        {
            // Normal user: authenticated production worker obtains a short-lived relay
            // on the selected private origin, only after it joins the authorized call.
            Vec::new()
        } else if (self.turn.trim().starts_with("turn:") || self.turn.trim().starts_with("turns:"))
            && !self.username.trim().is_empty()
            && !self.password.is_empty()
        {
            vec![IceServer {
                urls: vec![self.turn.trim().into()],
                username: self.username.trim().into(),
                password: self.password.clone(),
            }]
        } else {
            self.error = Some(
                "Complete all manual relay fields or clear them to use the server's relay".into(),
            );
            return;
        };
        let cue_prefs = self.prefs.clone();
        let cues = CallCues::new();
        match Worker::spawn_with_feedback_and_mix(
            origin,
            token,
            user,
            room,
            ice,
            move |before, after| {
                let enabled = cue_prefs
                    .lock()
                    .unwrap_or_else(|e| e.into_inner())
                    .call_feedback_sounds;
                cues.confirmed_change(
                    enabled,
                    CallState {
                        muted: before.muted,
                        deafened: before.deafened,
                    },
                    CallState {
                        muted: after.muted,
                        deafened: after.deafened,
                    },
                );
            },
            initial_mix,
        ) {
            Ok(w) => {
                self.worker = Some(w);
                self.room = Some(room);
                self.status = Some(Status {
                    speaking: (false, false),
                    state: State::Waiting,
                    muted: true,
                    deafened: false,
                    direct: false,
                    consent_generation: None,
                    peer_id: None,
                });
            }
            Err(e) => self.error = Some(e.into()),
        }
    }
    fn send(&mut self, c: Command) {
        if let Some(w) = &self.worker
            && let Err(e) = w.send(c)
        {
            self.error = Some(e.into());
            self.stop();
        }
    }
    pub fn stop(&mut self) {
        self.pending_mix = None;
        self.mix_error = false;
        if let Some(w) = self.worker.take() {
            let _ = w.send(Command::Stop);
        }
        self.status = None;
        if let Ok(mut slot) = self.key_state.lock() {
            *slot = None;
        }
        self.recording = None;
        self.playout = None;
        self.room = None;
        self.direct = false;
        self.deafened = false;
    }
    pub fn clear(&mut self) {
        self.stop();
        self.password.clear();
        self.username.clear();
        self.group_required = false;
    }
    pub fn tick(
        &mut self,
        ctx: &crate::service_ui::ServiceUi,
        mixer: &mut ParticipantMixer,
        scope: Option<&MixScope>,
    ) {
        if let Some(w) = &self.worker {
            while let Ok(devices) = w.recording_devices.try_recv() {
                self.recording = Some(devices);
            }
            while let Ok(devices) = w.playout_devices.try_recv() {
                self.playout = Some(devices);
            }
            let disconnected = loop {
                match w.statuses.try_recv() {
                    Ok(s) => {
                        if self.status.and_then(|old| old.consent_generation)
                            != s.consent_generation
                        {
                            self.direct = s.direct;
                        }
                        self.deafened = s.deafened;
                        self.status = Some(s);
                    }
                    Err(std::sync::mpsc::TryRecvError::Disconnected) => break true,
                    Err(std::sync::mpsc::TryRecvError::Empty) => break false,
                }
            };
            while let Ok(ack) = w.participant_mix.try_recv() {
                let requested = self.pending_mix.is_some_and(|(id, mix)| {
                    id == ack.peer_id && relayhush_media::ParticipantMix::from(mix) == ack.mix
                });
                if !requested {
                    continue;
                }
                let Some((id, mix)) = self.pending_mix.take() else {
                    continue;
                };
                if !self.status.is_some_and(|status| {
                    status.peer_id == Some(id) && status.state == State::Connected
                }) {
                    continue;
                }
                if ack.applied
                    && let Some(scope) = scope
                {
                    mixer.set(scope, id, mix);
                    self.mix_error = false;
                } else if !ack.applied {
                    self.mix_error = true;
                }
            }
            if let Some(status) = self.status
                && let Ok(mut slot) = self.key_state.lock()
            {
                *slot = Some((w.control(), status, self.deafened));
            }
            if disconnected
                && !self.status.is_some_and(|s| {
                    matches!(
                        s.state,
                        State::Stopped
                            | State::Failed
                            | State::SfuRequired
                            | State::RelayUnavailable
                    )
                })
            {
                self.stop();
                self.error = Some("Peer worker stopped".into());
                return;
            }
            if let Some(s) = self.status
                && matches!(
                    s.state,
                    State::Stopped | State::Failed | State::SfuRequired | State::RelayUnavailable
                )
            {
                self.group_required = s.state == State::SfuRequired;
                let msg = match s.state {
                    State::Failed => "Peer call failed; verify TURN and network",
                    State::RelayUnavailable => {
                        "The private call relay is unavailable. Ask the server owner to check the voice service"
                    }
                    State::SfuRequired => {
                        "Room requires SFU: peer call closed. Join SFU explicitly."
                    }
                    _ => "Peer call ended",
                };
                self.stop();
                self.error = Some(msg.into());
            } else {
                ctx.request_repaint_after(Duration::from_millis(100));
            }
        }
    }
    pub fn bar(
        &mut self,
        ui: &mut egui::Ui,
        avatars: &mut crate::avatar_ui::AvatarUi,
        mixer: &ParticipantMixer,
        scope: Option<&MixScope>,
        names: &BTreeMap<i64, String>,
    ) {
        if let Some(s) = self.status {
            ui.label(tr_format!(
                "Peer: {} • {}",
                "Прямой звонок: {} • {}",
                peer_state_label(s.state),
                if s.direct {
                    tr("direct permitted", "прямое соединение разрешено")
                } else {
                    tr("relay only", "только ретрансляция")
                }
            ));
            if let Some(id) = s.peer_id {
                let name = names
                    .get(&id)
                    .cloned()
                    .unwrap_or_else(|| tr_format!("Peer account #{}", "Собеседник #{}", id));
                avatars.show(ui, &name, id, 26.0);
                ui.add(egui::Label::new(&name).truncate())
                    .on_hover_text(&name);
                if let Some(scope) = scope
                    && s.state == State::Connected
                    && let Some(intent) = participant_mix_ui::controls(
                        ui,
                        MixerView {
                            name: &name,
                            remote: id,
                            mix: mixer.get(scope, id),
                            stream: StreamAudio::Absent,
                            deafened: self.deafened,
                            ready: true,
                            gain_supported: relayhush_media::participant_gain_supported(),
                            pending: self.pending_mix.is_some(),
                            above: true,
                        },
                    )
                    && let Some(mix) = intent.mix
                {
                    if self.worker.as_ref().is_some_and(|w| {
                        w.control().set_participant_mix_for(id, mix.into()).is_ok()
                    }) {
                        self.pending_mix = Some((id, mix));
                    } else {
                        self.mix_error = true;
                    }
                }
            }
            if s.state == State::Connected {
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
                                tr("Unmute my microphone", "Включить мой микрофон")
                            } else {
                                tr("Mute my microphone", "Выключить мой микрофон")
                            },
                        ))
                        .clicked()
                {
                    self.send(Command::UserMute(!s.muted, s));
                }
                if ui
                    .add(icons::button(
                        ui,
                        Icon::headphones(self.deafened),
                        if self.deafened {
                            tr("Listen", "Включить звук")
                        } else {
                            tr("Deafen", "Выключить звук и микрофон")
                        },
                    ))
                    .clicked()
                {
                    self.send(Command::UserDeafen(!s.deafened, s));
                }
            }
            if ui
                .add_enabled(
                    s.consent_generation.is_some()
                        && matches!(s.state, State::Connected | State::Negotiating),
                    egui::Checkbox::new(
                        &mut self.direct,
                        tr_format!(
                            "Permit IP exchange with peer #{} (revoking ends call)",
                            "Разрешить обмен IP-адресами с собеседником #{} (отзыв согласия завершит звонок)",
                            s.peer_id.unwrap_or(0)
                        ),
                    ),
                )
                .changed()
            {
                if self.direct {
                    if let Some(generation) = s.consent_generation {
                        self.send(Command::Consent(true, generation));
                    }
                } else {
                    self.send(Command::Consent(false, 0));
                }
            }
            if ui
                .add(icons::danger(
                    ui,
                    Icon::EndCall,
                    tr("Leave peer", "Завершить прямой звонок"),
                    crate::theme::Palette::get(ui),
                ))
                .clicked()
            {
                self.stop();
            }
        }
        if let Some(e) = &self.error {
            ui.colored_label(Palette::get(ui).danger, localized_error(e));
        }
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
}
impl Drop for PeerUi {
    fn drop(&mut self) {
        self.running
            .store(false, std::sync::atomic::Ordering::Release);
        self.clear();
    }
}
