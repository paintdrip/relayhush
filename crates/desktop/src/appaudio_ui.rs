//! Explicit local process-tree selection. No capture is started by listing processes.
use crate::theme::Palette;
use eframe::egui;
use relayhush_appaudio::{AppAudioSession, AppAudioStatus, PcmSource, ProcessTarget};
use relayhush_desktop::{localized_error, tr, tr_format};
use std::sync::{Arc, Mutex};
fn app_audio_status_label(status: AppAudioStatus) -> &'static str {
    match status {
        AppAudioStatus::Starting => tr("Starting", "Запуск"),
        AppAudioStatus::Running => tr("Running", "Активно"),
        AppAudioStatus::Stopped => tr("Stopped", "Остановлено"),
        AppAudioStatus::Ended => tr("Ended", "Завершено"),
        AppAudioStatus::Failed => tr("Failed", "Ошибка"),
    }
}
type ProcessList = Arc<Mutex<Option<Result<Vec<ProcessTarget>, String>>>>;
pub struct AppAudioUi {
    result: ProcessList,
    pending: bool,
    targets: Vec<ProcessTarget>,
    selected: Option<ProcessTarget>,
    source: Option<PcmSource>,
    notice: String,
}
impl Default for AppAudioUi {
    fn default() -> Self {
        Self {
            result: Arc::new(Mutex::new(None)),
            pending: false,
            targets: vec![],
            selected: None,
            source: None,
            notice: String::new(),
        }
    }
}
impl AppAudioUi {
    pub fn active(&self) -> bool {
        self.source.as_ref().is_some_and(|s| {
            matches!(
                s.status(),
                AppAudioStatus::Starting | AppAudioStatus::Running
            )
        })
    }
    pub fn stop(&mut self) {
        if let Some(source) = self.source.take() {
            source.stop();
        }
    }
    fn poll(&mut self) {
        if let Some(result) = self.result.lock().ok().and_then(|mut slot| slot.take()) {
            self.pending = false;
            match result {
                Ok(targets) => {
                    self.targets = targets;
                    self.notice.clear();
                }
                Err(e) => {
                    self.targets.clear();
                    self.notice = e;
                }
            }
        }
    }
    fn list(&mut self, ctx: &crate::service_ui::ServiceUi) {
        if self.pending || !cfg!(windows) {
            return;
        }
        self.pending = true;
        self.selected = None;
        self.targets.clear();
        let result = self.result.clone();
        let ctx = ctx.clone();
        std::thread::spawn(move || {
            let r = relayhush_appaudio::list_targets().map_err(|e| e.to_string());
            if let Ok(mut slot) = result.lock() {
                *slot = Some(r);
            }
            ctx.request_repaint();
        });
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_list(&mut self, ctx: &crate::service_ui::ServiceUi) {
        self.poll();
        self.list(ctx);
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_targets(&mut self) -> (bool, Vec<ProcessTarget>) {
        self.poll();
        (self.pending, self.targets.clone())
    }
    #[cfg(feature = "gpui-shell")]
    pub(super) fn shell_start(&mut self, target: &ProcessTarget) -> Option<AppAudioSession> {
        self.poll();
        if !cfg!(windows) || self.pending || self.active() || !self.targets.contains(target) {
            return None;
        }
        match relayhush_appaudio::start(target, true) {
            Ok(session) => {
                self.source = Some(session.source());
                Some(session)
            }
            Err(e) => {
                self.notice = e.to_string();
                None
            }
        }
    }
    pub fn ui(&mut self, ui: &mut egui::Ui, allowed: bool) -> Option<AppAudioSession> {
        self.poll();
        ui.label(tr(
            "Share application sound — separate permission",
            "Передача звука приложения (отдельное разрешение)",
        ));
        ui.small(tr("Select exactly one running executable and its child process tree. All windows/tabs of that process may be heard. No entire-system or microphone fallback.", "Выберите ровно один работающий процесс и его дочерние процессы. Может быть слышен звук всех окон и вкладок этого процесса. Захват звука всей системы или микрофона не используется как резервный вариант."));
        if !cfg!(target_os = "windows") {
            ui.weak(tr(
                "Windows 11 WASAPI process loopback only.",
                "Только захват звука процесса через WASAPI в Windows 11.",
            ));
            return None;
        }
        if !allowed {
            self.stop();
            ui.weak(tr("First start sharing the explicitly selected screen source to the current SFU room.", "Сначала начните демонстрацию явно выбранного источника экрана в текущей комнате SFU."));
        }
        if let Some(source) = &self.source {
            ui.label(tr_format!(
                "Process audio: {}",
                "Звук процесса: {}",
                app_audio_status_label(source.status())
            ));
            if let Some(err) = source.error() {
                ui.colored_label(Palette::get(ui).danger, localized_error(&err));
            }
            if self.active() {
                return None;
            }
        }
        if ui
            .add_enabled(
                allowed && !self.pending,
                egui::Button::new(tr(
                    "List running executable identities",
                    "Показать запущенные процессы",
                )),
            )
            .clicked()
        {
            self.list(&crate::service_ui::ServiceUi::from(ui.ctx()));
        }
        if self.pending {
            crate::motion::spinner(ui);
        }
        if !self.notice.is_empty() {
            ui.colored_label(Palette::get(ui).danger, localized_error(&self.notice));
        }
        egui::ScrollArea::vertical()
            .max_height(130.)
            .show(ui, |ui| {
                for target in &self.targets {
                    if ui
                        .selectable_label(
                            self.selected.as_ref() == Some(target),
                            format!("{} · PID {}", target.name(), target.pid()),
                        )
                        .clicked()
                    {
                        self.selected = Some(target.clone());
                    }
                }
            });
        if allowed
            && let Some(target) = &self.selected
            && ui
                .button(tr(
                    "Authorize and share only this process tree",
                    "Разрешить передачу звука только этого процесса и его дочерних процессов",
                ))
                .clicked()
        {
            match relayhush_appaudio::start(target, true) {
                Ok(session) => {
                    self.source = Some(session.source());
                    return Some(session);
                }
                Err(e) => self.notice = e.to_string(),
            }
        }
        None
    }
}
impl Drop for AppAudioUi {
    fn drop(&mut self) {
        self.stop();
    }
}
