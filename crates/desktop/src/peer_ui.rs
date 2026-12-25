//! Operator-configured peer call; TURN-only until both users explicitly opt in.
use crate::key_settings::SharedPreferences;
use crate::theme::Palette;
use eframe::egui;
use relayhush_desktop::{HotkeyPoller, localized_error, tr, tr_format};
use relayhush_media::direct_worker::{
    Command, IceServer, PeerControl, RecordingDevices, State, Status, Worker,
};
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
    }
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
}
impl PeerUi {
    pub fn new(prefs: SharedPreferences, ctx: egui::Context) -> Self {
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
                    let events = poll.sample(p.hotkeys, status.state == State::Connected, |k| {
                        relayhush_platform::key_down(k).ok()
                    });
                    if p.push_to_talk && events[0].pressed && !deafened {
                        let _ = control.send(Command::Mute(false));
                    }
                    if p.push_to_talk && events[0].released {
                        let _ = control.send(Command::Mute(true));
                    }
                    if events[1].pressed {
                        let _ = control
                            .send(Command::Mute(p.push_to_talk || deafened || !status.muted));
                    }
                    if events[2].pressed {
                        let next = !deafened;
                        if control.send(Command::Deafen(next)).is_ok()
                            && let Ok(mut slot) = shared.lock()
                            && let Some((_, _, current)) = slot.as_mut()
                        {
                            *current = next;
                        }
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
        }
    }

    pub fn hud_status(&self) -> Option<relayhush_platform::OverlayStatus> {
        let s = self.status?;
        if s.state != State::Connected {
            return None;
        }
        Some(if s.muted {
            relayhush_platform::OverlayStatus::Muted
        } else {
            relayhush_platform::OverlayStatus::Listening
        })
    }
    pub fn room(&self) -> Option<i64> {
        self.room
    }
    pub fn active(&self) -> bool {
        self.worker.is_some()
    }
    pub fn settings(&mut self, ui: &mut egui::Ui) {
        ui.label(tr(
            "Peer-call TURN settings (operator supplied, kept in memory)",
            "Настройки TURN для прямых звонков (предоставляются оператором, хранятся в памяти)",
        ));
        ui.add(
            egui::TextEdit::singleline(&mut self.turn).hint_text("turns:your-server.example:5349"),
        );
        ui.add(egui::TextEdit::singleline(&mut self.username).hint_text(tr(
            "Temporary TURN username",
            "Временное имя пользователя TURN",
        )));
        ui.add(
            egui::TextEdit::singleline(&mut self.password)
                .password(true)
                .hint_text(tr("Temporary TURN credential", "Временный пароль TURN")),
        );
        ui.small(
            tr("No public fallback servers. Configure short-lived credentials for your TURN instance.", "Общедоступные резервные серверы не используются. Настройте краткосрочные учётные данные своего TURN-сервера."),
        );
        if let Some(recording) = &self.recording {
            ui.label(tr(
                "Peer microphone (switching forces mute)",
                "Микрофон прямого звонка (смена отключает микрофон)",
            ));
            for device in &recording.devices {
                if ui
                    .selectable_label(
                        recording.selected.as_deref() == Some(&device.id),
                        &device.name,
                    )
                    .clicked()
                    && let Some(w) = &self.worker
                {
                    let _ = w.control().select_recording_device(&device.id);
                }
            }
        }
    }
    pub fn start(&mut self, origin: &str, token: String, user: i64, room: i64) {
        if self.active() {
            return;
        }
        self.error = None;
        self.group_required = false;
        self.direct = false;
        self.deafened = false;
        if !(self.turn.trim().starts_with("turn:") || self.turn.trim().starts_with("turns:"))
            || self.username.trim().is_empty()
            || self.password.is_empty()
        {
            self.error = Some(
                "Configure temporary TURN credentials in Settings before joining a peer call"
                    .into(),
            );
            return;
        }
        let ice = IceServer {
            urls: vec![self.turn.trim().into()],
            username: self.username.trim().into(),
            password: self.password.clone(),
        };
        match Worker::spawn(origin, token, user, room, vec![ice]) {
            Ok(w) => {
                self.worker = Some(w);
                self.room = Some(room);
                self.status = Some(Status {
                    state: State::Waiting,
                    muted: true,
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
        if let Some(w) = self.worker.take() {
            let _ = w.send(Command::Stop);
        }
        self.status = None;
        if let Ok(mut slot) = self.key_state.lock() {
            *slot = None;
        }
        self.recording = None;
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
    pub fn tick(&mut self, ctx: &egui::Context) {
        if let Some(w) = &self.worker {
            while let Ok(devices) = w.recording_devices.try_recv() {
                self.recording = Some(devices);
            }
            if let Ok(slot) = self.key_state.lock()
                && let Some((_, _, deafened)) = slot.as_ref()
            {
                self.deafened = *deafened;
            }
            let disconnected = loop {
                match w.statuses.try_recv() {
                    Ok(s) => {
                        if self.status.and_then(|old| old.consent_generation)
                            != s.consent_generation
                        {
                            self.direct = s.direct;
                        }
                        self.status = Some(s);
                    }
                    Err(std::sync::mpsc::TryRecvError::Disconnected) => break true,
                    Err(std::sync::mpsc::TryRecvError::Empty) => break false,
                }
            };
            if let Some(status) = self.status
                && let Ok(mut slot) = self.key_state.lock()
            {
                *slot = Some((w.control(), status, self.deafened));
            }
            if disconnected
                && !self.status.is_some_and(|s| {
                    matches!(s.state, State::Stopped | State::Failed | State::SfuRequired)
                })
            {
                self.stop();
                self.error = Some("Peer worker stopped".into());
                return;
            }
            if let Some(s) = self.status
                && matches!(s.state, State::Stopped | State::Failed | State::SfuRequired)
            {
                self.group_required = s.state == State::SfuRequired;
                let msg = match s.state {
                    State::Failed => "Peer call failed; verify TURN and network",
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
    pub fn bar(&mut self, ui: &mut egui::Ui) {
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
                ui.small(tr_format!("Peer account #{}", "Собеседник #{}", id));
            }
            if s.state == State::Connected {
                if !self
                    .prefs
                    .lock()
                    .unwrap_or_else(|e| e.into_inner())
                    .push_to_talk
                    && ui
                        .button(if s.muted {
                            tr("Unmute my microphone", "Включить мой микрофон")
                        } else {
                            tr("Mute my microphone", "Выключить мой микрофон")
                        })
                        .clicked()
                {
                    self.send(Command::Mute(!s.muted));
                }
                if ui
                    .button(if self.deafened {
                        tr("Listen", "Включить звук")
                    } else {
                        tr("Deafen", "Выключить звук и микрофон")
                    })
                    .clicked()
                {
                    self.deafened = !self.deafened;
                    if let Ok(mut slot) = self.key_state.lock()
                        && let Some((_, _, deafened)) = slot.as_mut()
                    {
                        *deafened = self.deafened;
                    }
                    self.send(Command::Deafen(self.deafened));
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
                .button(tr("Leave peer", "Завершить прямой звонок"))
                .clicked()
            {
                self.stop();
            }
        }
        if let Some(e) = &self.error {
            ui.colored_label(Palette::get(ui).danger, localized_error(e));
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
