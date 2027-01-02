//! Local-only preview; never transmits or saves frames.
use crate::key_settings::SharedPreferences;
use crate::theme::Palette;
use eframe::egui;
use relayhush_desktop::{CaptureEpoch, localized_error, tr, tr_format};
use relayhush_platform::{CandidateConfiguration, EncoderConfig, HardwareProbe};
use relayhush_platform::{
    CaptureQuality, CaptureSession, CaptureStatus, CaptureTarget, CaptureTargetInfo, Frame,
    OverlayLanguage, OverlayStatus, OverlayWindow,
};
use std::{
    sync::{Arc, Mutex, mpsc},
    time::Duration,
};
const WINDOW_SCOPE_UNAVAILABLE: &str =
    "This version of Windows cannot isolate the selected window. Nothing was captured.";
fn capture_quality_label(quality: CaptureQuality) -> &'static str {
    match quality {
        CaptureQuality::P480_15 => tr("480p / 15 fps", "480p / 15 кадр/с"),
        CaptureQuality::P720_30 => tr("720p / 30 fps", "720p / 30 кадр/с"),
        CaptureQuality::P1080_30 => tr("1080p / 30 fps", "1080p / 30 кадр/с"),
        CaptureQuality::P1080_60 => tr("1080p / 60 fps", "1080p / 60 кадр/с"),
    }
}
enum Command {
    List,
    Start(CaptureTarget, CaptureQuality, u64),
    Stop,
}
struct Snapshot {
    targets: Vec<CaptureTargetInfo>,
    frame: Option<Frame>,
    status: CaptureStatus,
    pending: bool,
    preview_enabled: bool,
    #[cfg(feature = "voice")]
    active_id: Option<u64>,
    #[cfg(feature = "voice")]
    sharing: bool,
    #[cfg(feature = "voice")]
    stream_frame: Option<Frame>,
    error: Option<String>,
}
impl Default for Snapshot {
    fn default() -> Self {
        Self {
            targets: vec![],
            frame: None,
            status: CaptureStatus::Stopped,
            pending: false,
            preview_enabled: true,
            #[cfg(feature = "voice")]
            active_id: None,
            #[cfg(feature = "voice")]
            sharing: false,
            #[cfg(feature = "voice")]
            stream_frame: None,
            error: None,
        }
    }
}
pub struct PlatformUi {
    sender: mpsc::SyncSender<Command>,
    state: Arc<Mutex<Snapshot>>,
    epoch: Arc<CaptureEpoch>,
    target: Option<CaptureTarget>,
    quality: CaptureQuality,
    texture: Option<egui::TextureHandle>,
    visible: bool,
    hud: Option<OverlayWindow>,
    hud_status: Option<(OverlayStatus, OverlayLanguage)>,
    hud_position: Option<(i32, i32)>,
    hud_failed: bool,
    probe: Arc<Mutex<Option<Result<HardwareProbe, String>>>>,
    probing: bool,
    probe_result: Option<HardwareProbe>,
    notice: String,
}
impl PlatformUi {
    pub fn new(ctx: crate::service_ui::ServiceUi) -> Self {
        let (sender, receiver) = mpsc::sync_channel(2);
        let state = Arc::new(Mutex::new(Snapshot::default()));
        let shared = state.clone();
        let epoch = Arc::new(CaptureEpoch::default());
        let worker_epoch = epoch.clone();
        std::thread::spawn(move || {
            let mut session: Option<(CaptureSession, u64)> = None;
            loop {
                if session
                    .as_ref()
                    .is_some_and(|(_, id)| !worker_epoch.current(*id))
                {
                    session.take();
                }
                let next = if session.is_some() {
                    receiver.recv_timeout(Duration::from_millis(16))
                } else {
                    receiver
                        .recv()
                        .map_err(|_| mpsc::RecvTimeoutError::Disconnected)
                };
                match next {
                    Ok(Command::Stop) => {
                        session.take();
                        if let Ok(mut s) = shared.lock() {
                            s.frame = None;
                            s.status = CaptureStatus::Stopped;
                            s.pending = false;
                            s.error = None;
                        }
                        ctx.request_repaint();
                    }
                    Ok(Command::List) => {
                        if session.is_none() {
                            let result = relayhush_platform::list_targets();
                            if let Ok(mut s) = shared.lock() {
                                match result {
                                    Ok(t) => {
                                        s.targets = t;
                                        s.error = None;
                                    }
                                    Err(_) => {
                                        s.targets.clear();
                                        s.error = Some(
                                            "Screen capture source enumeration unavailable".into(),
                                        );
                                    }
                                }
                            }
                            ctx.request_repaint();
                        }
                    }
                    Ok(Command::Start(target, quality, id)) => {
                        if !worker_epoch.current(id) {
                            continue;
                        }
                        session.take();
                        let result = CaptureSession::start(target, true, quality);
                        if !worker_epoch.current(id) {
                            drop(result);
                            continue;
                        }
                        if let Ok(mut s) = shared.lock() {
                            s.frame = None;
                            s.pending = false;
                            s.targets.clear();
                            match result {
                                Ok(active) => {
                                    session = Some((active, id));
                                    s.status = CaptureStatus::Running;
                                    s.preview_enabled = true;
                                    #[cfg(feature = "voice")]
                                    {
                                        s.active_id = Some(id);
                                        s.sharing = false;
                                        s.stream_frame = None;
                                    }
                                    s.error = None;
                                }
                                Err(error) => {
                                    s.status = CaptureStatus::Failed;
                                    s.error=Some(if error==relayhush_platform::PlatformError::WindowScopeUnavailable { WINDOW_SCOPE_UNAVAILABLE } else { "Capture unavailable or selection expired; choose the source again" }.into());
                                }
                            }
                        }
                        ctx.request_repaint();
                    }
                    Err(mpsc::RecvTimeoutError::Disconnected) => break,
                    Err(mpsc::RecvTimeoutError::Timeout) => {}
                }
                if let Some((active, id)) = &session {
                    if !worker_epoch.current(*id) {
                        session.take();
                        continue;
                    }
                    let status = active.status();
                    let frame = active.latest_frame();
                    if status != CaptureStatus::Running {
                        session.take();
                        if let Ok(mut s) = shared.lock() {
                            s.frame = None;
                            s.status = status;
                            #[cfg(feature = "voice")]
                            {
                                s.sharing = false;
                                s.active_id = None;
                                s.stream_frame = None;
                            }
                        }
                        ctx.request_repaint();
                    } else if let Some(frame) = frame {
                        let mut repaint = false;
                        if let Ok(mut s) = shared.lock()
                            && worker_epoch.current(*id)
                        {
                            #[cfg(feature = "voice")]
                            if s.sharing && s.active_id == Some(*id) {
                                if s.preview_enabled {
                                    s.stream_frame = Some(frame.clone());
                                } else {
                                    s.stream_frame = Some(frame);
                                    continue;
                                }
                            }
                            if s.preview_enabled {
                                s.frame = Some(frame);
                                repaint = true;
                            }
                        }
                        if repaint {
                            ctx.request_repaint();
                        }
                    }
                }
            }
        });
        Self {
            sender,
            state,
            epoch,
            target: None,
            quality: CaptureQuality::P720_30,
            texture: None,
            visible: false,
            hud: None,
            hud_status: None,
            hud_position: None,
            hud_failed: false,
            probe: Arc::new(Mutex::new(None)),
            probing: false,
            probe_result: None,
            notice: String::new(),
        }
    }
    fn send(&mut self, c: Command) {
        if self.sender.try_send(c).is_err() {
            self.notice = "Platform worker busy; retry".into();
        }
    }
    pub fn stop(&mut self) {
        self.stop_capture();
        self.hud = None;
        self.hud_status = None;
        self.hud_position = None;
        self.hud_failed = false;
    }
    #[cfg(feature = "voice")]
    pub fn hide_preview(&mut self) {
        self.visible = false;
        self.texture = None;
        if let Ok(mut s) = self.state.lock() {
            s.preview_enabled = false;
            s.frame = None;
        }
    }
    pub fn stop_capture(&mut self) {
        self.epoch.cancel();
        if let Ok(mut s) = self.state.lock() {
            s.frame = None;
            s.pending = false;
            s.status = CaptureStatus::Stopped;
            #[cfg(feature = "voice")]
            {
                s.sharing = false;
                s.active_id = None;
                s.stream_frame = None;
            }
            s.targets.clear();
        }
        self.visible = false;
        self.texture = None;
        self.target = None;
        self.send(Command::Stop);
    }
    fn preview(&mut self, t: CaptureTarget) {
        let id = self.epoch.next();
        if let Ok(mut s) = self.state.lock() {
            s.pending = true;
            s.error = None;
        }
        match self.sender.try_send(Command::Start(t, self.quality, id)) {
            Ok(()) => self.visible = true,
            Err(_) => {
                self.epoch.cancel();
                if let Ok(mut s) = self.state.lock() {
                    s.pending = false;
                }
                self.notice = "Platform worker busy; retry".into();
            }
        }
    }
    #[cfg(all(feature = "gpui-shell", feature = "voice"))]
    pub(super) fn shell_list(&mut self) {
        if cfg!(windows) {
            self.target = None;
            self.send(Command::List);
        }
    }
    #[cfg(all(feature = "gpui-shell", feature = "voice"))]
    pub(super) fn shell_targets(&self) -> Vec<CaptureTargetInfo> {
        self.state
            .lock()
            .map(|s| s.targets.clone())
            .unwrap_or_default()
    }
    #[cfg(all(feature = "gpui-shell", feature = "voice"))]
    pub(super) fn shell_selected_target(&self) -> Option<CaptureTarget> {
        self.target
    }
    #[cfg(all(feature = "gpui-shell", feature = "voice"))]
    pub(super) fn shell_preview(&mut self, t: CaptureTarget) {
        if cfg!(windows)
            && self.state.lock().is_ok_and(|s| {
                !s.pending
                    && s.status != CaptureStatus::Running
                    && s.targets.iter().any(|entry| entry.target == t)
            })
        {
            self.target = Some(t);
            self.preview(t);
        }
    }
    #[cfg(all(feature = "gpui-shell", feature = "voice"))]
    pub(super) fn shell_frames(&mut self, visible: bool) -> (Option<u64>, Option<Frame>) {
        let Ok(mut s) = self.state.lock() else {
            return (None, None);
        };
        if !visible || s.status != CaptureStatus::Running {
            return (None, None);
        }
        let Some(id) = s.active_id.filter(|id| self.epoch.current(*id)) else {
            return (None, None);
        };
        self.visible = true;
        s.preview_enabled = true;
        (Some(id), s.frame.take())
    }
    #[cfg(all(feature = "gpui-shell", feature = "voice"))]
    pub(super) fn shell_capture_feedback(&self, painted: bool) -> Option<&'static str> {
        let s = self.state.lock().ok()?;
        if s.pending {
            return Some(tr(
                "Starting local preview…",
                "Запускаем локальный предпросмотр…",
            ));
        }
        if s.error.as_deref() == Some(WINDOW_SCOPE_UNAVAILABLE) {
            return Some(tr(
                WINDOW_SCOPE_UNAVAILABLE,
                "Эта версия Windows не умеет изолировать выбранное окно. Захват не начался.",
            ));
        }
        match s.status {
            CaptureStatus::Failed => Some(tr(
                "The selected source is unavailable. Select it again.",
                "Выбранный источник недоступен. Выберите его заново.",
            )),
            CaptureStatus::Ended => Some(tr(
                "The selected source closed. Capture stopped.",
                "Выбранный источник закрылся. Захват остановлен.",
            )),
            CaptureStatus::Running if !painted => Some(tr(
                "Waiting for the first frame from the selected source…",
                "Ожидаем первый кадр от выбранного источника…",
            )),
            _ => None,
        }
    }
    #[cfg(all(feature = "gpui-shell", feature = "voice"))]
    pub(super) fn shell_active_or_pending(&self) -> bool {
        self.state
            .lock()
            .is_ok_and(|s| s.pending || s.status == CaptureStatus::Running)
    }
    #[cfg(all(feature = "gpui-shell", feature = "voice"))]
    pub(super) fn shell_quality(&mut self, high: bool) {
        self.quality = if high {
            CaptureQuality::P720_30
        } else {
            CaptureQuality::P480_15
        };
    }
    pub fn ui(&mut self, ui: &mut egui::Ui) {
        ui.label(tr("Windows capture — preview stays local unless you explicitly share it to the active voice room.", "Захват Windows. Предпросмотр остаётся локальным, пока вы явно не начнёте демонстрацию в активной голосовой комнате."));
        if !cfg!(target_os = "windows") {
            ui.weak(
                tr("Native screen acquisition and HUD require Windows; unsupported on this platform.", "Нативный захват экрана и игровой оверлей требуют Windows; эта платформа не поддерживается."),
            );
            return;
        }
        let (targets, status, error, frame, pending) = match self.state.lock() {
            Ok(mut s) => (
                s.targets.clone(),
                s.status,
                s.error.clone(),
                s.frame.take(),
                s.pending,
            ),
            Err(_) => return,
        };
        if let Some(err) = error {
            ui.colored_label(Palette::get(ui).danger, localized_error(&err));
        }
        if !self.notice.is_empty() {
            ui.label(localized_error(&self.notice));
        }
        if status == CaptureStatus::Running || self.visible || pending {
            if ui
                .button(tr("Stop local capture", "Остановить локальный захват"))
                .clicked()
            {
                self.stop_capture();
                return;
            }
            if status == CaptureStatus::Running
                && !self.visible
                && ui
                    .button(tr("Show local preview", "Показать локальный предпросмотр"))
                    .clicked()
            {
                self.visible = true;
                if let Ok(mut s) = self.state.lock() {
                    s.preview_enabled = true;
                }
            }
            if status == CaptureStatus::Running && self.visible {
                if let Some(mut f) = frame {
                    for px in f.bgra.as_chunks_mut::<4>().0 {
                        px.swap(0, 2);
                        px[3] = 255;
                    }
                    let data = egui::ColorImage::from_rgba_unmultiplied(
                        [f.width as usize, f.height as usize],
                        &f.bgra,
                    );
                    if let Some(texture) = &mut self.texture {
                        texture.set(data, egui::TextureOptions::LINEAR);
                    } else {
                        self.texture = Some(ui.ctx().load_texture(
                            "local-capture",
                            data,
                            egui::TextureOptions::LINEAR,
                        ));
                    }
                }
                if let Some(t) = &self.texture {
                    let size = t.size_vec2();
                    let factor = (ui.available_width() / size.x).min(1.0);
                    ui.image((t.id(), size * factor));
                }
            } else if status != CaptureStatus::Running && !pending {
                self.texture = None;
                self.visible = false;
            }
        } else {
            if ui
                .button(tr(
                    "List windows and monitors",
                    "Показать список окон и мониторов",
                ))
                .clicked()
            {
                self.target = None;
                self.send(Command::List);
            }
            egui::ScrollArea::vertical()
                .max_height(130.)
                .show(ui, |ui| {
                    for target in targets {
                        let prefix = match target.target {
                            CaptureTarget::Window(_) => tr("Window", "Окно"),
                            CaptureTarget::Monitor(_) => tr("Monitor", "Монитор"),
                        };
                        if ui
                            .selectable_label(
                                self.target == Some(target.target),
                                format!("{prefix}: {}", target.name),
                            )
                            .clicked()
                        {
                            self.target = Some(target.target);
                        }
                    }
                });
            ui.label(tr("Preview ceiling", "Максимальное качество предпросмотра"));
            egui::ComboBox::from_id_salt("preview-ceiling")
                .selected_text(capture_quality_label(self.quality))
                .show_ui(ui, |ui| {
                    for q in [
                        CaptureQuality::P480_15,
                        CaptureQuality::P720_30,
                        CaptureQuality::P1080_30,
                        CaptureQuality::P1080_60,
                    ] {
                        ui.selectable_value(&mut self.quality, q, capture_quality_label(q));
                    }
                });
            if let Some(t) = self.target
                && ui
                    .button(tr(
                        "Start explicitly selected local preview",
                        "Запустить локальный предпросмотр выбранного источника",
                    ))
                    .clicked()
            {
                self.preview(t);
            }
        }
        ui.separator();
        #[cfg(feature = "voice")]
        if relayhush_media::VP8_ONLY_SCREEN {
            ui.label(tr("This build uses VP8. Screen preview is available without the H.264 hardware probe.", "Эта сборка использует VP8. Предпросмотр экрана доступен без проверки аппаратного H.264."));
            return;
        }
        ui.label(tr(
            "Media Foundation hardware H.264 probe (no encoding starts)",
            "Проверка аппаратных кодеков H.264 Media Foundation (кодирование не запускается)",
        ));
        if let Some(result) = self.probe.lock().ok().and_then(|mut slot| slot.take()) {
            self.probing = false;
            match result {
                Ok(p) => self.probe_result = Some(p),
                Err(_) => self.notice = "Hardware probe unavailable".into(),
            }
        }
        if ui
            .add_enabled(
                !self.probing,
                egui::Button::new(tr(
                    "Probe hardware codecs at selected quality",
                    "Проверить аппаратные кодеки для выбранного качества",
                )),
            )
            .clicked()
        {
            let (w, h, fps) = self.quality.dimensions();
            let bitrate = match self.quality {
                CaptureQuality::P480_15 => 650_000,
                CaptureQuality::P720_30 => 1_600_000,
                CaptureQuality::P1080_30 => 3_200_000,
                CaptureQuality::P1080_60 => 6_500_000,
            };
            if let Ok(config) = EncoderConfig::new(w, h, fps, bitrate) {
                self.probing = true;
                let out = self.probe.clone();
                let ctx = ui.ctx().clone();
                std::thread::spawn(move || {
                    let result =
                        relayhush_platform::probe_h264_hardware(config).map_err(|e| e.to_string());
                    if let Ok(mut slot) = out.lock() {
                        *slot = Some(result);
                    }
                    ctx.request_repaint();
                });
            }
        }
        if self.probing {
            crate::motion::spinner(ui);
        }
        if let Some(result) = &self.probe_result {
            ui.label(tr_format!("Candidates: {}; type negotiation accepted: {}. Active hardware encoding: not proven.", "Кандидатов: {}; согласование типа успешно: {}. Активное аппаратное кодирование не подтверждено.", result.candidates.len(), if result.has_accepted_candidate() { tr("yes", "да") } else { tr("no", "нет") }));
            for candidate in &result.candidates {
                let configuration = match &candidate.configuration {
                    CandidateConfiguration::Accepted => tr("Accepted", "Принято").to_owned(),
                    CandidateConfiguration::Rejected(reason) => {
                        tr_format!("Rejected: {}", "Отклонено: {}", reason)
                    }
                };
                ui.label(format!("{}: {}", candidate.name, configuration));
            }
        }
    }
}
impl PlatformUi {
    pub fn hud_settings(&mut self, ui: &mut egui::Ui, prefs: &SharedPreferences) {
        let mut p = prefs.lock().unwrap_or_else(|e| e.into_inner());
        ui.separator();
        ui.label(tr(
            "Game HUD (separate Windows topmost window; no game hooks)",
            "Игровой оверлей (отдельное окно Windows поверх других; без вмешательства в игру)",
        ));
        if !cfg!(target_os = "windows") {
            ui.weak(tr("Unsupported on Linux", "Не поддерживается в Linux"));
            return;
        }
        ui.checkbox(
            &mut p.hud_enabled,
            tr(
                "Show status HUD during calls",
                "Показывать состояние звонка в игровом оверлее",
            ),
        );
        ui.checkbox(
            &mut p.hud_hide_during_share,
            tr(
                "Hide HUD while sharing a screen",
                "Скрывать оверлей во время демонстрации экрана",
            ),
        );
        ui.horizontal(|ui| {
            ui.label(tr("Screen X / Y", "Координаты экрана X / Y"));
            ui.add(egui::DragValue::new(&mut p.hud_x).range(-7680..=7680));
            ui.add(egui::DragValue::new(&mut p.hud_y).range(-4320..=4320));
        });
        ui.small(tr("Windowed/borderless mode only; exclusive fullscreen and anti-cheat compatibility are not guaranteed. No messages or private participant content.", "Только оконный режим или режим без рамок; совместимость с эксклюзивным полноэкранным режимом и античитами не гарантируется. Сообщения и личные данные участников не показываются."));
    }
    #[cfg(feature = "voice")]
    pub fn update_hud(&mut self, status: Option<OverlayStatus>, prefs: &SharedPreferences) {
        let p = *prefs.lock().unwrap_or_else(|e| e.into_inner());
        let wanted = status.filter(|s| s.visible_with(p.hud_enabled, p.hud_hide_during_share));
        if !cfg!(target_os = "windows") || wanted.is_none() {
            self.hud = None;
            self.hud_status = None;
            self.hud_position = None;
            self.hud_failed = false;
            return;
        }
        let wanted = wanted.unwrap();
        let overlay_language = match p.language {
            relayhush_desktop::Language::English => OverlayLanguage::English,
            relayhush_desktop::Language::Russian => OverlayLanguage::Russian,
        };
        let position = (p.hud_x, p.hud_y);
        if self.hud_position != Some(position) {
            self.hud = None;
            self.hud_status = None;
            self.hud_failed = false;
            self.hud_position = Some(position);
        }
        if self.hud_failed {
            return;
        }
        if self.hud.is_none() {
            match OverlayWindow::new_localized(position.0, position.1, wanted, overlay_language) {
                Ok(window) => {
                    self.hud = Some(window);
                    self.hud_status = Some((wanted, overlay_language));
                    self.hud_position = Some(position);
                }
                Err(_) => {
                    self.notice = "HUD unavailable".into();
                    self.hud_failed = true;
                }
            }
        } else if self.hud_status != Some((wanted, overlay_language))
            && let Some(window) = &self.hud
        {
            if window
                .set_status_localized(wanted, overlay_language)
                .is_ok()
            {
                self.hud_status = Some((wanted, overlay_language));
            } else {
                self.hud = None;
                self.hud_status = None;
                self.hud_position = None;
            }
        }
    }
}
impl Drop for PlatformUi {
    fn drop(&mut self) {
        self.stop();
    }
}

#[cfg(feature = "voice")]
#[derive(Clone)]
pub struct ScreenFeed {
    state: Arc<Mutex<Snapshot>>,
    epoch: Arc<CaptureEpoch>,
    id: u64,
}
#[cfg(feature = "voice")]
impl ScreenFeed {
    pub fn active(&self) -> bool {
        self.epoch.current(self.id)
            && self.state.lock().is_ok_and(|s| {
                s.status == CaptureStatus::Running && s.active_id == Some(self.id) && s.sharing
            })
    }
    pub fn take(&self) -> Option<Frame> {
        if !self.active() {
            return None;
        }
        let mut s = self.state.lock().ok()?;
        if s.active_id != Some(self.id) || !s.sharing || !self.epoch.current(self.id) {
            return None;
        }
        s.stream_frame.take()
    }
    pub fn stop(&self) {
        if let Ok(mut s) = self.state.lock()
            && s.active_id == Some(self.id)
        {
            s.sharing = false;
            s.stream_frame = None;
            if !s.preview_enabled {
                self.epoch.cancel();
                s.status = CaptureStatus::Stopped;
                s.active_id = None;
                s.frame = None;
            }
        }
    }
}
#[cfg(feature = "voice")]
impl PlatformUi {
    pub fn can_share(&self) -> bool {
        self.state
            .lock()
            .is_ok_and(|s| s.status == CaptureStatus::Running && s.active_id.is_some())
    }
    pub fn begin_share(&self) -> Option<(ScreenFeed, u32)> {
        let mut s = self.state.lock().ok()?;
        let id = s.active_id?;
        if s.status != CaptureStatus::Running || !self.epoch.current(id) || s.sharing {
            return None;
        }
        s.sharing = true;
        s.stream_frame = None;
        let (_, _, fps) = self.quality.dimensions();
        Some((
            ScreenFeed {
                state: self.state.clone(),
                epoch: self.epoch.clone(),
                id,
            },
            fps.min(30),
        ))
    }
}
#[cfg(all(test, feature = "voice"))]
mod share_tests {
    use super::*;
    #[test]
    fn stopped_hidden_feed_cannot_be_reauthorized_by_adaptation() {
        let epoch = Arc::new(CaptureEpoch::default());
        let id = epoch.next();
        let state = Arc::new(Mutex::new(Snapshot {
            status: CaptureStatus::Running,
            preview_enabled: false,
            active_id: Some(id),
            sharing: true,
            ..Default::default()
        }));
        let feed = ScreenFeed {
            state: state.clone(),
            epoch: epoch.clone(),
            id,
        };
        let hotkey = feed.clone();
        assert!(feed.active());
        hotkey.stop();
        assert!(!feed.active());
        assert!(!epoch.current(id));
        assert!(feed.take().is_none());
        assert_eq!(state.lock().unwrap().status, CaptureStatus::Stopped);
    }
}
